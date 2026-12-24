#!/usr/bin/env python3
"""Structured CI validator for staging deployment Compose, memory profiles, Nginx, DB grants, and script invariants.

Verifies invariants that `docker compose config --quiet` alone cannot prove:
  1. Zero host port mappings, pinned @sha256 digests, read_only/cap_drop/no-new-privileges in deploy/compose.staging.yaml.
  2. Redis entrypoint + command + healthcheck: no --requirepass / -a on CLI argv; config file requirepass, umask 077,
     appendonly yes, and maxmemory-policy noeviction are enforced.
  3. All deploy/profiles/host-*.env memory profiles keep REDIS_MAXMEMORY >= 32 MiB below REDIS_MEM_LIMIT.
  4. deploy/nginx.conf and deploy/nginx.local.conf individually satisfy their trust/forwarding/X-Request-Id/error_log
     invariants AND differ ONLY in the allowed edge-forwarding directives.
  5. Every table created by Flyway migrations (ordered DDL + RENAME parser excluding RENAME COLUMN/INDEX/KEY, plus
     authoritative live information_schema table list when --live-tables-file is passed in CI) is covered in
     deploy/db-app-grants.json; security_audit is INSERT-only; catalog_audit and ai_reconciliation omit UPDATE/DELETE.
  6. Single-source-of-truth Flyway version SQL (deploy/sql/flyway-latest-version.sql) across backup/restore/deploy/init/CI.
  7. Static safety assertions for deploy/init-db-users.sh (non-destructive wildcard probe, strict cleanup, -r raw queries,
     shared verify_db_grants.py).
  8. Unit tests for scripts/ops/validate_staging_env.py & env_file.py (AuthSettings/Java URI hostname fixture,
     quoted secrets, '$' expansion, duplicate keys, zero canary leakage).
  9. Unit tests for deploy/release_manager.py (all 5 failure/promotion/rollback/consecutive-failure scenarios + preflight).
 10. Unit tests for deploy/verify_db_grants.py (exact CURRENT_USER(), column grants, roles, dynamic privilege grantable).
 11. Config precedence regression tests for scripts/backup/backup-mysql.sh (BACKUP_TEST_PRINT_EFFECTIVE_CONFIG=true).
 12. Static safety assertions for scripts/backup/restore-drill.sh (REPLAY_VERIFY_SQL mysql command passes -N / --skip-column-names).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIGEST_RE = re.compile(r"^[^@\s]+@sha256:[0-9a-f]{64}$")
PLACEHOLDER_IMAGES = {"local/api", "local/ai", "local/web"}
CANONICAL_FLYWAY_QUERY = (
    "SELECT COALESCE((SELECT version FROM flyway_schema_history "
    "WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1), 'NONE')"
)


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def parse_mem_mib(raw: str) -> int:
    m = re.fullmatch(r"(\d+)(mb|m|gb|g)", raw.strip().lower())
    if not m:
        raise ValueError(f"Unsupported memory value: {raw!r}")
    num = int(m.group(1))
    return num * 1024 if m.group(2).startswith("g") else num


def compose_cmd() -> list[str]:
    macos_plugin = Path("/Applications/Docker.app/Contents/Resources/cli-plugins/docker-compose")
    if macos_plugin.is_file() and os.access(macos_plugin, os.X_OK):
        return [str(macos_plugin)]
    if shutil.which("docker"):
        return ["docker", "compose"]
    if shutil.which("docker-compose"):
        return ["docker-compose"]
    return ["docker", "compose"]


def check_compose_staging() -> list[str]:
    errors: list[str] = []
    env = dict(os.environ)
    env.update(
        {
            "API_IMAGE": "local/api",
            "AI_IMAGE": "local/ai",
            "WEB_IMAGE": "local/web",
        }
    )
    cmd = [
        *compose_cmd(),
        "-f",
        str(ROOT / "deploy/compose.staging.yaml"),
        "--profile",
        "migration",
        "--profile",
        "tunnel",
        "config",
        "--format",
        "json",
        "--no-env-resolution",
    ]
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        return [f"compose config failed: {proc.stderr.strip()}"]

    cfg = json.loads(proc.stdout)
    services = cfg.get("services") or {}
    expected_services = {"mysql", "redis", "migration", "api", "ai", "web", "cloudflared"}
    missing = expected_services - set(services)
    if missing:
        errors.append(f"missing expected services: {sorted(missing)}")

    for name, svc in services.items():
        if svc.get("ports"):
            errors.append(f"service {name} exposes host ports: {svc['ports']}")
        image = str(svc.get("image", ""))
        if image not in PLACEHOLDER_IMAGES and not DIGEST_RE.match(image):
            errors.append(f"service {name} image is not pinned with @sha256 digest: {image}")
        sec = set(svc.get("security_opt") or [])
        if "no-new-privileges:true" not in sec:
            errors.append(f"service {name} missing security_opt no-new-privileges:true")

    for name in ("migration", "api", "ai", "web", "cloudflared"):
        svc = services.get(name) or {}
        if svc.get("read_only") is not True:
            errors.append(f"service {name} must set read_only: true")
        if "ALL" not in (svc.get("cap_drop") or []):
            errors.append(f"service {name} must set cap_drop: [ALL]")

    redis_svc = services.get("redis") or {}
    redis_entry = " ".join(str(x) for x in (redis_svc.get("entrypoint") or []))
    redis_cmd = " ".join(str(x) for x in (redis_svc.get("command") or []))
    redis_combined = f"{redis_entry} {redis_cmd}"
    if "--requirepass" in redis_combined:
        errors.append("redis entrypoint/command must not pass --requirepass on CLI argv")
    for required_token in (
        "umask 077",
        "appendonly yes",
        "maxmemory-policy noeviction",
        "requirepass %s",
        "exec redis-server /tmp/redis.conf",
    ):
        if required_token not in redis_combined:
            errors.append(f"redis startup missing required hardening token: {required_token!r}")
    redis_hc = " ".join(str(x) for x in ((redis_svc.get("healthcheck") or {}).get("test") or []))
    if "REDISCLI_AUTH=" not in redis_hc or re.search(r"\s-a\s", redis_hc):
        errors.append("redis healthcheck must use REDISCLI_AUTH env var and never pass -a password on CLI argv")

    return errors


def check_memory_profiles() -> list[str]:
    errors: list[str] = []
    env_mod = _load_module("env_file", ROOT / "scripts/ops/env_file.py")
    profiles = sorted((ROOT / "deploy/profiles").glob("host-*.env"))
    if not profiles:
        return ["no host memory profile templates found under deploy/profiles/"]
    for prof in profiles:
        try:
            kv = env_mod.parse_strict_env_file(prof)
        except Exception as exc:
            errors.append(f"{prof.name}: strict env syntax error: {exc}")
            continue
        if "REDIS_MEM_LIMIT" not in kv or "REDIS_MAXMEMORY" not in kv:
            errors.append(f"{prof.name}: missing REDIS_MEM_LIMIT or REDIS_MAXMEMORY")
            continue
        lim = parse_mem_mib(kv["REDIS_MEM_LIMIT"])
        mx = parse_mem_mib(kv["REDIS_MAXMEMORY"])
        if mx + 32 > lim:
            errors.append(
                f"{prof.name}: REDIS_MAXMEMORY ({kv['REDIS_MAXMEMORY']}) must be >= 32 MiB below REDIS_MEM_LIMIT ({kv['REDIS_MEM_LIMIT']})"
            )
    return errors


def normalize_nginx(path: Path) -> list[str]:
    lines: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        lines.append(s)
    return lines


def _extract_block(text: str, header_re: str) -> str:
    m = re.search(header_re + r"\s*\{([^}]*)\}", text, re.S)
    return m.group(1) if m else ""


def check_nginx_parity() -> list[str]:
    errors: list[str] = []
    staging_path = ROOT / "deploy/nginx.conf"
    local_path = ROOT / "deploy/nginx.local.conf"
    staging_raw = staging_path.read_text(encoding="utf-8")
    local_raw = local_path.read_text(encoding="utf-8")

    staging_geo = _extract_block(staging_raw, r"geo\s+\$remote_addr\s+\$is_trusted_tunnel")
    staging_geo_lines = [ln.strip() for ln in staging_geo.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if staging_geo_lines != ["default 0;", "172.30.84.2/32 1;"]:
        errors.append(f"deploy/nginx.conf trusted tunnel geo block unexpected: {staging_geo_lines}")
    if staging_raw.count("proxy_set_header X-Forwarded-Proto https;") != 3 or "X-Forwarded-Proto $scheme;" in staging_raw:
        errors.append("deploy/nginx.conf must set X-Forwarded-Proto https on all 3 API proxy locations")

    local_geo = _extract_block(local_raw, r"geo\s+\$remote_addr\s+\$is_trusted_tunnel")
    local_geo_lines = [ln.strip() for ln in local_geo.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if any(ln.endswith(" 1;") for ln in local_geo_lines) or "default 0;" not in local_geo_lines:
        errors.append(f"deploy/nginx.local.conf must never trust any external CF-Connecting-IP peer: {local_geo_lines}")
    if local_raw.count("proxy_set_header X-Forwarded-Proto $scheme;") != 3 or "X-Forwarded-Proto https;" in local_raw:
        errors.append("deploy/nginx.local.conf must set X-Forwarded-Proto $scheme on all 3 API proxy locations")

    for label, raw in (("deploy/nginx.conf", staging_raw), ("deploy/nginx.local.conf", local_raw)):
        if 'map $http_x_request_id $has_caller_request_id' not in raw or '"1:1:" $request_id;' not in raw:
            errors.append(f"{label} must preserve private cache semantics when caller sends an invalid non-empty X-Request-Id")
        if "error_log /dev/stderr crit;" not in raw:
            errors.append(f"{label} must set error_log /dev/stderr crit; to avoid logging raw request-line query strings / peer IPs")
        if '"upstream_status":"$upstream_status"' not in raw:
            errors.append(f"{label} lunch_json must include upstream_status for 502/504 diagnostics under error_log crit")

    staging = normalize_nginx(staging_path)
    local = normalize_nginx(local_path)

    def canonicalize(lines: list[str]) -> list[str]:
        out: list[str] = []
        for ln in lines:
            if ln in ("172.30.84.2/32 1;", "127.0.0.1/32 0;"):
                out.append("<TUNNEL_TRUST_RULE>")
            elif ln in (
                "proxy_set_header X-Forwarded-Proto https;",
                "proxy_set_header X-Forwarded-Proto $scheme;",
            ):
                out.append("<FORWARDED_PROTO>")
            else:
                out.append(ln)
        return out

    if canonicalize(staging) != canonicalize(local):
        errors.append(
            "deploy/nginx.conf and deploy/nginx.local.conf diverged outside the allowed edge-forwarding directives"
        )
    return errors


def _extract_tables_from_texts(sql_texts: list[str]) -> set[str]:
    """Process CREATE TABLE, DROP TABLE, RENAME TABLE, and ALTER TABLE ... RENAME (excluding RENAME COLUMN/INDEX/KEY)."""
    tables: set[str] = set()
    stmt_re = re.compile(
        r"(?P<create>CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:`?[A-Za-z0-9_]+`?\.)?`?(?P<cname>[A-Za-z0-9_]+)`?)"
        r"|(?P<drop>DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?P<dlist>[^;]+))"
        r"|(?P<rename>RENAME\s+TABLE\s+(?P<rlist>[^;]+))"
        r"|(?P<alter>ALTER\s+TABLE\s+(?:`?[A-Za-z0-9_]+`?\.)?`?(?P<aold>[A-Za-z0-9_]+)`?\s+RENAME\s+(?!COLUMN\b|INDEX\b|KEY\b)(?:(?:TO|AS)\s+)?(?:`?[A-Za-z0-9_]+`?\.)?`?(?P<anew>[A-Za-z0-9_]+)`?)",
        re.I | re.S,
    )
    tbl_name_re = re.compile(r"(?:`?[A-Za-z0-9_]+`?\.)?`?([A-Za-z0-9_]+)`?")
    for raw in sql_texts:
        text = re.sub(r"--[^\n]*", "", raw)
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        for m in stmt_re.finditer(text):
            if m.group("create"):
                tables.add(m.group("cname"))
            elif m.group("drop"):
                for part in m.group("dlist").split(","):
                    part = re.sub(r"\b(?:RESTRICT|CASCADE)\b", "", part, flags=re.I).strip()
                    nm = tbl_name_re.match(part)
                    if nm:
                        tables.discard(nm.group(1))
            elif m.group("rename"):
                for pair in m.group("rlist").split(","):
                    pm = re.match(
                        r"\s*(?:`?[A-Za-z0-9_]+`?\.)?`?([A-Za-z0-9_]+)`?\s+TO\s+(?:`?[A-Za-z0-9_]+`?\.)?`?([A-Za-z0-9_]+)`?",
                        pair,
                        re.I,
                    )
                    if pm:
                        tables.discard(pm.group(1))
                        tables.add(pm.group(2))
            elif m.group("alter"):
                tables.discard(m.group("aold"))
                tables.add(m.group("anew"))
    return tables


def _extract_tables_ordered(sql_files: list[Path]) -> set[str]:
    return _extract_tables_from_texts([p.read_text(encoding="utf-8") for p in sql_files])


def check_ddl_parser_tests() -> list[str]:
    """Unit tests for _extract_tables_from_texts covering RENAME COLUMN/INDEX/KEY (astra-R3-P3-2)."""
    errors: list[str] = []
    cases = [
        (
            "RENAME COLUMN must not alter table set",
            ["CREATE TABLE foo (id INT); ALTER TABLE foo RENAME COLUMN old_c TO new_c;"],
            {"foo"},
        ),
        (
            "RENAME INDEX must not alter table set",
            ["CREATE TABLE foo (id INT); ALTER TABLE foo RENAME INDEX idx_old TO idx_new;"],
            {"foo"},
        ),
        (
            "RENAME KEY must not alter table set",
            ["CREATE TABLE foo (id INT); ALTER TABLE foo RENAME KEY k_old TO k_new;"],
            {"foo"},
        ),
        (
            "ALTER TABLE RENAME TO / AS / bare renames table",
            [
                "CREATE TABLE t1 (id INT); ALTER TABLE t1 RENAME TO t2;",
                "ALTER TABLE t2 RENAME AS t3; ALTER TABLE t3 RENAME t4;",
            ],
            {"t4"},
        ),
        (
            "RENAME TABLE and DROP/CREATE order",
            [
                "CREATE TABLE a (id INT); CREATE TABLE b (id INT); RENAME TABLE a TO c, b TO d; DROP TABLE c; CREATE TABLE a (id INT);"
            ],
            {"a", "d"},
        ),
    ]
    for label, sqls, expected in cases:
        actual = _extract_tables_from_texts(sqls)
        if actual != expected:
            errors.append(f"DDL parser case '{label}' failed: got {sorted(actual)}, expected {sorted(expected)}")
    return errors


def check_db_app_grants(live_tables_file: Path | None = None) -> list[str]:
    errors: list[str] = []
    mig_dir = ROOT / "services/business-api/src/main/resources/db/migration"
    sql_files = sorted(
        mig_dir.glob("V*__*.sql"),
        key=lambda p: int(re.match(r"V(\d+)__", p.name).group(1)),
    )
    if not sql_files:
        return [f"no Flyway migration files found under {mig_dir}"]

    static_tables = _extract_tables_ordered(sql_files)
    mig_tables = static_tables
    if live_tables_file is not None:
        live_tables = {
            ln.strip()
            for ln in live_tables_file.read_text(encoding="utf-8").splitlines()
            if ln.strip() and ln.strip() != "flyway_schema_history"
        }
        if not live_tables:
            return [f"live tables file is empty: {live_tables_file}"]
        if live_tables != static_tables:
            errors.append(
                f"static DDL table parser diverged from live MySQL information_schema.TABLES: "
                f"only_live={sorted(live_tables - static_tables)}, only_static={sorted(static_tables - live_tables)}"
            )
        mig_tables = live_tables

    grants_path = ROOT / "deploy/db-app-grants.json"
    if not grants_path.is_file():
        return [f"missing single-source-of-truth grants manifest: {grants_path.relative_to(ROOT)}"]

    doc = json.loads(grants_path.read_text(encoding="utf-8"))
    grants = doc.get("grants")
    excluded = doc.get("excluded")
    if not isinstance(grants, dict) or not grants:
        return ["deploy/db-app-grants.json: 'grants' must be a non-empty object"]
    if not isinstance(excluded, dict):
        return ["deploy/db-app-grants.json: 'excluded' must be an object"]

    allowed_privs = {"SELECT", "INSERT", "UPDATE", "DELETE"}
    ident_re = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
    for tbl, privs in grants.items():
        if not ident_re.match(tbl):
            errors.append(f"invalid table identifier in grants: {tbl!r}")
        if tbl == "flyway_schema_history":
            errors.append("flyway_schema_history must never appear in llm_app grants")
        if not isinstance(privs, list) or not privs or not set(privs).issubset(allowed_privs):
            errors.append(f"table {tbl} has invalid privileges: {privs!r}")

    if grants.get("security_audit") != ["INSERT"]:
        errors.append(f"security_audit must be INSERT-only (got {grants.get('security_audit')!r})")
    for audit_tbl in ("catalog_audit", "ai_reconciliation"):
        privs = set(grants.get(audit_tbl, []))
        if privs & {"UPDATE", "DELETE"}:
            errors.append(f"append-only audit table {audit_tbl} must not grant UPDATE/DELETE: {sorted(privs)}")

    for tbl, reason in excluded.items():
        if not ident_re.match(tbl):
            errors.append(f"invalid table identifier in excluded: {tbl!r}")
        if not isinstance(reason, str) or not reason.strip():
            errors.append(f"excluded table {tbl} must specify a non-empty reason")

    overlap = sorted(set(grants) & set(excluded))
    if overlap:
        errors.append(f"tables appear in both grants and excluded: {overlap}")

    covered = set(grants) | set(excluded)
    uncovered = sorted(mig_tables - covered)
    if uncovered:
        errors.append(
            "migration tables missing from deploy/db-app-grants.json (add to 'grants' or 'excluded' with reason): "
            + ", ".join(uncovered)
        )

    stale = sorted(covered - mig_tables)
    if stale:
        errors.append(
            "deploy/db-app-grants.json lists tables not present in Flyway migrations: " + ", ".join(stale)
        )

    return errors


def check_flyway_version_queries() -> list[str]:
    """Verify single-source-of-truth deploy/sql/flyway-latest-version.sql across all runtime & CI consumers (astra-R2-P3-1)."""
    errors: list[str] = []
    sql_file = ROOT / "deploy/sql/flyway-latest-version.sql"
    if not sql_file.is_file():
        return ["missing single-source-of-truth Flyway SQL file: deploy/sql/flyway-latest-version.sql"]
    canonical_text = sql_file.read_text(encoding="utf-8").strip()
    if canonical_text != CANONICAL_FLYWAY_QUERY:
        errors.append(
            f"deploy/sql/flyway-latest-version.sql content mismatch: got {canonical_text!r}"
        )

    targets = [
        "scripts/backup/backup-mysql.sh",
        "scripts/backup/restore-drill.sh",
        "deploy/staging.sh",
        "deploy/init-db-users.sh",
        ".github/workflows/ci.yml",
    ]
    for rel in targets:
        text = (ROOT / rel).read_text(encoding="utf-8")
        non_comment = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
        if re.search(r"MAX\s*\(\s*version\s*\)", non_comment, re.I):
            errors.append(f"{rel} must not use string MAX(version) on flyway_schema_history")
        if "flyway-latest-version.sql" not in non_comment:
            errors.append(f"{rel} must load the Flyway version query from deploy/sql/flyway-latest-version.sql")
        for m in re.finditer(r"SELECT\s+[^;\"'\n]*FROM\s+flyway_schema_history[^;\"'\n]*", non_comment, re.I):
            clause = m.group(0)
            if "COUNT(*)" in clause.upper():
                continue
            errors.append(f"{rel} must not inline its own flyway_schema_history version query: {clause!r}")
    return errors


def check_init_db_users_safety() -> list[str]:
    """Static regression assertions for init-db-users.sh & staging.sh shared verifier."""
    errors: list[str] = []
    p = ROOT / "deploy/init-db-users.sh"
    text = p.read_text(encoding="utf-8")
    non_comment = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))

    if re.search(r"REVOKE\s+ALL\s+PRIVILEGES", non_comment, re.I):
        errors.append("deploy/init-db-users.sh must not use REVOKE ALL PRIVILEGES (use additive-first diff)")
    if re.search(r"CREATE\s+DATABASE\s+IF\s+NOT\s+EXISTS\s+[^;]*(PROBE_DB|CREATED_PROBE_DB)", non_comment, re.I):
        errors.append("deploy/init-db-users.sh must never use CREATE DATABASE IF NOT EXISTS for the wildcard probe DB")
    if "information_schema.SCHEMATA" not in non_comment:
        errors.append("deploy/init-db-users.sh must check information_schema.SCHEMATA before selecting a probe DB name")

    create_idx = non_comment.find("CREATE DATABASE \\`${PROBE_DB}\\`;")
    reg_idx = non_comment.find('CREATED_PROBE_DB="$PROBE_DB"')
    if create_idx == -1 or reg_idx == -1 or reg_idx < create_idx:
        errors.append("deploy/init-db-users.sh must register CREATED_PROBE_DB cleanup ONLY AFTER plain CREATE DATABASE succeeds")
    if 'DROP DATABASE IF EXISTS \\`${db_to_drop}\\`;' not in non_comment:
        errors.append("deploy/init-db-users.sh probe cleanup must drop only CREATED_PROBE_DB")
    if "REFUSED_PRE_MIGRATE_ALREADY_INITIALIZED" not in non_comment:
        errors.append("deploy/init-db-users.sh must emit stable refusal marker when pre-migrate is rejected")
    if "verify_db_grants.py" not in non_comment:
        errors.append("deploy/init-db-users.sh must invoke shared deploy/verify_db_grants.py")
    if "verify_db_grants.py" not in (ROOT / "deploy/staging.sh").read_text(encoding="utf-8"):
        errors.append("deploy/staging.sh must invoke shared deploy/verify_db_grants.py")

    for var_name, table_name in (
        ("CUR_USER_PRIVS", "information_schema.USER_PRIVILEGES"),
        ("CUR_SCHEMA_PRIVS", "information_schema.SCHEMA_PRIVILEGES"),
        ("CUR_TABLE_PRIVS", "information_schema.TABLE_PRIVILEGES"),
        ("CUR_COL_PRIVS", "information_schema.COLUMN_PRIVILEGES"),
        ("CUR_GLOBAL_GRANTS", "mysql.global_grants"),
        ("CUR_ROLE_EDGES", "mysql.role_edges"),
        ("CUR_DEFAULT_ROLES", "mysql.default_roles"),
    ):
        pattern = rf'{var_name}="\$\(mysql_root\s+(?:-[A-Za-z-]+\s+)*(?:-r|--raw)\b[^\n]*-e\s+"[^"\n]*{re.escape(table_name)}'
        if not re.search(pattern, non_comment):
            errors.append(
                f"deploy/init-db-users.sh must pass -r (--raw) when reading {table_name} into {var_name}"
            )
    return errors


def check_restore_drill_safety(script_path: Path | None = None) -> list[str]:
    """Static regression assertions for scripts/backup/restore-drill.sh (opus-R6-6)."""
    errors: list[str] = []
    p = script_path or (ROOT / "scripts/backup/restore-drill.sh")
    text = p.read_text(encoding="utf-8")
    non_comment = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    logical_lines = re.sub(r"\\\r?\n[ \t]*", " ", non_comment).splitlines()

    verify_lines = [
        ln
        for ln in logical_lines
        if re.search(r"\bmysql\b", ln) and re.search(r"\bREPLAY_VERIFY_SQL\b", ln)
    ]
    if not verify_lines:
        errors.append(f"{p.name} must contain a mysql command reading REPLAY_VERIFY_SQL")
        return errors

    skip_col_re = re.compile(r"(?:^|\s)(?:-[Br]*N[Br]*|--skip-column-names)(?=\s|['\"]|$)")
    for ln in verify_lines:
        m = re.search(r"\bmysql\b([^<|;]*)", ln)
        mysql_args = m.group(1) if m else ""
        if not skip_col_re.search(mysql_args):
            errors.append(
                f"{p.name}: mysql command reading REPLAY_VERIFY_SQL must pass -N (or --skip-column-names) "
                "so column headers do not break post-replay assertions"
            )
    return errors


def check_staging_env_validator_tests() -> list[str]:
    """Unit tests for env_file.py and validate_staging_env.py (astra-R3-P2-5, P2-6, P2-7, P2-12)."""
    errors: list[str] = []
    env_mod = _load_module("env_file", ROOT / "scripts/ops/env_file.py")
    mod = _load_module("validate_staging_env", ROOT / "scripts/ops/validate_staging_env.py")

    base_api = {
        "AUTH_ALLOWED_ORIGINS": "https://staging.largelunch.org, https://staging.largelunch.org",
        "JWT_SIGNING_SECRET": "a" * 40,
        "JWT_KEY_ID": "v1",
        "JAVA_TO_AI_TOKEN": "b" * 40,
        "AI_TO_JAVA_TOKEN": "c" * 40,
        "AI_PROVIDER": "mock",
        "AUTH_COOKIE_SECURE": "true",
        "TURNSTILE_MODE": "live",
        "TURNSTILE_SECRET_KEY": "0x4AAAAAAA_real_secret_token_value",
        "TURNSTILE_ALLOWED_HOSTNAMES": "staging.largelunch.org",
        "MAIL_FROM_ADDRESS": "no-reply@largelunch.org",
        "SMTP_HOST": "smtp.postmarkapp.com",
        "SMTP_PORT": "587",
        "SMTP_USERNAME": "postmark-token-user",
        "SMTP_PASSWORD": "postmark-token-password",
    }
    base_ai = {
        "JAVA_TO_AI_TOKEN": "b" * 40,
        "AI_TO_JAVA_TOKEN": "c" * 40,
        "AI_PROVIDER": "mock",
    }

    errs, origins = mod.validate_staging_env_dict(base_api, base_ai)
    if errs or origins != ["https://staging.largelunch.org"]:
        errors.append(f"valid staging fixture failed unexpectedly: errs={errs}, origins={origins}")
    cors = mod.render_cors_snippet(origins)
    if '"https://staging.largelunch.org" "https://staging.largelunch.org";' not in cors:
        errors.append("render_cors_snippet did not emit normalized origin mapping")

    # Shared cross-language Java URI / Python hostname fixture (astra-R3-P2-6)
    fixture_path = ROOT / "deploy/fixtures/staging-origin-hostname-cases.json"
    if not fixture_path.is_file():
        return [f"missing shared origin/hostname fixture: {fixture_path}"]
    fx = json.loads(fixture_path.read_text(encoding="utf-8"))

    for ok_origin in fx["java_and_python_accept_origins"]:
        c_errs, norm = mod.validate_staging_env_dict({**base_api, "AUTH_ALLOWED_ORIGINS": ok_origin}, base_ai)
        if c_errs or norm != [ok_origin]:
            errors.append(f"fixture accepted origin failed: {ok_origin!r} -> errs={c_errs}")

    for group in ("java_and_python_reject_origins", "python_stricter_reject_origins"):
        for item in fx[group]:
            val = item["value"]
            c_errs, _ = mod.validate_staging_env_dict({**base_api, "AUTH_ALLOWED_ORIGINS": val}, base_ai)
            if not c_errs:
                errors.append(f"fixture rejected origin ({group}) unexpectedly accepted: {val!r}")

    for ok_host in fx["java_and_python_accept_hostnames"]:
        c_errs, _ = mod.validate_staging_env_dict({**base_api, "TURNSTILE_ALLOWED_HOSTNAMES": ok_host}, base_ai)
        if c_errs:
            errors.append(f"fixture accepted hostname failed: {ok_host!r} -> errs={c_errs}")

    for group in ("java_and_python_reject_hostnames", "python_stricter_reject_hostnames"):
        for item in fx[group]:
            val = item["value"]
            c_errs, _ = mod.validate_staging_env_dict({**base_api, "TURNSTILE_ALLOWED_HOSTNAMES": val}, base_ai)
            if not c_errs:
                errors.append(f"fixture rejected hostname ({group}) unexpectedly accepted: {val!r}")

    # Strict env file syntax tests (quoted secrets, '$' expansion, 'export', duplicate keys) + canary redaction
    canary = "CANARY_SECRET_9F8E7D6C5B4A"
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        bad_env_files = [
            ("double-quoted 30B secret", f'JWT_SIGNING_SECRET="{canary}123456"\n'),
            ("single-quoted secret", f"JWT_SIGNING_SECRET='{canary}1234567890'\n"),
            ("dollar variable expansion", f"JWT_SIGNING_SECRET=${canary}\n"),
            ("export prefix", f"export JWT_SIGNING_SECRET={canary}\n"),
            ("duplicate key", f"DB_NAME=db_one\nDB_NAME={canary}\n"),
            ("inline comment with space", "A=abc # x\n"),
            ("inline comment with space canary", f"A=abc # {canary}\n"),
            ("inline comment with tab canary", f"A=abc\t# {canary}\n"),
            ("malformed line", f"NOT_A_KV_{canary}\n"),
        ]
        for label, content in bad_env_files:
            fpath = td_path / "test.env"
            fpath.write_text(content, encoding="utf-8")
            try:
                env_mod.parse_strict_env_file(fpath)
                errors.append(f"env_file unexpectedly accepted invalid file: {label}")
            except env_mod.EnvFileSyntaxError as exc:
                if canary in str(exc):
                    errors.append(f"env_file leaked canary value in error for '{label}': {exc}")

        ai_ok = td_path / "ai.env"
        ai_ok.write_text(
            'OPENAI_MODEL_ALLOWLIST=["gpt-4.1-mini-2025-04-14"]\nAI_PROVIDER=openai\nB=abc#x\n',
            encoding="utf-8",
        )
        try:
            parsed_ai = env_mod.parse_strict_env_file(ai_ok)
            if parsed_ai.get("OPENAI_MODEL_ALLOWLIST") != '["gpt-4.1-mini-2025-04-14"]':
                errors.append("env_file altered valid OPENAI_MODEL_ALLOWLIST value")
            if parsed_ai.get("B") != "abc#x":
                errors.append(f"env_file altered valid non-comment hash value B=abc#x: {parsed_ai.get('B')!r}")
        except Exception as exc:
            errors.append(f"env_file rejected valid OPENAI_MODEL_ALLOWLIST or B=abc#x: {exc}")

    # Canary redaction tests across validate_staging_env_dict (astra-R3-P2-7)
    canary_cases = [
        ("origin with userinfo canary", {**base_api, "AUTH_ALLOWED_ORIGINS": f"https://user:{canary}@staging.largelunch.org"}),
        ("origin with query canary", {**base_api, "AUTH_ALLOWED_ORIGINS": f"https://staging.largelunch.org?token={canary}"}),
        ("hostname with canary", {**base_api, "TURNSTILE_ALLOWED_HOSTNAMES": f"bad_{canary}.123"}),
        ("TTL with canary", {**base_api, "JWT_ACCESS_TTL_SECONDS": canary}),
        ("SMTP_PORT with canary", {**base_api, "SMTP_PORT": canary}),
        ("SMTP_HOST with canary", {**base_api, "SMTP_HOST": f"bad_{canary}.123"}),
        ("MAIL_FROM with canary", {**base_api, "MAIL_FROM_ADDRESS": f"{canary}@example.test"}),
    ]
    for label, api_case in canary_cases:
        c_errs, _ = mod.validate_staging_env_dict(api_case, base_ai)
        if not c_errs:
            errors.append(f"validate_staging_env unexpectedly accepted canary case: {label}")
        elif any(canary in e for e in c_errs):
            errors.append(f"validate_staging_env leaked canary in error for '{label}': {c_errs}")

    return errors


def check_verify_db_grants_tests() -> list[str]:
    """In-memory unit tests for shared deploy/verify_db_grants.py (astra-R3-P1-4, P2-2, P2-3)."""
    errors: list[str] = []
    mod = _load_module("verify_db_grants", ROOT / "deploy/verify_db_grants.py")
    grants_file = ROOT / "deploy/db-app-grants.json"
    doc = json.loads(grants_file.read_text(encoding="utf-8"))
    db = "large_lunch_ci"
    db_pat = mod.escape_db_grant_pattern(db)

    app_table_lines = []
    for tbl, privs in doc["grants"].items():
        for p in privs:
            app_table_lines.append(f"{db}\t{tbl}\t{p}\tNO")
    app_table_raw = "\n".join(app_table_lines)

    base_app_kwargs = dict(
        role="app",
        user="llm_app",
        host="%",
        db_name=db,
        db_grant_pattern=db_pat,
        grants_file=grants_file,
        apply_table_grants=True,
        self_current_user="llm_app@%",
        self_user_privs="USAGE\tNO",
        self_schema_privs="",
        self_table_privs=app_table_raw,
        self_col_privs="",
        root_user_privs="USAGE\tNO",
        root_schema_privs="",
        root_table_privs=app_table_raw,
        root_col_privs="",
        root_global_grants="",
        root_role_edges="",
        root_default_roles="",
    )
    errs = mod.verify_account_grants(**base_app_kwargs)
    if errs:
        errors.append(f"valid app grants unexpectedly failed: {errs}")

    neg_app = [
        ("CURRENT_USER wrong host", {**base_app_kwargs, "self_current_user": "llm_app@127.0.0.1"}),
        ("extra column grant on self", {**base_app_kwargs, "self_col_privs": f"{db}\tsource\tid\tSELECT\tNO"}),
        ("extra column grant on root", {**base_app_kwargs, "root_col_privs": f"{db}\tsource\tid\tSELECT\tNO"}),
        ("granted role edge", {**base_app_kwargs, "root_role_edges": "extra_role\t%\tN"}),
        ("default role assigned", {**base_app_kwargs, "root_default_roles": "extra_role\t%"}),
        ("table WITH GRANT OPTION", {**base_app_kwargs, "root_table_privs": app_table_raw.replace(f"{db}\tusers\tSELECT\tNO", f"{db}\tusers\tSELECT\tYES")}),
    ]
    for label, kw in neg_app:
        if not mod.verify_account_grants(**kw):
            errors.append(f"verify_db_grants unexpectedly accepted '{label}'")

    backup_schema = "\n".join(f"{db_pat}\t{p}\tNO" for p in ("SELECT", "SHOW VIEW", "TRIGGER", "EVENT"))
    base_bak_kwargs = dict(
        role="backup",
        user="llm_backup",
        host="%",
        db_name=db,
        db_grant_pattern=db_pat,
        grants_file=None,
        apply_table_grants=True,
        self_current_user="llm_backup@%",
        self_user_privs="USAGE\tNO\nSHOW_ROUTINE\tNO",
        self_schema_privs=backup_schema,
        self_table_privs="",
        self_col_privs="",
        root_user_privs="USAGE\tNO\nSHOW_ROUTINE\tNO",
        root_schema_privs=backup_schema,
        root_table_privs="",
        root_col_privs="",
        root_global_grants="SHOW_ROUTINE\tN",
        root_role_edges="",
        root_default_roles="",
    )
    if mod.verify_account_grants(**base_bak_kwargs):
        errors.append("valid backup grants unexpectedly failed")
    if not mod.verify_account_grants(**{**base_bak_kwargs, "root_global_grants": ""}):
        errors.append("verify_db_grants accepted backup missing SHOW_ROUTINE in mysql.global_grants")
    if not mod.verify_account_grants(**{**base_bak_kwargs, "root_global_grants": "SHOW_ROUTINE\tY"}):
        errors.append("verify_db_grants accepted backup SHOW_ROUTINE with WITH_GRANT_OPTION=Y")

    return errors


def _make_valid_release(releases_dir: Path, name: str) -> Path:
    d = releases_dir / name
    d.mkdir(parents=True, exist_ok=True)
    for f in ("compose.staging.yaml", "nginx.conf", "security-headers.conf", "cors-origins.conf"):
        (d / f).write_text(f"# {name} {f}\n", encoding="utf-8")
    sha = "a" * 64
    (d / "images.env").write_text(
        f"API_IMAGE=ghcr.io/owner/repo-api@sha256:{sha}\n"
        f"AI_IMAGE=ghcr.io/owner/repo-ai@sha256:{sha}\n"
        f"WEB_IMAGE=ghcr.io/owner/repo-web@sha256:{sha}\n",
        encoding="utf-8",
    )
    return d


def check_release_manager_tests() -> list[str]:
    """Unit tests for deploy/release_manager.py covering all 5 required failure/promotion scenarios (astra-R3-P1-5, P1-6, opus-R5-1)."""
    errors: list[str] = []
    rm = _load_module("release_manager", ROOT / "deploy/release_manager.py")

    def expect_raises(label: str, fn):
        try:
            fn()
            errors.append(f"release_manager unexpectedly succeeded: {label}")
        except Exception:
            pass

    # 0. Preflight rejects non-symlink previous, broken symlink, or marked-failed target
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        (stg / "previous").mkdir()
        expect_raises("preflight non-symlink previous dir", lambda: rm.preflight_check_links(stg))
        (stg / "previous").rmdir()
        os.symlink("releases/rel-missing", stg / "current")
        expect_raises("preflight broken current symlink", lambda: rm.preflight_check_links(stg))
        (stg / "current").unlink()
        bad_rel = _make_valid_release(rel_root, "rel-20261225T000001Z.bad")
        (bad_rel / rm.FAILED_MARKER).write_text("{}", encoding="utf-8")
        os.symlink(f"releases/{bad_rel.name}", stg / "current")
        expect_raises("preflight current pointing to marked-failed dir", lambda: rm.preflight_check_links(stg))

    # 1. Promotion failure (current switch fails after previous updated -> previous restored; rollback succeeds -> candidate renamed)
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")

        def fail_on_current(target: str, link_path: Path):
            if link_path.name == "current":
                raise OSError("simulated rename failure on current")
            rm.atomic_symlink(target, link_path)

        prev = rm.preflight_check_links(stg)
        expect_raises("promote failure on current", lambda: rm.promote_release(stg, r2, prev, symlink_fn=fail_on_current))
        if (stg / "current").resolve() != r1.resolve():
            errors.append("promotion failure altered current symlink")
        if (stg / "previous").resolve() != r0.resolve():
            errors.append("promotion failure did not restore previous symlink")
        res = rm.handle_failed_candidate(stg, r2, rollout_started=True, rollback_succeeded=True)
        if res["action"] != "renamed" or not (rel_root / f"failed-{r2.name}").is_dir() or r2.exists():
            errors.append(f"promotion failure + rollback_succeeded did not rename candidate: {res}")

    # 2. Rollback succeeds -> candidate renamed to failed-rel-*, current/previous intact, failed dir rejected
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")
        res = rm.handle_failed_candidate(stg, r2, rollout_started=True, rollback_succeeded=True)
        failed_p = rel_root / f"failed-{r2.name}"
        if res["action"] != "renamed" or not failed_p.is_dir() or not (failed_p / rm.FAILED_MARKER).is_file():
            errors.append(f"rollback succeeded did not produce marked failed-rel-* dir: {res}")
        if (stg / "current").resolve() != r1.resolve():
            errors.append("rollback succeeded changed current link")
        expect_raises("validate_release_dir rejects failed-rel-*", lambda: rm.validate_release_dir(failed_p))

    # 3. Rollback fails -> candidate stays IN PLACE at original rel-* path with .failed-release; prune protects it
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")
        res = rm.handle_failed_candidate(stg, r2, rollout_started=True, rollback_succeeded=False)
        if res["action"] != "marked_in_place" or not r2.is_dir() or not (r2 / rm.FAILED_MARKER).is_file():
            errors.append(f"rollback failed did not keep candidate in place with marker: {res}")
        if (rel_root / f"failed-{r2.name}").exists():
            errors.append("rollback failed must NOT rename candidate to failed-rel-*")
        if (stg / "current").resolve() != r1.resolve():
            errors.append("rollback failed changed current link")
        expect_raises("validate_release_dir rejects marked-in-place dir", lambda: rm.validate_release_dir(r2))
        rm.prune_releases(stg, keep_healthy=1, keep_failed=0)
        if not r2.is_dir() or not r1.is_dir():
            errors.append("prune_releases deleted protected unrecovered failed candidate or current dir")

    # 4. First deploy fails (no current/previous) -> candidate stays IN PLACE with .failed-release; no links created
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        prev = rm.preflight_check_links(stg)
        if prev is not None:
            errors.append("first deploy preflight expected None")
        res = rm.handle_failed_candidate(stg, r1, rollout_started=True, rollback_succeeded=False)
        if res["action"] != "marked_in_place" or not r1.is_dir() or not (r1 / rm.FAILED_MARKER).is_file():
            errors.append(f"first deploy failed did not mark candidate in place: {res}")
        if os.path.lexists(stg / "current") or os.path.lexists(stg / "previous"):
            errors.append("first deploy failed unexpectedly created current or previous link")
        expect_raises("validate_release_dir rejects first-deploy failed dir", lambda: rm.validate_release_dir(r1))
        rm.prune_releases(stg, keep_healthy=1, keep_failed=0)
        if not r1.is_dir():
            errors.append("prune_releases deleted first-deploy unrecovered failed dir")

    # 5. Two consecutive failures then one success
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "current")

        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        rm.handle_failed_candidate(stg, r1, rollout_started=True, rollback_succeeded=False)
        time.sleep(0.01)

        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.handle_failed_candidate(stg, r2, rollout_started=True, rollback_succeeded=False)
        if not r1.is_dir() or not r2.is_dir() or (stg / "current").resolve() != r0.resolve():
            errors.append("two consecutive failures corrupted earlier dirs or current link")

        prev = rm.preflight_check_links(stg)
        if prev is None or prev.resolve() != r0.resolve():
            errors.append(f"preflight after 2 failures returned {prev} instead of {r0}")
        r3 = _make_valid_release(rel_root, "rel-20261225T000003Z.333")
        rm.promote_release(stg, r3, prev)
        rm.prune_releases(stg, promoted_release=r3)
        if (stg / "current").resolve() != r3.resolve():
            errors.append("third attempt did not promote current to r3")
        if (stg / "previous").resolve() != r0.resolve():
            errors.append("third attempt did not set previous to last healthy r0")
        if (stg / rm.UNRECOVERED_POINTER).exists():
            errors.append("successful promotion did not clear .last-unrecovered-failed guard")
        expect_raises("r1 remains rejected after r3 success", lambda: rm.validate_release_dir(r1))
        expect_raises("r2 remains rejected after r3 success", lambda: rm.validate_release_dir(r2))

    # 6. handle_failed_candidate rejects directories outside releases/ or without rel- prefix (opus-R6-3)
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        outside_rel = stg / "outside" / "rel-x"
        outside_rel.mkdir(parents=True)
        sentinel = outside_rel / "keep.txt"
        sentinel.write_text("keep\n", encoding="utf-8")
        for rs, rb in ((False, False), (True, True), (True, False)):
            try:
                rm.handle_failed_candidate(stg, outside_rel, rollout_started=rs, rollback_succeeded=rb)
                errors.append(f"handle_failed_candidate unexpectedly accepted outside dir (rs={rs}, rb={rb})")
            except rm.ReleaseError:
                pass
        if not outside_rel.is_dir() or not sentinel.is_file() or (outside_rel / rm.FAILED_MARKER).exists():
            errors.append("handle_failed_candidate modified or deleted directory outside releases/")

        non_rel = rel_root / "other-x"
        non_rel.mkdir()
        try:
            rm.handle_failed_candidate(stg, non_rel, rollout_started=False, rollback_succeeded=False)
            errors.append("handle_failed_candidate unexpectedly accepted non-rel-* directory inside releases/")
        except rm.ReleaseError:
            pass
        if not non_rel.is_dir():
            errors.append("handle_failed_candidate deleted non-rel-* directory inside releases/")

    return errors


def check_backup_config_precedence_tests() -> list[str]:
    """Regression tests for scripts/backup/backup-mysql.sh backup.env precedence (astra-R3-P1-2)."""
    errors: list[str] = []
    script = ROOT / "scripts/backup/backup-mysql.sh"

    def run_cfg(env_dir: Path, root_dir: Path, extra_env: dict[str, str] | None = None) -> dict[str, str]:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "LUNCH_ROOT": str(root_dir),
            "LUNCH_ENV_DIR": str(env_dir),
            "BACKUP_TEST_PRINT_EFFECTIVE_CONFIG": "true",
            "UNRELATED_CANARY_VAR": "SHOULD_NOT_BE_PRINTED_998877",
        }
        if extra_env:
            env.update(extra_env)
        proc = subprocess.run(["bash", str(script)], cwd=ROOT, env=env, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"backup-mysql.sh config test failed (rc={proc.returncode}): {proc.stderr.strip()}")
        if "UNRELATED_CANARY_VAR" in proc.stdout or "SHOULD_NOT_BE_PRINTED_998877" in proc.stdout:
            raise RuntimeError("backup-mysql.sh config dump leaked unrelated environment variable")
        out: dict[str, str] = {}
        for ln in proc.stdout.splitlines():
            if "=" in ln:
                k, v = ln.split("=", 1)
                out[k] = v
        return out

    with tempfile.TemporaryDirectory() as td:
        root_dir = Path(td) / "root"
        env_dir = Path(td) / "env"
        root_dir.mkdir(mode=0o700)
        env_dir.mkdir(mode=0o700)
        benv = env_dir / "backup.env"

        # Case 1 & 2: Only backup.env sets BACKUP_CRYPTO=age, custom BACKUP_DIR & retention days
        benv.write_text(
            f"BACKUP_CRYPTO=age\n"
            f"BACKUP_PUBLIC_KEY=/tmp/pub.age\n"
            f"BACKUP_DIR={root_dir}/custom-backups\n"
            f"LOCAL_RETENTION_DAYS=14\n"
            f"R2_REMOTE=r2:bucket/mysql\n"
            f"R2_RETENTION_DAYS=30\n",
            encoding="utf-8",
        )
        os.chmod(benv, 0o600)
        cfg1 = run_cfg(env_dir, root_dir)
        if cfg1.get("BACKUP_CRYPTO") != "age":
            errors.append(f"backup.env BACKUP_CRYPTO=age was masked (got {cfg1.get('BACKUP_CRYPTO')!r})")
        if cfg1.get("BACKUP_DIR") != f"{root_dir}/custom-backups":
            errors.append(f"backup.env BACKUP_DIR was masked (got {cfg1.get('BACKUP_DIR')!r})")
        if cfg1.get("LOCAL_RETENTION_DAYS") != "14" or cfg1.get("R2_RETENTION_DAYS") != "30":
            errors.append(f"backup.env retention days masked (got local={cfg1.get('LOCAL_RETENTION_DAYS')!r}, r2={cfg1.get('R2_RETENTION_DAYS')!r})")

        # Case 3: Process env overrides backup.env
        cfg2 = run_cfg(
            env_dir,
            root_dir,
            {"BACKUP_CRYPTO": "openssl-cms", "LOCAL_RETENTION_DAYS": "5", "R2_RETENTION_DAYS": "9"},
        )
        if cfg2.get("BACKUP_CRYPTO") != "openssl-cms" or cfg2.get("LOCAL_RETENTION_DAYS") != "5" or cfg2.get("R2_RETENTION_DAYS") != "9":
            errors.append(f"process env did not override backup.env: {cfg2}")
        if cfg2.get("BACKUP_DIR") != f"{root_dir}/custom-backups":
            errors.append(f"unset process env key did not inherit backup.env value: {cfg2}")

        # Case 4: Neither file nor process env sets keys -> defaults apply
        benv.unlink()
        cfg3 = run_cfg(env_dir, root_dir)
        if (
            cfg3.get("BACKUP_CRYPTO") != "openssl-cms"
            or cfg3.get("BACKUP_DIR") != f"{root_dir}/backups"
            or cfg3.get("LOCAL_RETENTION_DAYS") != "3"
            or cfg3.get("R2_RETENTION_DAYS") != "7"
        ):
            errors.append(f"defaults did not apply when neither env nor backup.env set values: {cfg3}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-tables-file", type=Path, default=None)
    parser.add_argument("--skip-compose", action="store_true", help="Skip docker compose config check (for non-Docker jobs)")
    args = parser.parse_args()

    checks: dict[str, list[str]] = {}
    if not args.skip_compose:
        checks["compose.staging.yaml"] = check_compose_staging()
    checks["memory profiles"] = check_memory_profiles()
    checks["nginx staging/local rules & parity"] = check_nginx_parity()
    checks["DDL parser RENAME COLUMN/INDEX/KEY tests"] = check_ddl_parser_tests()
    checks["db-app-grants.json vs migrations"] = check_db_app_grants(args.live_tables_file)
    checks["flyway version query single-source"] = check_flyway_version_queries()
    checks["init-db-users.sh & staging.sh safety"] = check_init_db_users_safety()
    checks["restore-drill.sh safety"] = check_restore_drill_safety()
    checks["validate_staging_env & env_file tests"] = check_staging_env_validator_tests()
    checks["verify_db_grants.py unit tests"] = check_verify_db_grants_tests()
    checks["release_manager.py 5-scenario tests"] = check_release_manager_tests()
    checks["backup-mysql.sh config precedence tests"] = check_backup_config_precedence_tests()

    failed = False
    for name, errs in checks.items():
        print(f"{name}: {'ok' if not errs else f'{len(errs)} error(s)'}")
        for err in errs:
            print(f"  - {err}")
        failed |= bool(errs)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
