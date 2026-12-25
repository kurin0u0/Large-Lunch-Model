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
import contextlib
import io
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

    for svc_name in ("migration", "api"):
        svc_env = (services.get(svc_name) or {}).get("environment") or {}
        if str(svc_env.get("DB_PORT", "")) != "3306":
            errors.append(f"service {svc_name} must pin environment.DB_PORT='3306' (got {svc_env.get('DB_PORT')!r})")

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

    # astra-R4-P1-4: no script under deploy/ or scripts/ may read FLYWAY_VERSION_SQL_FILE override
    self_path = Path(__file__).resolve()
    for base_dir in (ROOT / "deploy", ROOT / "scripts"):
        for path in sorted(base_dir.rglob("*")):
            if not path.is_file() or path.resolve() == self_path:
                continue
            if path.suffix not in (".sh", ".py"):
                continue
            txt = path.read_text(encoding="utf-8", errors="ignore")
            non_c = "\n".join(ln for ln in txt.splitlines() if not ln.lstrip().startswith("#"))
            if "FLYWAY_VERSION_SQL_FILE" in non_c:
                errors.append(f"{path.relative_to(ROOT)} must not read FLYWAY_VERSION_SQL_FILE override")

    return errors


def _check_staging_state_markers(stg_text: str) -> list[str]:
    """Static assertions for trap state markers and hook ordering in deploy/staging.sh (opus-R8-5)."""
    errors: list[str] = []
    code_lines = [
        (lineno, ln.strip())
        for lineno, ln in enumerate(stg_text.splitlines(), start=1)
        if ln.strip() and not ln.lstrip().startswith("#")
    ]

    # 1. ROLLOUT_STARTED=true appears exactly once, after mark-in-progress and before first candidate rollout call
    mark_idxs = [i for i, (_, s) in enumerate(code_lines) if "mark-in-progress" in s and "RELEASE_MANAGER" in s]
    rollout_flag_idxs = [i for i, (_, s) in enumerate(code_lines) if s == "ROLLOUT_STARTED=true"]
    rollout_call_idxs = [i for i, (_, s) in enumerate(code_lines) if re.search(r'\brollout\s+"\$CANDIDATE_DIR"', s)]
    if len(rollout_flag_idxs) != 1:
        errors.append(
            f"deploy/staging.sh must contain ROLLOUT_STARTED=true exactly once (found {len(rollout_flag_idxs)})"
        )
    elif len(mark_idxs) != 1 or len(rollout_call_idxs) != 1:
        errors.append(
            f"deploy/staging.sh missing unique mark-in-progress ({len(mark_idxs)}) or rollout call ({len(rollout_call_idxs)})"
        )
    else:
        mark_i, flag_i, call_i = mark_idxs[0], rollout_flag_idxs[0], rollout_call_idxs[0]
        if not (mark_i < flag_i < call_i):
            errors.append(
                f"deploy/staging.sh ROLLOUT_STARTED=true (line {code_lines[flag_i][0]}) must appear after "
                f"mark-in-progress (line {code_lines[mark_i][0]}) and before rollout (line {code_lines[call_i][0]})"
            )
        elif any(re.search(r"\brollout\b", s) for _, s in code_lines[mark_i + 1 : flag_i]):
            errors.append("deploy/staging.sh must set ROLLOUT_STARTED=true before the first rollout invocation")

    # 2. PROMOTION_STARTED=true appears exactly once, after PRIOR_PREVIOUS_TARGET="$(readlink and immediately before if ! python3 "$RELEASE_MANAGER" promote
    prior_prev_idxs = [i for i, (_, s) in enumerate(code_lines) if s.startswith('PRIOR_PREVIOUS_TARGET="$(readlink')]
    promo_flag_idxs = [i for i, (_, s) in enumerate(code_lines) if s == "PROMOTION_STARTED=true"]
    promote_if_idxs = [i for i, (_, s) in enumerate(code_lines) if s.startswith('if ! python3 "$RELEASE_MANAGER" promote')]
    if len(promo_flag_idxs) != 1:
        errors.append(
            f"deploy/staging.sh must contain PROMOTION_STARTED=true exactly once (found {len(promo_flag_idxs)})"
        )
    elif len(prior_prev_idxs) != 1 or len(promote_if_idxs) != 1:
        errors.append(
            f"deploy/staging.sh missing unique PRIOR_PREVIOUS_TARGET readlink ({len(prior_prev_idxs)}) or promote check ({len(promote_if_idxs)})"
        )
    else:
        prior_i, promo_i, if_i = prior_prev_idxs[0], promo_flag_idxs[0], promote_if_idxs[0]
        if not (prior_i < promo_i and promo_i + 1 == if_i):
            errors.append(
                f"deploy/staging.sh PROMOTION_STARTED=true (line {code_lines[promo_i][0]}) must appear after "
                f'PRIOR_PREVIOUS_TARGET="$(readlink (line {code_lines[prior_i][0]}) and immediately before '
                f'if ! python3 "$RELEASE_MANAGER" promote (line {code_lines[if_i][0]})'
            )

    # 3. run_reconcile_promotion() { definition appears before init_deploy_traps invocation
    reconcile_def_idxs = [i for i, (_, s) in enumerate(code_lines) if s == "run_reconcile_promotion() {"]
    init_traps_idxs = [i for i, (_, s) in enumerate(code_lines) if s == "init_deploy_traps"]
    if len(reconcile_def_idxs) != 1 or len(init_traps_idxs) != 1:
        errors.append(
            f"deploy/staging.sh missing unique run_reconcile_promotion() definition ({len(reconcile_def_idxs)}) "
            f"or init_deploy_traps call ({len(init_traps_idxs)})"
        )
    elif not (reconcile_def_idxs[0] < init_traps_idxs[0]):
        errors.append(
            f"deploy/staging.sh run_reconcile_promotion() (line {code_lines[reconcile_def_idxs[0]][0]}) "
            f"must be defined before init_deploy_traps (line {code_lines[init_traps_idxs[0]][0]})"
        )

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
    stg_text = (ROOT / "deploy/staging.sh").read_text(encoding="utf-8")
    stg_non_comment = "\n".join(ln for ln in stg_text.splitlines() if not ln.lstrip().startswith("#"))
    if "verify_db_grants.py" not in stg_non_comment:
        errors.append("deploy/staging.sh must invoke shared deploy/verify_db_grants.py")
    if "REFUSED_AUTO_UNMIGRATED_NONEMPTY" not in non_comment:
        errors.append("deploy/init-db-users.sh must emit stable REFUSED_AUTO_UNMIGRATED_NONEMPTY refusal marker")

    # astra-R4-P1-3: reject_staging_test_env_vars must execute BEFORE the first docker command in deploy/staging.sh
    rej_idx = stg_non_comment.find("reject_staging_test_env_vars")
    docker_match = re.search(r"\bdocker\b", stg_non_comment)
    if rej_idx == -1:
        errors.append("deploy/staging.sh must invoke reject_staging_test_env_vars")
    elif docker_match is not None and rej_idx > docker_match.start():
        errors.append("deploy/staging.sh must call reject_staging_test_env_vars BEFORE the first docker command")

    # astra-R4-P1-3: pre-deploy backup verification must run BEFORE run_migration
    vb_idx = stg_non_comment.find("VERIFY_BACKUP_PY")
    mig_idx = stg_non_comment.find("run_migration()")
    if vb_idx == -1 or mig_idx == -1 or vb_idx > mig_idx:
        errors.append("deploy/staging.sh must verify pre-deploy backup artifacts BEFORE run_migration")

    # opus-R8-5: verify ROLLOUT_STARTED=true, PROMOTION_STARTED=true, and run_reconcile_promotion ordering in deploy/staging.sh
    errors.extend(_check_staging_state_markers(stg_text))

    # astra-R4-P1-5: both init-db-users.sh and staging.sh must pass --managed-users and ROOT_MYSQL_USERS
    for rel, txt in (("deploy/init-db-users.sh", non_comment), ("deploy/staging.sh", stg_non_comment)):
        if "--managed-users" not in txt or "ROOT_MYSQL_USERS" not in txt:
            errors.append(f"{rel} must pass --managed-users and ROOT_MYSQL_USERS to verify_db_grants.py")

    # astra-R4-P3-5: auxiliary scripts must use release_manager.py resolve-compose
    for rel in ("deploy/init-db-users.sh", "scripts/backup/backup-mysql.sh", "scripts/ops/health-monitor.sh"):
        t = (ROOT / rel).read_text(encoding="utf-8")
        nc = "\n".join(ln for ln in t.splitlines() if not ln.lstrip().startswith("#"))
        if "resolve-compose" not in nc:
            errors.append(f"{rel} must use release_manager.py resolve-compose instead of ad-hoc current checks")

    # astra-R4-P2-7: backup-mysql.sh and health-monitor.sh must share scripts/ops/backup_config.sh
    for rel in ("scripts/backup/backup-mysql.sh", "scripts/ops/health-monitor.sh"):
        t = (ROOT / rel).read_text(encoding="utf-8")
        nc = "\n".join(ln for ln in t.splitlines() if not ln.lstrip().startswith("#"))
        if "backup_config.sh" not in nc or "resolve_backup_config" not in nc:
            errors.append(f"{rel} must share scripts/ops/backup_config.sh resolve_backup_config")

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

    # astra-R6-P3-4 & astra-R6-P3-5: CI cleanup excludes sentinel from generic probe sweep; c6 sets flag right after CREATE USER
    ci_text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    if 'list_new_probe_dbs ""' in ci_text:
        errors.append('astra-R6-P3-4: .github/workflows/ci.yml cleanup must pass "largexlunch_ci" to list_new_probe_dbs so generic sweep never drops sentinel')
    if 'list_new_probe_dbs "largexlunch_ci" 2>/dev/null' not in ci_text:
        errors.append('astra-R6-P3-4: .github/workflows/ci.yml cleanup missing list_new_probe_dbs "largexlunch_ci" guard')
    c6_create = """mysql_root_ci -e "CREATE USER 'llm_app'@'192.0.2.%' IDENTIFIED BY '${APP_PW}' REQUIRE SSL;" """.strip()
    c6_flag = "CREATED_C6_USER=true"
    c6_grant = """mysql_root_ci -e "GRANT SELECT ON large_lunch_ci.catalog_state TO 'llm_app'@'192.0.2.%';" """.strip()
    idx_cr = ci_text.find(c6_create)
    idx_fl = ci_text.find(c6_flag)
    idx_gr = ci_text.find(c6_grant)
    if idx_cr == -1 or idx_fl == -1 or idx_gr == -1 or not (idx_cr < idx_fl < idx_gr):
        errors.append("astra-R6-P3-5: .github/workflows/ci.yml c6 must run CREATE USER, set CREATED_C6_USER=true, then run GRANT separately")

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
        bad_env_files.extend([
            ("backslash in password", f"DB_APP_PASSWORD=abc\\{canary}\n"),
            ("backslash escape sequence", f"DB_MIGRATION_PASSWORD=foo\\n{canary}\n"),
        ])
        for label, content in bad_env_files:
            fpath = td_path / "test.env"
            fpath.write_bytes(content.encode("utf-8"))
            try:
                env_mod.parse_strict_env_file(fpath)
                errors.append(f"env_file unexpectedly accepted invalid file: {label}")
            except env_mod.EnvFileSyntaxError as exc:
                if canary in str(exc):
                    errors.append(f"env_file leaked canary value in error for '{label}': {exc}")

        # astra-R4-P2-4: raw byte file-level tests through parse_strict_env_file() for CR/CRLF, VT, FF, DEL, NEL, U+2028/U+2029
        bad_raw_byte_files = [
            ("CRLF line ending", f"A=1\r\nB={canary}\n".encode("utf-8")),
            ("lone CR separator", f"A=1\rB={canary}\n".encode("utf-8")),
            ("vertical tab separator", f"A=1\x0bB={canary}\n".encode("utf-8")),
            ("form feed separator", f"A=1\x0cB={canary}\n".encode("utf-8")),
            ("BEL control char", f"A={canary}\x07\n".encode("utf-8")),
            ("DEL control char", f"A={canary}\x7f\n".encode("utf-8")),
            ("U+0085 NEL separator", f"A=1\u0085B={canary}\n".encode("utf-8")),
            ("U+2028 line separator", f"A=1\u2028B={canary}\n".encode("utf-8")),
            ("U+2029 paragraph separator", f"A=1\u2029B={canary}\n".encode("utf-8")),
        ]
        for label, raw_bytes in bad_raw_byte_files:
            fpath = td_path / "raw.env"
            fpath.write_bytes(raw_bytes)
            try:
                env_mod.parse_strict_env_file(fpath)
                errors.append(f"env_file unexpectedly accepted raw byte file: {label}")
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
        ("non-3306 DB_PORT", {**base_api, "DB_PORT": "3307"}),
        ("canary DB_PORT", {**base_api, "DB_PORT": canary}),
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

    # astra-R4-P1-5: managed account exclusive '%' host + zero anonymous account verification
    all_4 = ["llm_migrator", "llm_app", "llm_backup", "llm_monitor"]
    clean_users = "llm_migrator\t%\nllm_app\t%\nllm_backup\t%\nllm_monitor\t%\n"
    if mod.verify_account_grants(**base_app_kwargs, managed_users=all_4, root_mysql_users=clean_users):
        errors.append("verify_db_grants rejected clean 4 managed users with host '%'")

    extra_host_errs = mod.verify_account_grants(
        **base_app_kwargs,
        managed_users=all_4,
        root_mysql_users=clean_users + "llm_app\t192.0.2.%\n",
    )
    if not any("llm_app@192.0.2.%" in e for e in extra_host_errs):
        errors.append(f"verify_db_grants failed to reject non-'%' host llm_app@192.0.2.%: {extra_host_errs}")

    anon_errs = mod.verify_account_grants(
        **base_app_kwargs,
        managed_users=all_4,
        root_mysql_users="\tlocalhost\n" + clean_users,
    )
    if not any("''@'localhost'" in e for e in anon_errs):
        errors.append(f"verify_db_grants failed to reject anonymous account ''@'localhost': {anon_errs}")

    anon_pct_errs = mod.verify_account_grants(
        **base_app_kwargs,
        managed_users=all_4,
        root_mysql_users=clean_users + "\t%\n",
    )
    if not any("''@'%'" in e for e in anon_pct_errs):
        errors.append(f"verify_db_grants failed to reject anonymous account ''@'%': {anon_pct_errs}")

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

    # 7. astra-R4-P1-1: reconcile_promotion covers both post-commit death and pre-commit failure recovery
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")

        # 7a: current ALREADY switched to r2 before promote exited non-zero -> returns "promoted"
        rm.atomic_symlink(f"releases/{r1.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r2.name}", stg / "current")
        st_prom = rm.reconcile_promotion(stg, r2, r1, f"releases/{r0.name}")
        if st_prom != "promoted" or (stg / "current").resolve() != r2.resolve():
            errors.append(f"reconcile_promotion did not detect already-promoted state: {st_prom}")

        # 7b: previous updated to r1, current still r1 (died before switch) -> restores both links, returns "not_promoted"
        rm.atomic_symlink(f"releases/{r1.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")
        st_not = rm.reconcile_promotion(stg, r2, r1, f"releases/{r0.name}")
        if st_not != "not_promoted" or (stg / "current").resolve() != r1.resolve() or (stg / "previous").resolve() != r0.resolve():
            errors.append(f"reconcile_promotion did not restore both links to r1/r0: {st_not}")

        # 7c: reconcile restore failure -> raises PromotionRecoveryError and writes marker
        rm.atomic_symlink(f"releases/{r1.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")
        def always_fail_symlink(_t: str, _p: Path):
            raise OSError("disk read-only")
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                rm.reconcile_promotion(stg, r2, r1, f"releases/{r0.name}", symlink_fn=always_fail_symlink)
            errors.append("reconcile_promotion unexpectedly succeeded when symlink restore failed")
        except rm.PromotionRecoveryError as exc:
            if "Manual repair required" not in str(exc):
                errors.append(f"reconcile_promotion error missing manual repair guidance: {exc}")
        if not (stg / rm.PROMOTION_RECOVERY_MARKER).is_file():
            errors.append("reconcile_promotion failure did not write .promotion-recovery-needed marker")

    # 8. astra-R4-P2-1: promote_release preserves BOTH exceptions when restoring previous fails, exits 6, protects dirs
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")

        def fail_current(target: str, link_path: Path):
            if link_path.name == "current":
                raise OSError("primary current switch failed")
            rm.atomic_symlink(target, link_path)

        def fail_restore(_t: str, _p: Path):
            raise OSError("secondary previous restore failed")

        try:
            rm.promote_release(stg, r2, r1, symlink_fn=fail_current, restore_symlink_fn=fail_restore)
            errors.append("promote_release unexpectedly succeeded on double failure")
        except rm.PromotionRecoveryError as exc:
            msg = str(exc)
            if "primary current switch failed" not in msg or "secondary previous restore failed" not in msg or "Manual repair required" not in msg:
                errors.append(f"promote_release double failure did not preserve both exceptions: {msg}")

        if not (stg / rm.PROMOTION_RECOVERY_MARKER).is_file():
            errors.append("promote_release double failure did not write .promotion-recovery-needed")
        # astra-R5-P2-3: prune must REFUSE while .promotion-recovery-needed exists, leaving all dirs intact
        try:
            rm.prune_releases(stg, keep_healthy=0, keep_failed=0)
            errors.append("prune_releases unexpectedly succeeded while .promotion-recovery-needed existed")
        except rm.PromotionRecoveryError:
            pass
        for d in (r0, r1, r2):
            if not d.is_dir():
                errors.append(f"prune_releases deleted protected recovery dir {d.name}")
        # CLI preflight must exit 6 while recovery marker exists
        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf):
            rc_pref = rm.main(["preflight", "--staging-dir", str(stg)])
        if rc_pref != 6 or "manual repair" not in err_buf.getvalue().lower():
            errors.append(f"preflight with .promotion-recovery-needed expected exit 6 + manual repair msg, got rc={rc_pref}")

    # 9. astra-R4-P2-2 & P2-3: 3 consecutive in-place failures without newer promotion stay protected; old current cannot clear guard
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "current")

        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        r3 = _make_valid_release(rel_root, "rel-20261225T000003Z.333")
        for cand in (r1, r2, r3):
            rm.handle_failed_candidate(stg, cand, rollout_started=True, rollback_succeeded=False)

        # Default prune MUST protect all 3 in-place failed dirs newer than current (r0)
        rm.prune_releases(stg, keep_healthy=1, keep_failed=2)
        for cand in (r1, r2, r3):
            if not cand.is_dir():
                errors.append(f"prune_releases deleted in-place failed candidate {cand.name} before newer promotion")

        # Passing OLD current (r0) as --promoted-release MUST NOT clear .last-unrecovered-failed or delete r1/r2/r3
        rm.prune_releases(stg, promoted_release=r0, keep_healthy=1, keep_failed=0)
        if not (stg / rm.UNRECOVERED_POINTER).is_file():
            errors.append("prune_releases cleared .last-unrecovered-failed when passed older current release")
        for cand in (r1, r2, r3):
            if not cand.is_dir():
                errors.append(f"prune_releases with old current deleted {cand.name}")

        # Promoting a newer release r4 clears guard and allows retention (keep_failed=2 -> removes r1, keeps r2 & r3)
        r4 = _make_valid_release(rel_root, "rel-20261225T000004Z.444")
        rm.promote_release(stg, r4, r0)
        res_prune = rm.prune_releases(stg, promoted_release=r4, keep_healthy=2, keep_failed=2)
        if (stg / rm.UNRECOVERED_POINTER).exists():
            errors.append("prune_releases did not clear .last-unrecovered-failed after newer r4 promotion")
        if r1.name not in res_prune["removed_failed"] or r1.exists() or not r2.is_dir() or not r3.is_dir():
            errors.append(f"unexpected retention after r4 promotion: {res_prune}")

    # 10. astra-R4-P1-2: preflight handling of stale .deploy-in-progress marker
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "current")
        rm.mark_deploy_in_progress(stg, r1, r0)
        if not (stg / rm.IN_PROGRESS_MARKER).is_file():
            errors.append("mark_deploy_in_progress did not write .deploy-in-progress")
        warn_buf = io.StringIO()
        with contextlib.redirect_stderr(warn_buf):
            cur_after = rm.preflight_check_links(stg)
        if "WARNING:" not in warn_buf.getvalue():
            errors.append("preflight with stale in-progress marker did not emit WARNING on stderr")
        if cur_after is None or cur_after.resolve() != r0.resolve():
            errors.append(f"preflight with stale in-progress marker returned wrong current: {cur_after}")
        if (stg / rm.IN_PROGRESS_MARKER).exists():
            errors.append("preflight did not remove stale .deploy-in-progress marker")
        if not (r1 / rm.FAILED_MARKER).is_file():
            errors.append("preflight did not mark stale non-current in-progress candidate in place")

        # Stale marker pointing to already-promoted current must NOT mark current as failed
        rm.mark_deploy_in_progress(stg, r0, None)
        warn_buf2 = io.StringIO()
        with contextlib.redirect_stderr(warn_buf2):
            cur_after2 = rm.preflight_check_links(stg)
        if "WARNING:" not in warn_buf2.getvalue():
            errors.append("preflight with stale in-progress marker (matching current) did not emit WARNING")
        if cur_after2 is None or cur_after2.resolve() != r0.resolve():
            errors.append("preflight altered current when stale marker matched current")
        if (r0 / rm.FAILED_MARKER).exists() or (stg / rm.IN_PROGRESS_MARKER).exists():
            errors.append("preflight wrongly marked current failed or left stale marker behind")

    # 11. astra-R4-P3-4: prune_releases reports rmtree errors and never claims unremoved dir was deleted
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")

        def fail_rm(_p: Path):
            raise PermissionError("simulated unlink EACCES")

        try:
            rm.prune_releases(stg, keep_healthy=1, keep_failed=0, rmtree_fn=fail_rm)
            errors.append("prune_releases swallowed rmtree PermissionError")
        except rm.ReleaseError as exc:
            if "simulated unlink EACCES" not in str(exc):
                errors.append(f"prune_releases error did not report rmtree failure: {exc}")
        if not r0.is_dir():
            errors.append("r0 unexpectedly disappeared on failed rmtree")

        def noop_rm(_p: Path):
            pass

        try:
            rm.prune_releases(stg, keep_healthy=1, keep_failed=0, rmtree_fn=noop_rm)
            errors.append("prune_releases did not detect directory still present after noop rmtree")
        except rm.ReleaseError:
            pass

    # 12. astra-R4-P3-5: resolve_current_compose validates current strictly and falls back only when absent
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        if rm.resolve_current_compose(stg) != stg / "compose.staging.yaml":
            errors.append("resolve_current_compose did not fall back to staging/compose.staging.yaml when current absent")
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "current")
        if rm.resolve_current_compose(stg) != r0.resolve() / "compose.staging.yaml":
            errors.append("resolve_current_compose did not return valid current compose path")
        # Pointing to failed-rel-* (even WITHOUT .failed-release) must be rejected
        bad_f = rel_root / "failed-rel-20261225T000000Z.000"
        os.rename(r0, bad_f)
        rm.atomic_symlink(f"releases/{bad_f.name}", stg / "current")
        expect_raises("resolve_current_compose rejects failed-rel-* without marker", lambda: rm.resolve_current_compose(stg))
        # Pointing outside releases/ must be rejected
        outside = stg / "outside-rel"
        outside.mkdir()
        (outside / "compose.staging.yaml").write_text("services: {}\n", encoding="utf-8")
        rm.atomic_symlink("outside-rel", stg / "current")
        expect_raises("resolve_current_compose rejects target outside releases/", lambda: rm.resolve_current_compose(stg))

    # 13. astra-R5-P1-2: reconcile_promotion reads before writing, skips already-correct links, warns on write failure
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")

        # 13a: Both links already correct + symlink_fn raises -> returns not_promoted, 0 calls, no recovery marker
        calls_13a: list[str] = []
        def boom_symlink(target: str, link_path: Path):
            calls_13a.append(f"{link_path.name}->{target}")
            raise OSError("read-only filesystem")

        st_13a = rm.reconcile_promotion(stg, r2, r1, f"releases/{r0.name}", symlink_fn=boom_symlink)
        if st_13a != "not_promoted" or calls_13a:
            errors.append(f"astra-R5-P1-2 (13a): expected not_promoted with 0 symlink calls, got state={st_13a!r}, calls={calls_13a}")
        if (stg / rm.PROMOTION_RECOVERY_MARKER).exists():
            errors.append("astra-R5-P1-2 (13a): unexpectedly wrote .promotion-recovery-needed when links were already valid")

        # 13b: Only previous mismatched -> repairs ONLY previous, returns not_promoted, no recovery marker
        rm.atomic_symlink(f"releases/{r1.name}", stg / "previous")
        calls_13b: list[str] = []
        def track_symlink(target: str, link_path: Path):
            calls_13b.append(link_path.name)
            rm.atomic_symlink(target, link_path)

        st_13b = rm.reconcile_promotion(stg, r2, r1, f"releases/{r0.name}", symlink_fn=track_symlink)
        if st_13b != "not_promoted" or calls_13b != ["previous"]:
            errors.append(f"astra-R5-P1-2 (13b): expected not_promoted with only previous repaired, got state={st_13b!r}, calls={calls_13b}")
        if (stg / "previous").resolve() != r0.resolve() or (stg / "current").resolve() != r1.resolve():
            errors.append("astra-R5-P1-2 (13b): links did not match r1/r0 after repair")
        if (stg / rm.PROMOTION_RECOVERY_MARKER).exists():
            errors.append("astra-R5-P1-2 (13b): unexpectedly wrote recovery marker after successful repair")

        # 13c: Repair fails and re-read still mismatched -> raises PromotionRecoveryError, warns, writes marker
        rm.atomic_symlink(f"releases/{r1.name}", stg / "previous")
        warn_13c = io.StringIO()
        try:
            with contextlib.redirect_stderr(warn_13c):
                rm.reconcile_promotion(stg, r2, r1, f"releases/{r0.name}", symlink_fn=boom_symlink)
            errors.append("astra-R5-P1-2 (13c): unexpectedly succeeded when repair failed and link stayed mismatched")
        except rm.PromotionRecoveryError:
            pass
        if "WARNING:" not in warn_13c.getvalue():
            errors.append(f"astra-R5-P1-2 (13c): expected WARNING on write failure, got {warn_13c.getvalue()!r}")
        if not (stg / rm.PROMOTION_RECOVERY_MARKER).is_file():
            errors.append("astra-R5-P1-2 (13c): did not write .promotion-recovery-needed after persistent mismatch")

    # 14. astra-R5-P1-3: Two consecutive deploys (interrupted -> next preflight -> fails pre-rollout -> third deploy clears guard)
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        r3 = _make_valid_release(rel_root, "rel-20261225T000003Z.333")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "current")
        rm.mark_deploy_in_progress(stg, r1, r0)

        # Step 1: Next deploy preflight marks r1 in place, writes .last-unrecovered-failed, warns without false guarantee
        warn_14 = io.StringIO()
        with contextlib.redirect_stderr(warn_14):
            cur_14 = rm.preflight_check_links(stg)
        warn_txt = warn_14.getvalue()
        if cur_14 is None or cur_14.resolve() != r0.resolve():
            errors.append(f"astra-R5-P1-3: preflight returned wrong current {cur_14}")
        if not (r1 / rm.FAILED_MARKER).is_file():
            errors.append("astra-R5-P1-3: preflight did not mark interrupted candidate r1 with .failed-release")
        unrec_file = stg / rm.UNRECOVERED_POINTER
        if not unrec_file.is_file() or unrec_file.read_text(encoding="utf-8").strip() != r1.name:
            errors.append("astra-R5-P1-3: .last-unrecovered-failed does not point to r1 after preflight")
        if "will replace all services" in warn_txt.lower() or rm.UNRECOVERED_POINTER not in warn_txt:
            errors.append(f"astra-R5-P1-3: unexpected preflight WARNING wording: {warn_txt!r}")

        # Step 2: Second deploy fails BEFORE rollout -> r2 removed, .last-unrecovered-failed STILL points to r1
        res_14 = rm.handle_failed_candidate(stg, r2, rollout_started=False, rollback_succeeded=False)
        if res_14["action"] != "removed" or r2.exists():
            errors.append(f"astra-R5-P1-3: pre-rollout failed candidate r2 was not removed: {res_14}")
        if not unrec_file.is_file() or unrec_file.read_text(encoding="utf-8").strip() != r1.name:
            errors.append("astra-R5-P1-3: .last-unrecovered-failed lost after second deploy failed pre-rollout")

        # Step 3: Third deploy promotes r3 + prune --promoted-release -> ONLY NOW is .last-unrecovered-failed cleared
        rm.promote_release(stg, r3, r0)
        rm.prune_releases(stg, promoted_release=r3)
        if unrec_file.exists():
            errors.append("astra-R5-P1-3: .last-unrecovered-failed was not cleared after r3 promotion + prune")

    # 15. astra-R5-P2-1: post-commit exception in promote_release does not revert previous; reconcile_promotion verifies previous + no recovery marker
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")

        def raise_after_current_commit(target: str, link_path: Path):
            rm.atomic_symlink(target, link_path)
            if link_path.name == "current":
                raise OSError("post-commit error after os.replace")

        try:
            rm.promote_release(stg, r2, r1, symlink_fn=raise_after_current_commit)
            errors.append("astra-R5-P2-1: promote_release unexpectedly swallowed post-commit exception")
        except rm.PromotionRecoveryError as exc:
            errors.append(f"astra-R5-P2-1: promote_release raised PromotionRecoveryError instead of original exception: {exc}")
        except OSError:
            pass
        if (stg / "current").resolve() != r2.resolve() or (stg / "previous").resolve() != r1.resolve():
            errors.append("astra-R5-P2-1: promote_release reverted previous after current already passed commit point")
        if (stg / rm.PROMOTION_RECOVERY_MARKER).exists():
            errors.append("astra-R5-P2-1: promote_release wrongly wrote recovery marker after clean commit")

        # reconcile_promotion accepts promoted when previous==r1 and no recovery marker
        if rm.reconcile_promotion(stg, r2, r1, f"releases/{r0.name}") != "promoted":
            errors.append("astra-R5-P2-1: reconcile_promotion did not return promoted when post-commit links matched")

        # Post-commit with mismatched previous (still r0) -> refuses and writes recovery marker
        rm.atomic_symlink(f"releases/{r0.name}", stg / "previous")
        try:
            rm.reconcile_promotion(stg, r2, r1, f"releases/{r0.name}")
            errors.append("astra-R5-P2-1: reconcile_promotion returned promoted despite wrong previous link")
        except rm.PromotionRecoveryError:
            pass
        if not (stg / rm.PROMOTION_RECOVERY_MARKER).is_file():
            errors.append("astra-R5-P2-1: reconcile_promotion did not write recovery marker on post-commit previous mismatch")

        # Post-commit with valid previous==r1 but existing .promotion-recovery-needed -> refuses and keeps marker
        rm.atomic_symlink(f"releases/{r1.name}", stg / "previous")
        try:
            rm.reconcile_promotion(stg, r2, r1, f"releases/{r0.name}")
            errors.append("astra-R5-P2-1: reconcile_promotion returned promoted while .promotion-recovery-needed existed")
        except rm.PromotionRecoveryError:
            pass
        if not (stg / rm.PROMOTION_RECOVERY_MARKER).is_file():
            errors.append("astra-R5-P2-1: reconcile_promotion unexpectedly removed existing .promotion-recovery-needed")

    # 16. astra-R5-P2-2: mark-in-progress persists prior_current & prior_previous; preflight repairs SIGKILL after updating previous only
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")

        marker = rm.mark_deploy_in_progress(stg, r2, r1)
        doc = json.loads(marker.read_text(encoding="utf-8"))
        if doc.get("prior_current") != f"releases/{r1.name}" or doc.get("prior_previous") != f"releases/{r0.name}" or doc.get("previous") != r1.name:
            errors.append(f"astra-R5-P2-2: unexpected .deploy-in-progress fields: {doc}")

        # Simulate SIGKILL right after promote updated previous->r1 (before switching current->r2)
        rm.atomic_symlink(f"releases/{r1.name}", stg / "previous")
        with contextlib.redirect_stderr(io.StringIO()):
            cur_16 = rm.preflight_check_links(stg)
        if cur_16 is None or cur_16.resolve() != r1.resolve():
            errors.append(f"astra-R5-P2-2: preflight returned wrong current after SIGKILL repair: {cur_16}")
        if (stg / "previous").resolve() != r0.resolve() or (stg / "current").resolve() != r1.resolve():
            errors.append("astra-R5-P2-2: preflight did not restore previous back to r0 after SIGKILL mid-promotion")
        if not (r2 / rm.FAILED_MARKER).is_file() or (stg / rm.IN_PROGRESS_MARKER).exists():
            errors.append("astra-R5-P2-2: preflight did not mark r2 failed or clear stale marker after repair")

        # Same SIGKILL state but repair fails -> writes .promotion-recovery-needed and refuses deploy
        r3 = _make_valid_release(rel_root, "rel-20261225T000003Z.333")
        rm.mark_deploy_in_progress(stg, r3, r1)
        rm.atomic_symlink(f"releases/{r1.name}", stg / "previous")
        def fail_repair(_t: str, _p: Path):
            raise OSError("cannot repair link")
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                rm.preflight_check_links(stg, symlink_fn=fail_repair)
            errors.append("astra-R5-P2-2: preflight unexpectedly succeeded when link repair failed")
        except rm.PromotionRecoveryError:
            pass
        if not (stg / rm.PROMOTION_RECOVERY_MARKER).is_file():
            errors.append("astra-R5-P2-2: preflight did not write .promotion-recovery-needed on failed link repair")

    # 17. astra-R5-P2-3: absolute symlink target + double failure -> protected_dirs resolved & prune refused
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(str(r0.resolve()), stg / "previous")
        rm.atomic_symlink(str(r1.resolve()), stg / "current")

        def fail_cur(target: str, link_path: Path):
            if link_path.name == "current":
                raise OSError("current switch failed")
            rm.atomic_symlink(target, link_path)

        def fail_rest(_t: str, _p: Path):
            raise OSError("previous restore failed")

        try:
            rm.promote_release(stg, r2, r1, symlink_fn=fail_cur, restore_symlink_fn=fail_rest)
            errors.append("astra-R5-P2-3: promote_release unexpectedly succeeded on double failure with absolute links")
        except rm.PromotionRecoveryError:
            pass

        rec_doc = json.loads((stg / rm.PROMOTION_RECOVERY_MARKER).read_text(encoding="utf-8"))
        prot_names = set(rec_doc.get("protected_dirs") or [])
        if not {r0.name, r1.name, r2.name}.issubset(prot_names):
            errors.append(f"astra-R5-P2-3: absolute symlink target missing from recovery marker protected_dirs: {prot_names}")
        prot_paths = rm._protected_paths(stg)
        if r0.resolve() not in prot_paths:
            errors.append("astra-R5-P2-3: absolute symlink target r0 missing from _protected_paths")

        err_17 = io.StringIO()
        with contextlib.redirect_stderr(err_17):
            rc_prune = rm.main(["prune", "--staging-dir", str(stg)])
        if rc_prune != 6:
            errors.append(f"astra-R5-P2-3: CLI prune expected exit 6 while .promotion-recovery-needed exists, got {rc_prune}")
        for d in (r0, r1, r2):
            if not d.is_dir():
                errors.append(f"astra-R5-P2-3: directory {d.name} was deleted during refused prune")

    # 18. astra-R5-P2-5 & P2-6: .deploy-in-progress protected in prune, handled normally by handle_failed_candidate, candidate-scoped clear
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        r3 = _make_valid_release(rel_root, "rel-20261225T000003Z.333")
        r4 = _make_valid_release(rel_root, "rel-20261225T000004Z.444")
        rm.atomic_symlink(f"releases/{r4.name}", stg / "current")
        # Mark r1 (older than keep_healthy=2 window r4/r3) as in-progress
        rm.mark_deploy_in_progress(stg, r1, r4)
        res_p = rm.prune_releases(stg, keep_healthy=2, keep_failed=0)
        if not r1.is_dir() or r1.name in res_p["removed_healthy"]:
            errors.append(f"astra-R5-P2-5: standalone prune deleted in-progress candidate r1: {res_p}")
        if r0.is_dir() or r2.is_dir():
            errors.append(f"astra-R5-P2-5: standalone prune did not remove unprotected old releases r0/r2: {res_p}")

        # Corrupt .deploy-in-progress -> prune refuses any deletion
        r_old = _make_valid_release(rel_root, "rel-20261224T000000Z.old")
        (stg / rm.IN_PROGRESS_MARKER).write_text("{corrupt-json", encoding="utf-8")
        try:
            rm.prune_releases(stg, keep_healthy=1, keep_failed=0)
            errors.append("astra-R5-P2-5: prune succeeded despite unreadable .deploy-in-progress")
        except rm.ReleaseError:
            pass
        if not r_old.is_dir():
            errors.append("astra-R5-P2-5: prune deleted r_old even though .deploy-in-progress was unreadable")

        # handle_failed_candidate MUST still process the in-progress candidate while marker exists
        rm.mark_deploy_in_progress(stg, r1, r4)
        res_hf = rm.handle_failed_candidate(stg, r1, rollout_started=True, rollback_succeeded=True)
        if res_hf["action"] != "renamed" or r1.exists() or not (rel_root / f"failed-{r1.name}").is_dir():
            errors.append(f"astra-R5-P2-5: handle_failed_candidate skipped in-progress candidate r1: {res_hf}")

        # astra-R5-P2-6 & astra-R6-P3-3: candidate-scoped clear_deploy_in_progress validates staging releases/ ownership,
        # supports rel-* and renamed failed-rel-*, rejects foreign paths with same basename, and is idempotent
        rm.mark_deploy_in_progress(stg, r3, r4)
        with contextlib.redirect_stderr(io.StringIO()):
            rm.clear_deploy_in_progress(stg, r_old)
        if not (stg / rm.IN_PROGRESS_MARKER).is_file():
            errors.append("astra-R5-P2-6: clear_deploy_in_progress removed another candidate's marker")
        foreign_cand = Path(td) / "other-staging" / "releases" / r3.name
        try:
            rm.clear_deploy_in_progress(stg, foreign_cand)
            errors.append("astra-R6-P3-3: clear_deploy_in_progress accepted foreign candidate path with matching basename")
        except rm.ReleaseError:
            pass
        if not (stg / rm.IN_PROGRESS_MARKER).is_file():
            errors.append("astra-R6-P3-3: clear_deploy_in_progress deleted marker when given foreign candidate path")
        # Renamed failed-rel-* child of THIS releases/ clears matching rel-* marker idempotently
        rm.clear_deploy_in_progress(stg, rel_root / f"failed-{r3.name}")
        if (stg / rm.IN_PROGRESS_MARKER).exists():
            errors.append("astra-R6-P3-3: clear_deploy_in_progress did not clear marker via renamed failed-rel-* path")
        rm.clear_deploy_in_progress(stg, r3)  # idempotent second call after removal

    # 19. astra-R6-P1-1: preflight repairs missing/stale .last-unrecovered-failed when .failed-release already exists,
    #     preserves .deploy-in-progress if pointer write/verify fails, and refuses corrupt/unreadable marker without deleting it
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "current")
        rm.mark_deploy_in_progress(stg, r1, r0)

        # 19a: Inject failure between .failed-release and .last-unrecovered-failed replace
        def fail_replace(_src: Path, _dst: Path):
            raise OSError("simulated disk full on pointer replace")

        try:
            rm.handle_failed_candidate(stg, r1, rollout_started=True, rollback_succeeded=False, replace_fn=fail_replace)
            errors.append("astra-R6-P1-1 (19a): handle_failed_candidate swallowed pointer replace failure")
        except rm.ReleaseError:
            pass
        if not (r1 / rm.FAILED_MARKER).is_file() or (stg / rm.UNRECOVERED_POINTER).exists():
            errors.append("astra-R6-P1-1 (19a): setup did not leave .failed-release without .last-unrecovered-failed")

        # If pointer write ALSO fails during preflight, preflight must fail AND keep .deploy-in-progress intact
        try:
            rm.preflight_check_links(stg, replace_fn=fail_replace)
            errors.append("astra-R6-P1-1 (19a): preflight succeeded despite pointer write failure")
        except rm.ReleaseError:
            pass
        if not (stg / rm.IN_PROGRESS_MARKER).is_file():
            errors.append("astra-R6-P1-1 (19a): preflight deleted .deploy-in-progress even though pointer write failed")

        # When pointer write succeeds on next preflight, it MUST backfill & verify .last-unrecovered-failed before deleting marker
        warn_19a = io.StringIO()
        with contextlib.redirect_stderr(warn_19a):
            rm.preflight_check_links(stg)
        unrec_p = stg / rm.UNRECOVERED_POINTER
        if not unrec_p.is_file() or unrec_p.read_text(encoding="utf-8").strip() != r1.name:
            errors.append("astra-R6-P1-1 (19a): preflight did not backfill .last-unrecovered-failed when .failed-release already existed")
        if (stg / rm.IN_PROGRESS_MARKER).exists():
            errors.append("astra-R6-P1-1 (19a): preflight did not remove .deploy-in-progress after verifying pointer")

        # 19b: When pointer currently points to older r1 and newer r2 already has .failed-release, preflight updates pointer to r2
        rm.mark_deploy_in_progress(stg, r2, r0)
        rm._write_failed_marker(r2, "unrecovered_failure")
        with contextlib.redirect_stderr(io.StringIO()):
            rm.preflight_check_links(stg)
        if not unrec_p.is_file() or unrec_p.read_text(encoding="utf-8").strip() != r2.name:
            errors.append("astra-R6-P1-1 (19b): preflight did not update stale .last-unrecovered-failed pointer from r1 to r2")

        # 19c: Corrupt JSON .deploy-in-progress -> preflight refuses, keeps marker, leaves links untouched, writes recovery marker
        (stg / rm.IN_PROGRESS_MARKER).write_text("{corrupt-json", encoding="utf-8")
        try:
            rm.preflight_check_links(stg)
            errors.append("astra-R6-P1-1 (19c): preflight accepted corrupt .deploy-in-progress")
        except rm.PromotionRecoveryError:
            pass
        if not (stg / rm.IN_PROGRESS_MARKER).is_file():
            errors.append("astra-R6-P1-1 (19c): preflight deleted corrupt .deploy-in-progress instead of preserving it")
        if (stg / "current").resolve() != r0.resolve():
            errors.append("astra-R6-P1-1 (19c): preflight altered current link on corrupt marker")
        if not (stg / rm.PROMOTION_RECOVERY_MARKER).is_file():
            errors.append("astra-R6-P1-1 (19c): preflight did not write .promotion-recovery-needed on corrupt marker")

        # 19d: Unreadable (chmod 000) .deploy-in-progress -> preflight refuses & preserves marker
        (stg / rm.PROMOTION_RECOVERY_MARKER).unlink()
        (stg / rm.IN_PROGRESS_MARKER).write_text('{"candidate":"rel-x"}\n', encoding="utf-8")
        os.chmod(stg / rm.IN_PROGRESS_MARKER, 0o000)
        try:
            try:
                rm.preflight_check_links(stg)
                errors.append("astra-R6-P1-1 (19d): preflight accepted unreadable (000) .deploy-in-progress")
            except rm.PromotionRecoveryError:
                pass
            if not os.path.lexists(stg / rm.IN_PROGRESS_MARKER):
                errors.append("astra-R6-P1-1 (19d): preflight deleted unreadable .deploy-in-progress")
        finally:
            os.chmod(stg / rm.IN_PROGRESS_MARKER, 0o600)

    # 20. astra-R6-P2-1: preflight refuses invalid/partial .deploy-in-progress without mutating valid current/previous links
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")

        # 20a: prior_current=null & prior_previous=null with missing candidate MUST NOT delete valid links!
        (stg / rm.IN_PROGRESS_MARKER).write_text(
            json.dumps({"prior_current": None, "prior_previous": None}) + "\n",
            encoding="utf-8",
        )
        try:
            rm.preflight_check_links(stg)
            errors.append("astra-R6-P2-1 (20a): preflight accepted marker missing candidate")
        except rm.PromotionRecoveryError:
            pass
        if (stg / "current").resolve() != r1.resolve() or (stg / "previous").resolve() != r0.resolve():
            errors.append("astra-R6-P2-1 (20a): preflight mutated or deleted valid current/previous links on missing-candidate marker")
        if not (stg / rm.IN_PROGRESS_MARKER).is_file() or not (stg / rm.PROMOTION_RECOVERY_MARKER).is_file():
            errors.append("astra-R6-P2-1 (20a): preflight failed to preserve marker or write .promotion-recovery-needed")

        # 20b: Only one prior_* field present -> rejected, links untouched
        (stg / rm.PROMOTION_RECOVERY_MARKER).unlink()
        (stg / rm.IN_PROGRESS_MARKER).write_text(
            json.dumps({"candidate": r2.name, "prior_current": f"releases/{r1.name}"}) + "\n",
            encoding="utf-8",
        )
        try:
            rm.preflight_check_links(stg)
            errors.append("astra-R6-P2-1 (20b): preflight accepted marker with only one prior_* field")
        except rm.PromotionRecoveryError:
            pass
        if (stg / "current").resolve() != r1.resolve() or (stg / "previous").resolve() != r0.resolve():
            errors.append("astra-R6-P2-1 (20b): preflight altered links on partial prior_* marker")
        if not (stg / rm.IN_PROGRESS_MARKER).is_file():
            errors.append("astra-R6-P2-1 (20b): preflight deleted partial prior_* marker")

        # 20c: Legacy marker (valid candidate, neither prior_* field) still works without altering links
        (stg / rm.PROMOTION_RECOVERY_MARKER).unlink()
        (stg / rm.IN_PROGRESS_MARKER).write_text(
            json.dumps({"candidate": r2.name, "previous": r1.name, "started_at": "2026-12-25T00:00:00Z"}) + "\n",
            encoding="utf-8",
        )
        with contextlib.redirect_stderr(io.StringIO()):
            cur_20c = rm.preflight_check_links(stg)
        if cur_20c is None or cur_20c.resolve() != r1.resolve() or (stg / "previous").resolve() != r0.resolve():
            errors.append("astra-R6-P2-1 (20c): legacy marker handling broke valid links")
        if not (r2 / rm.FAILED_MARKER).is_file() or (stg / rm.UNRECOVERED_POINTER).read_text(encoding="utf-8").strip() != r2.name:
            errors.append("astra-R6-P2-1 (20c): legacy marker did not mark r2 failed + verify pointer")
        if (stg / rm.IN_PROGRESS_MARKER).exists():
            errors.append("astra-R6-P2-1 (20c): legacy marker was not cleared after verified persistence")

    # 21. astra-R6-P2-2: standalone prune protects prior_current and prior_previous recorded in .deploy-in-progress
    with tempfile.TemporaryDirectory() as td:
        stg = Path(td)
        rel_root = stg / "releases"
        rel_root.mkdir()
        r0 = _make_valid_release(rel_root, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel_root, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel_root, "rel-20261225T000002Z.222")
        r3 = _make_valid_release(rel_root, "rel-20261225T000003Z.333")
        rm.atomic_symlink(f"releases/{r0.name}", stg / "previous")
        rm.atomic_symlink(f"releases/{r1.name}", stg / "current")
        rm.mark_deploy_in_progress(stg, r2, r1)
        # Simulate SIGKILL right after promote switched previous->r1 (so r0 is no longer linked by previous!)
        rm.atomic_symlink(f"releases/{r1.name}", stg / "previous")
        # r0 falls outside keep_healthy=2 window (r3, r2), yet MUST be protected via prior_previous!
        res_21 = rm.prune_releases(stg, keep_healthy=2, keep_failed=0)
        if not r0.is_dir() or r0.name in res_21["removed_healthy"]:
            errors.append(f"astra-R6-P2-2: prune_releases deleted prior_previous {r0.name} needed for preflight recovery: {res_21}")
        # Subsequent preflight MUST cleanly restore previous->r0 without PromotionRecoveryError
        with contextlib.redirect_stderr(io.StringIO()):
            cur_21 = rm.preflight_check_links(stg)
        if cur_21 is None or cur_21.resolve() != r1.resolve() or (stg / "previous").resolve() != r0.resolve():
            errors.append("astra-R6-P2-2: preflight could not restore previous->r0 after standalone prune")

    return errors


def check_backup_config_precedence_tests() -> list[str]:
    """Regression tests for backup-mysql.sh test-mode gating, backup.env precedence, relative path rejection,
    and health-monitor.sh shared BACKUP_DIR linkage (astra-R3-P1-2, astra-R4-P1-3, P2-7, P2-8)."""
    errors: list[str] = []
    script = ROOT / "scripts/backup/backup-mysql.sh"
    backup_cfg_sh = ROOT / "scripts/ops/backup_config.sh"
    env_file_py = ROOT / "scripts/ops/env_file.py"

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
        proc = subprocess.run(["bash", str(script), "--ci-test-mode"], cwd=ROOT, env=env, capture_output=True, text=True)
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

        # Case 5 (astra-R4-P1-3): BACKUP_TEST_PRINT_EFFECTIVE_CONFIG=true WITHOUT --ci-test-mode MUST exit 2
        gate_proc = subprocess.run(
            ["bash", str(script)],
            cwd=ROOT,
            env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "LUNCH_ROOT": str(root_dir),
                "LUNCH_ENV_DIR": str(env_dir),
                "BACKUP_TEST_PRINT_EFFECTIVE_CONFIG": "true",
            },
            capture_output=True,
            text=True,
        )
        if gate_proc.returncode != 2 or "--ci-test-mode" not in gate_proc.stderr:
            errors.append(
                f"backup-mysql.sh without --ci-test-mode did not exit 2 on BACKUP_TEST_PRINT_EFFECTIVE_CONFIG "
                f"(rc={gate_proc.returncode}, stderr={gate_proc.stderr.strip()!r})"
            )

        # Case 6 (astra-R4-P2-8): Relative BACKUP_DIR in backup.env or process env MUST exit 2
        benv.write_text("BACKUP_DIR=relative/backups\n", encoding="utf-8")
        os.chmod(benv, 0o600)
        rel_proc = subprocess.run(
            ["bash", str(script), "--ci-test-mode"],
            cwd=ROOT,
            env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "LUNCH_ROOT": str(root_dir),
                "LUNCH_ENV_DIR": str(env_dir),
                "BACKUP_TEST_PRINT_EFFECTIVE_CONFIG": "true",
            },
            capture_output=True,
            text=True,
        )
        if rel_proc.returncode != 2 or "absolute path" not in rel_proc.stderr:
            errors.append(f"backup-mysql.sh did not reject relative BACKUP_DIR (rc={rel_proc.returncode}, stderr={rel_proc.stderr.strip()!r})")

        # Case 7 (astra-R4-P2-7): Linkage test — BACKUP_DIR set ONLY in backup.env resolves identically
        # in backup-mysql.sh AND in shared scripts/ops/backup_config.sh (used by health-monitor.sh)
        custom_dir = f"{root_dir}/only-in-backup-env"
        benv.write_text(f"BACKUP_DIR={custom_dir}\nR2_REMOTE=r2:bucket/staging\n", encoding="utf-8")
        os.chmod(benv, 0o600)
        cfg_bak = run_cfg(env_dir, root_dir)
        mon_proc = subprocess.run(
            [
                "bash",
                "-c",
                f'set -euo pipefail; source "{backup_cfg_sh}"; resolve_backup_config "{env_file_py}" "{root_dir}" "{env_dir}"; printf "%s\t%s\n" "$BACKUP_DIR" "$R2_REMOTE"',
            ],
            cwd=ROOT,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},
            capture_output=True,
            text=True,
        )
        if mon_proc.returncode != 0:
            errors.append(f"shared backup_config.sh failed in health-monitor linkage test: {mon_proc.stderr.strip()}")
        else:
            mon_dir, mon_r2 = (mon_proc.stdout.strip().split("\t") + [""])[:2]
            if cfg_bak.get("BACKUP_DIR") != custom_dir or mon_dir != custom_dir or mon_r2 != "r2:bucket/staging":
                errors.append(
                    f"backup.env BACKUP_DIR linkage mismatch: backup={cfg_bak.get('BACKUP_DIR')!r}, monitor={mon_dir!r}, r2={mon_r2!r}"
                )

        # Case 8 (astra-R5-P2-9): BACKUP_DIR containing '..' MUST exit 2 and write NOTHING to either
        # the traversal target or default $LUNCH_ROOT/backups in the EXIT cleanup trap.
        benv.unlink()
        root_dotdot = Path(td) / "root_dotdot"
        env_dotdot = Path(td) / "env_dotdot"
        root_dotdot.mkdir(mode=0o700)
        env_dotdot.mkdir(mode=0o700)
        traversal_dir = f"{root_dotdot}/sub/../escaped-backups"
        escaped_resolved = root_dotdot / "escaped-backups"
        default_dir = root_dotdot / "backups"
        dotdot_proc = subprocess.run(
            ["bash", str(script), "--ci-test-mode"],
            cwd=ROOT,
            env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "LUNCH_ROOT": str(root_dotdot),
                "LUNCH_ENV_DIR": str(env_dotdot),
                "BACKUP_DIR": traversal_dir,
                "BACKUP_TEST_PRINT_EFFECTIVE_CONFIG": "true",
            },
            capture_output=True,
            text=True,
        )
        if dotdot_proc.returncode != 2 or ".." not in dotdot_proc.stderr:
            errors.append(
                f"astra-R5-P2-9: backup-mysql.sh did not reject '..' BACKUP_DIR with rc=2 "
                f"(rc={dotdot_proc.returncode}, stderr={dotdot_proc.stderr.strip()!r})"
            )
        if escaped_resolved.exists() or (root_dotdot / "sub").exists() or default_dir.exists():
            errors.append(
                "astra-R5-P2-9: backup-mysql.sh EXIT trap created directory/status file after BACKUP_DIR validation failed"
            )

        # Case 9 (astra-R5-P2-7): backup-mysql.sh direct CI_TEST_MODE guard rejects even when compgen fails
        compgen_fail_proc = subprocess.run(
            [
                "bash",
                "-c",
                f'compgen() {{ return 1; }}; export -f compgen 2>/dev/null || true; '
                f'LUNCH_ROOT="{root_dotdot}" LUNCH_ENV_DIR="{env_dotdot}" '
                f'BACKUP_TEST_PRINT_EFFECTIVE_CONFIG=true bash "{script}"',
            ],
            cwd=ROOT,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},
            capture_output=True,
            text=True,
        )
        if compgen_fail_proc.returncode != 2:
            errors.append(f"astra-R5-P2-7: backup-mysql.sh did not exit 2 without --ci-test-mode (rc={compgen_fail_proc.returncode})")

        # Case 10 (astra-R6-P2-3): Minimal temp repo tree missing deploy/sql/flyway-latest-version.sql:
        #   - Valid BACKUP_DIR -> exits 2 AND writes failed status file via EXIT trap (so health-monitor sees failure)
        #   - Invalid '..' BACKUP_DIR -> still exits 2 with ZERO directory/file writes
        mini_repo = Path(td) / "mini-repo"
        (mini_repo / "scripts/backup").mkdir(parents=True)
        (mini_repo / "scripts/ops").mkdir(parents=True)
        (mini_repo / "deploy").mkdir(parents=True)
        import shutil
        shutil.copy2(script, mini_repo / "scripts/backup/backup-mysql.sh")
        shutil.copy2(backup_cfg_sh, mini_repo / "scripts/ops/backup_config.sh")
        shutil.copy2(env_file_py, mini_repo / "scripts/ops/env_file.py")
        shutil.copy2(ROOT / "deploy/release_manager.py", mini_repo / "deploy/release_manager.py")
        # Intentionally omit deploy/sql/flyway-latest-version.sql!

        mini_root = Path(td) / "mini-root"
        mini_env = Path(td) / "mini-env"
        mini_bdir = mini_root / "backups"
        mini_root.mkdir(mode=0o700)
        mini_env.mkdir(mode=0o700)

        p_miss = subprocess.run(
            ["bash", str(mini_repo / "scripts/backup/backup-mysql.sh")],
            cwd=mini_repo,
            env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "LUNCH_ROOT": str(mini_root),
                "LUNCH_ENV_DIR": str(mini_env),
                "BACKUP_DIR": str(mini_bdir),
            },
            capture_output=True,
            text=True,
        )
        st_sched = mini_bdir / "latest-scheduled-status.json"
        if p_miss.returncode != 2 or "Flyway SQL" not in p_miss.stderr:
            errors.append(f"astra-R6-P2-3: missing Flyway SQL expected rc=2, got rc={p_miss.returncode}, stderr={p_miss.stderr!r}")
        if not st_sched.is_file():
            errors.append("astra-R6-P2-3: missing Flyway SQL failed to record latest-scheduled-status.json after valid BACKUP_DIR")
        else:
            st_doc = json.loads(st_sched.read_text(encoding="utf-8"))
            if st_doc.get("status") != "failed":
                errors.append(f"astra-R6-P2-3: expected status='failed' in latest-scheduled-status.json, got {st_doc}")

        # Same minimal tree with invalid '..' BACKUP_DIR -> ZERO writes anywhere
        mini_bad_root = Path(td) / "mini-bad-root"
        mini_bad_root.mkdir(mode=0o700)
        p_miss_bad = subprocess.run(
            ["bash", str(mini_repo / "scripts/backup/backup-mysql.sh")],
            cwd=mini_repo,
            env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "LUNCH_ROOT": str(mini_bad_root),
                "LUNCH_ENV_DIR": str(mini_env),
                "BACKUP_DIR": f"{mini_bad_root}/sub/../escaped",
            },
            capture_output=True,
            text=True,
        )
        if p_miss_bad.returncode != 2 or list(mini_bad_root.iterdir()):
            errors.append(
                f"astra-R6-P2-3: invalid BACKUP_DIR in minimal tree wrote files or wrong rc "
                f"(rc={p_miss_bad.returncode}, entries={list(mini_bad_root.iterdir())})"
            )

    return errors


def check_staging_runtime_tests() -> list[str]:
    """Regression tests for deploy/staging_runtime.sh (astra-R4-P1-2 traps/signals & astra-R4-P1-3 test var rejection)."""
    errors: list[str] = []
    runtime_sh = ROOT / "deploy/staging_runtime.sh"
    base_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}

    # 1. astra-R4-P1-3: every forbidden test-only env var must be rejected with rc=2
    forbidden_vars = [
        ("BACKUP_TEST_PRINT_EFFECTIVE_CONFIG", "true"),
        ("BACKUP_TEST_EMIT_SNAPSHOT_ONLY", "true"),
        ("BACKUP_DIRECT_MYSQL_HOST", "127.0.0.1"),
        ("BACKUP_DIRECT_MYSQL_PORT", "3306"),
        ("RESTORE_DRILL_DIRECT_MYSQL_HOST", "127.0.0.1"),
        ("INIT_DB_DIRECT_MYSQL_HOST", "127.0.0.1"),
        ("INIT_DB_TEST_FAIL_PROBE_CLEANUP", "true"),
    ]
    for k, v in forbidden_vars:
        proc = subprocess.run(
            ["bash", "-c", f'set -euo pipefail; source "{runtime_sh}"; reject_staging_test_env_vars'],
            cwd=ROOT,
            env={**base_env, k: v},
            capture_output=True,
            text=True,
        )
        if proc.returncode != 2 or k not in proc.stderr:
            errors.append(f"reject_staging_test_env_vars did not reject {k} with rc=2 (got rc={proc.returncode})")

    clean_proc = subprocess.run(
        ["bash", "-c", f'set -euo pipefail; source "{runtime_sh}"; reject_staging_test_env_vars'],
        cwd=ROOT,
        env=base_env,
        capture_output=True,
        text=True,
    )
    if clean_proc.returncode != 0:
        errors.append(f"reject_staging_test_env_vars rejected clean env: {clean_proc.stderr.strip()}")

    # 1b. astra-R5-P2-7: non-exported shell variable & failing compgen -e must BOTH exit 2
    nonexp_proc = subprocess.run(
        [
            "bash",
            "-c",
            f'set -euo pipefail; source "{runtime_sh}"; BACKUP_TEST_PRINT_EFFECTIVE_CONFIG=true; reject_staging_test_env_vars',
        ],
        cwd=ROOT,
        env=base_env,
        capture_output=True,
        text=True,
    )
    if nonexp_proc.returncode != 2:
        errors.append(f"astra-R5-P2-7: reject_staging_test_env_vars allowed non-exported test var (rc={nonexp_proc.returncode})")

    compfail_proc = subprocess.run(
        [
            "bash",
            "-c",
            f'set -euo pipefail; source "{runtime_sh}"; compgen() {{ return 1; }}; reject_staging_test_env_vars',
        ],
        cwd=ROOT,
        env=base_env,
        capture_output=True,
        text=True,
    )
    if compfail_proc.returncode != 2:
        errors.append(f"astra-R5-P2-7: reject_staging_test_env_vars did not return 2 when compgen -e failed (rc={compfail_proc.returncode})")

    # 2. astra-R4-P1-2: TERM mid-rollout triggers rollback ONCE, redirects output to deploy log before any output,
    # passes rollback result to handle-failure, and exits 143.
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        cand1 = td_path / "rel-cand1"
        cand1.mkdir()
        trace1 = td_path / "trace1.txt"
        log1 = td_path / "deploy1.log"
        s1 = td_path / "mid_term_ok.sh"
        s1.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand1}"
DEPLOY_LOG_FILE="{log1}"
PROMOTED=false
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
do_rollback() {{
  echo "ROLLBACK" >> "{trace1}"
  echo "rollback-log-line"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace1}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace1}"
}}
init_deploy_traps
kill -TERM $$
""",
            encoding="utf-8",
        )
        p1 = subprocess.run(["bash", str(s1)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr1 = trace1.read_text(encoding="utf-8").splitlines() if trace1.is_file() else []
        if p1.returncode != 143:
            errors.append(f"TERM mid-rollout expected exit 143, got {p1.returncode}")
        if tr1 != ["ROLLBACK", "HANDLE:true:true", "CLEAR"]:
            errors.append(f"TERM mid-rollout unexpected trace: {tr1}")
        if p1.stdout != "" or p1.stderr != "":
            errors.append(f"TERM mid-rollout wrote output before redirecting to deploy log: stdout={p1.stdout!r} stderr={p1.stderr!r}")
        if not log1.is_file() or "rollback-log-line" not in log1.read_text(encoding="utf-8"):
            errors.append("TERM mid-rollout did not redirect rollback output into DEPLOY_LOG_FILE")

        # 2b: TERM mid-rollout with failing rollback + duplicate TERM during rollback -> rollback STILL runs once, HANDLE gets false, exit 143
        cand2 = td_path / "rel-cand2"
        cand2.mkdir()
        trace2 = td_path / "trace2.txt"
        log2 = td_path / "deploy2.log"
        s2 = td_path / "mid_term_fail_dup.sh"
        s2.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand2}"
DEPLOY_LOG_FILE="{log2}"
PROMOTED=false
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
do_rollback() {{
  echo "ROLLBACK" >> "{trace2}"
  kill -TERM $$ || true
  return 1
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace2}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace2}"
}}
init_deploy_traps
kill -TERM $$
""",
            encoding="utf-8",
        )
        p2 = subprocess.run(["bash", str(s2)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr2 = trace2.read_text(encoding="utf-8").splitlines() if trace2.is_file() else []
        if p2.returncode != 143 or tr2 != ["ROLLBACK", "HANDLE:true:false"]:
            errors.append(f"TERM mid-rollout (fail+dup signal) unexpected result: rc={p2.returncode}, trace={tr2}")

        # 2c (astra-R5-P2-6): TERM AFTER PROMOTED=true (before first clear) -> NO rollback, NO handle-failure, CLEAR runs once, exit 143
        cand3 = td_path / "rel-cand3"
        cand3.mkdir()
        trace3 = td_path / "trace3.txt"
        s3 = td_path / "post_promote_term.sh"
        s3.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand3}"
DEPLOY_LOG_FILE="{td_path / 'deploy3.log'}"
PROMOTED=true
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
do_rollback() {{
  echo "ROLLBACK" >> "{trace3}"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace3}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace3}"
}}
init_deploy_traps
kill -TERM $$
""",
            encoding="utf-8",
        )
        p3 = subprocess.run(["bash", str(s3)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr3 = trace3.read_text(encoding="utf-8").splitlines() if trace3.is_file() else []
        if p3.returncode != 143 or tr3 != ["CLEAR"]:
            errors.append(f"TERM after PROMOTED=true expected rc=143 and trace=['CLEAR'], got rc={p3.returncode}, trace={tr3}")

        # 2c2 (astra-R5-P2-6): Clear failure after PROMOTED=true prints ERROR and exits non-zero without rolling back
        cand3b = td_path / "rel-cand3b"
        cand3b.mkdir()
        trace3b = td_path / "trace3b.txt"
        s3b = td_path / "post_promote_clear_fail.sh"
        s3b.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand3b}"
DEPLOY_LOG_FILE="{td_path / 'deploy3b.log'}"
PROMOTED=true
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
do_rollback() {{
  echo "ROLLBACK" >> "{trace3b}"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace3b}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR_FAIL" >> "{trace3b}"
  return 5
}}
init_deploy_traps
exit 0
""",
            encoding="utf-8",
        )
        p3b = subprocess.run(["bash", str(s3b)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr3b = trace3b.read_text(encoding="utf-8").splitlines() if trace3b.is_file() else []
        if p3b.returncode != 5 or tr3b != ["CLEAR_FAIL"] or "ERROR:" not in p3b.stderr:
            errors.append(
                f"astra-R5-P2-6: clear failure after PROMOTED=true expected rc=5, trace=['CLEAR_FAIL'], ERROR stderr; "
                f"got rc={p3b.returncode}, trace={tr3b}, stderr={p3b.stderr!r}"
            )

        # 2d (opus-R8-1): TERM during promotion when reconcile hook reports promoted -> NO rollback, NO handle-failure, CLEAR runs, exit 143
        cand4 = td_path / "rel-cand4"
        cand4.mkdir()
        trace4 = td_path / "trace4.txt"
        log4 = td_path / "deploy4.log"
        s4 = td_path / "promo_term_promoted.sh"
        s4.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand4}"
DEPLOY_LOG_FILE="{log4}"
PROMOTED=false
PROMOTION_STARTED=true
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
run_reconcile_promotion() {{
  echo "RECONCILE" >> "{trace4}"
  echo "promoted"
  return 0
}}
do_rollback() {{
  echo "ROLLBACK" >> "{trace4}"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace4}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace4}"
}}
init_deploy_traps
kill -TERM $$
""",
            encoding="utf-8",
        )
        p4 = subprocess.run(["bash", str(s4)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr4 = trace4.read_text(encoding="utf-8").splitlines() if trace4.is_file() else []
        if p4.returncode != 143 or tr4 != ["RECONCILE", "CLEAR"]:
            errors.append(f"TERM during promotion (reconcile=promoted) unexpected result: rc={p4.returncode}, trace={tr4}")
        if p4.stdout != "" or p4.stderr != "":
            errors.append(f"TERM during promotion (reconcile=promoted) leaked output before log redirect: stdout={p4.stdout!r} stderr={p4.stderr!r}")

        # 2e (opus-R8-1): TERM during promotion when reconcile hook reports not_promoted -> ROLLBACK runs ONCE, exit 143
        cand5 = td_path / "rel-cand5"
        cand5.mkdir()
        trace5 = td_path / "trace5.txt"
        log5 = td_path / "deploy5.log"
        s5 = td_path / "promo_term_not_promoted.sh"
        s5.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand5}"
DEPLOY_LOG_FILE="{log5}"
PROMOTED=false
PROMOTION_STARTED=true
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
run_reconcile_promotion() {{
  echo "RECONCILE" >> "{trace5}"
  echo "not_promoted"
  return 0
}}
do_rollback() {{
  echo "ROLLBACK" >> "{trace5}"
  echo "rollback-after-not-promoted"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace5}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace5}"
}}
init_deploy_traps
kill -TERM $$
""",
            encoding="utf-8",
        )
        p5 = subprocess.run(["bash", str(s5)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr5 = trace5.read_text(encoding="utf-8").splitlines() if trace5.is_file() else []
        if p5.returncode != 143 or tr5 != ["RECONCILE", "ROLLBACK", "HANDLE:true:true", "CLEAR"]:
            errors.append(f"TERM during promotion (reconcile=not_promoted) unexpected result: rc={p5.returncode}, trace={tr5}")
        if p5.stdout != "" or p5.stderr != "":
            errors.append(f"TERM during promotion (reconcile=not_promoted) leaked output: stdout={p5.stdout!r} stderr={p5.stderr!r}")
        if not log5.is_file() or "rollback-after-not-promoted" not in log5.read_text(encoding="utf-8"):
            errors.append("TERM during promotion (reconcile=not_promoted) did not write rollback output to DEPLOY_LOG_FILE")

        # 2f (opus-R8-1): TERM during promotion when reconcile hook fails -> NO ROLLBACK, NO CLEAR, exit 143
        cand6 = td_path / "rel-cand6"
        cand6.mkdir()
        trace6 = td_path / "trace6.txt"
        log6 = td_path / "deploy6.log"
        s6 = td_path / "promo_term_reconcile_fail.sh"
        s6.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand6}"
DEPLOY_LOG_FILE="{log6}"
PROMOTED=false
PROMOTION_STARTED=true
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
run_reconcile_promotion() {{
  echo "RECONCILE" >> "{trace6}"
  echo "reconcile-boom" >&2
  return 6
}}
do_rollback() {{
  echo "ROLLBACK" >> "{trace6}"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace6}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace6}"
}}
init_deploy_traps
kill -TERM $$
""",
            encoding="utf-8",
        )
        p6 = subprocess.run(["bash", str(s6)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr6 = trace6.read_text(encoding="utf-8").splitlines() if trace6.is_file() else []
        if p6.returncode != 143 or tr6 != ["RECONCILE", "HANDLE:true:false"]:
            errors.append(f"TERM during promotion (reconcile failed) unexpected result: rc={p6.returncode}, trace={tr6}")
        if p6.stdout != "" or p6.stderr != "":
            errors.append(f"TERM during promotion (reconcile failed) leaked output: stdout={p6.stdout!r} stderr={p6.stderr!r}")

        # 2g (opus-R8-1): TERM with PROMOTION_STARTED=false -> reconcile hook is NOT called, rolls back as before
        cand7 = td_path / "rel-cand7"
        cand7.mkdir()
        trace7 = td_path / "trace7.txt"
        log7 = td_path / "deploy7.log"
        s7 = td_path / "pre_promo_term_no_reconcile.sh"
        s7.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand7}"
DEPLOY_LOG_FILE="{log7}"
PROMOTED=false
PROMOTION_STARTED=false
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
run_reconcile_promotion() {{
  echo "RECONCILE" >> "{trace7}"
  echo "promoted"
  return 0
}}
do_rollback() {{
  echo "ROLLBACK" >> "{trace7}"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace7}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace7}"
}}
init_deploy_traps
kill -TERM $$
""",
            encoding="utf-8",
        )
        p7 = subprocess.run(["bash", str(s7)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr7 = trace7.read_text(encoding="utf-8").splitlines() if trace7.is_file() else []
        if p7.returncode != 143 or tr7 != ["ROLLBACK", "HANDLE:true:true", "CLEAR"]:
            errors.append(f"TERM with PROMOTION_STARTED=false unexpected result: rc={p7.returncode}, trace={tr7}")

        # 3 (opus-R8-2): Direct main-flow attempt_rollback_once (no signal) redirects stdout/stderr to DEPLOY_LOG_FILE
        trace8 = td_path / "trace8.txt"
        log8 = td_path / "deploy8.log"
        s8 = td_path / "direct_rollback_redirect.sh"
        s8.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
DEPLOY_LOG_FILE="{log8}"
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
do_rollback() {{
  echo "ROLLBACK" >> "{trace8}"
  echo "direct-rollback-stdout"
  echo "direct-rollback-stderr" >&2
  return 0
}}
attempt_rollback_once
""",
            encoding="utf-8",
        )
        p8 = subprocess.run(["bash", str(s8)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr8 = trace8.read_text(encoding="utf-8").splitlines() if trace8.is_file() else []
        log8_text = log8.read_text(encoding="utf-8") if log8.is_file() else ""
        if p8.returncode != 0 or tr8 != ["ROLLBACK"]:
            errors.append(f"Direct attempt_rollback_once unexpected result: rc={p8.returncode}, trace={tr8}")
        if p8.stdout != "" or p8.stderr != "":
            errors.append(f"Direct attempt_rollback_once leaked output instead of redirecting: stdout={p8.stdout!r} stderr={p8.stderr!r}")
        if "direct-rollback-stdout" not in log8_text or "direct-rollback-stderr" not in log8_text:
            errors.append(f"Direct attempt_rollback_once did not write do_rollback output into DEPLOY_LOG_FILE: {log8_text!r}")

        # 4a (opus-R8-4): Unwritable DEPLOY_LOG_FILE (parent is regular file) with PROMOTION_STARTED=false on TERM -> still rolls back, exit 143
        blocker9 = td_path / "log-parent-file-9"
        blocker9.write_text("not-a-dir", encoding="utf-8")
        cand9 = td_path / "rel-cand9"
        cand9.mkdir()
        trace9 = td_path / "trace9.txt"
        s9 = td_path / "unwritable_log_rollout_term.sh"
        s9.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand9}"
DEPLOY_LOG_FILE="{blocker9 / 'deploy.log'}"
PROMOTED=false
PROMOTION_STARTED=false
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
do_rollback() {{
  echo "ROLLBACK" >> "{trace9}"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace9}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace9}"
}}
init_deploy_traps
kill -TERM $$
""",
            encoding="utf-8",
        )
        p9 = subprocess.run(["bash", str(s9)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr9 = trace9.read_text(encoding="utf-8").splitlines() if trace9.is_file() else []
        if p9.returncode != 143 or tr9 != ["ROLLBACK", "HANDLE:true:true", "CLEAR"]:
            errors.append(f"TERM with unwritable DEPLOY_LOG_FILE (PROMOTION_STARTED=false) unexpected result: rc={p9.returncode}, trace={tr9}")

        # 4b (opus-R8-4): Unwritable DEPLOY_LOG_FILE with PROMOTION_STARTED=true and reconcile=promoted on TERM -> RECONCILE + CLEAR, exit 143
        blocker10 = td_path / "log-parent-file-10"
        blocker10.write_text("not-a-dir", encoding="utf-8")
        cand10 = td_path / "rel-cand10"
        cand10.mkdir()
        trace10 = td_path / "trace10.txt"
        s10 = td_path / "unwritable_log_promo_term.sh"
        s10.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail
source "{runtime_sh}"
CANDIDATE_DIR="{cand10}"
DEPLOY_LOG_FILE="{blocker10 / 'deploy.log'}"
PROMOTED=false
PROMOTION_STARTED=true
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
run_reconcile_promotion() {{
  echo "RECONCILE" >> "{trace10}"
  echo "promoted"
  return 0
}}
do_rollback() {{
  echo "ROLLBACK" >> "{trace10}"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace10}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace10}"
}}
init_deploy_traps
kill -TERM $$
""",
            encoding="utf-8",
        )
        p10 = subprocess.run(["bash", str(s10)], cwd=ROOT, env=base_env, capture_output=True, text=True)
        tr10 = trace10.read_text(encoding="utf-8").splitlines() if trace10.is_file() else []
        if p10.returncode != 143 or tr10 != ["RECONCILE", "CLEAR"]:
            errors.append(f"TERM with unwritable DEPLOY_LOG_FILE (PROMOTION_STARTED=true, promoted) unexpected result: rc={p10.returncode}, trace={tr10}")

        # 5 (astra-R5-P1-1): DEBUG trap signal-window regression test inside attempt_rollback_once (Bash 3.2 compatible).
        # Sends TERM right before: (a) 1st state assignment, (b) 2nd state assignment (between the two assignments),
        # and (c) redirect_deploy_output_to_log. Every position MUST call do_rollback EXACTLY ONCE and exit 143.
        for pos in ("before_first_assign", "between_assigns", "before_redirect"):
            cand_p = td_path / f"rel-cand-sig-{pos}"
            cand_p.mkdir()
            trace_p = td_path / f"trace-sig-{pos}.txt"
            log_p = td_path / f"deploy-sig-{pos}.log"
            sp = td_path / f"sig_window_{pos}.sh"
            sp.write_text(
                f"""#!/usr/bin/env bash
set -euo pipefail
set -o functrace
source "{runtime_sh}"
CANDIDATE_DIR="{cand_p}"
DEPLOY_LOG_FILE="{log_p}"
PROMOTED=false
PROMOTION_STARTED=false
ROLLOUT_STARTED=true
ROLLBACK_ATTEMPTED=false
ROLLBACK_SUCCEEDED=false
do_rollback() {{
  echo "ROLLBACK" >> "{trace_p}"
  return 0
}}
handle_failed_candidate_hook() {{
  echo "HANDLE:$1:$2" >> "{trace_p}"
}}
clear_deploy_in_progress() {{
  echo "CLEAR" >> "{trace_p}"
}}
TARGET_POS="{pos}"
ASSIGN_SEEN=0
TERM_INJECTED=false
on_debug_step() {{
  if [[ "$TERM_INJECTED" == "true" ]]; then
    return 0
  fi
  if [[ "${{FUNCNAME[1]:-}}" != "attempt_rollback_once" ]]; then
    return 0
  fi
  case "$BASH_COMMAND" in
    ROLLBACK_IN_PROGRESS=true|ROLLBACK_ATTEMPTED=true)
      ASSIGN_SEEN=$(( ASSIGN_SEEN + 1 ))
      if [[ "$TARGET_POS" == "before_first_assign" && "$ASSIGN_SEEN" == "1" ]]; then
        TERM_INJECTED=true
        echo "INJECTED:before_first_assign" >> "{trace_p}"
        kill -TERM $$
      elif [[ "$TARGET_POS" == "between_assigns" && "$ASSIGN_SEEN" == "2" ]]; then
        TERM_INJECTED=true
        echo "INJECTED:between_assigns" >> "{trace_p}"
        kill -TERM $$
      fi
      ;;
    redirect_deploy_output_to_log*)
      if [[ "$TARGET_POS" == "before_redirect" ]]; then
        TERM_INJECTED=true
        echo "INJECTED:before_redirect" >> "{trace_p}"
        kill -TERM $$
      fi
      ;;
  esac
}}
init_deploy_traps
trap 'on_debug_step' DEBUG
attempt_rollback_once || true
exit 1
""",
                encoding="utf-8",
            )
            pp = subprocess.run(["bash", str(sp)], cwd=ROOT, env=base_env, capture_output=True, text=True)
            trp = trace_p.read_text(encoding="utf-8").splitlines() if trace_p.is_file() else []
            rb_cnt = trp.count("ROLLBACK")
            if pp.returncode != 143 or rb_cnt != 1 or f"INJECTED:{pos}" not in trp or "HANDLE:true:true" not in trp or "CLEAR" not in trp:
                errors.append(
                    f"astra-R5-P1-1 ({pos}): expected rc=143, 1 ROLLBACK, INJECTED, HANDLE:true:true, CLEAR; "
                    f"got rc={pp.returncode}, trace={trp}, stderr={pp.stderr!r}"
                )

    return errors


def check_pre_deploy_backup_verifier_tests() -> list[str]:
    """Unit tests for scripts/backup/verify_backup_artifact.py (astra-R4-P1-3)."""
    errors: list[str] = []
    vb = _load_module("verify_backup_artifact", ROOT / "scripts/backup/verify_backup_artifact.py")
    import hashlib

    def make_bundle(
        bdir: Path,
        *,
        run_id: str = "pre-0123456789abcdef",
        db: str = "large_lunch_staging",
        arch_name: str = "pre-20261225T000000Z-a1b2c3d4.sql.gz.cms",
        empty_db_mode: bool = False,
    ):
        arch = bdir / arch_name
        data = b"encrypted-backup-payload-bytes"
        arch.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        (bdir / f"{arch_name}.sha256").write_text(f"{digest}  {arch_name}\n", encoding="utf-8")
        if empty_db_mode:
            meta = {
                "manifest_version": 2,
                "archive": arch_name,
                "sha256": digest,
                "database": db,
                "run_id": run_id,
                "empty_db_mode": True,
                "catalog_snapshot_consistent": False,
            }
        else:
            meta = {
                "manifest_version": 2,
                "archive": arch_name,
                "sha256": digest,
                "database": db,
                "run_id": run_id,
                "empty_db_mode": False,
                "flyway_version": "12",
                "tables": 53,
                "catalog_snapshot_consistent": True,
                "active_release_id": None,
                "catalog_revision": 1,
                "active_release": None,
                "source_policy_digest": "a" * 64,
                "stable_counts": {"catalog_venue": 0, "catalog_offer": 0, "source_policy": 0},
                "observed_counts": {"users": 0, "auth_session": 0, "ai_request": 0},
            }
        (bdir / f"{arch_name}.meta.json").write_text(json.dumps(meta) + "\n", encoding="utf-8")
        st = bdir / "latest-pre-success.json"
        st.write_text(
            json.dumps({"status": "ok", "prefix": "pre", "archive": arch_name, "run_id": run_id}) + "\n",
            encoding="utf-8",
        )
        return arch, st

    with tempfile.TemporaryDirectory() as td:
        bdir = Path(td)
        arch, st = make_bundle(bdir)
        res = vb.verify_pre_deploy_backup(bdir, st, "pre-0123456789abcdef", "large_lunch_staging")
        if res["archive"] != arch.name or res["database"] != "large_lunch_staging":
            errors.append(f"verify_pre_deploy_backup valid bundle returned unexpected result: {res}")

        def expect_fail(
            label: str,
            run_id: str = "pre-0123456789abcdef",
            db: str = "large_lunch_staging",
            expected_substrings: tuple[str, ...] = (),
        ):
            try:
                vb.verify_pre_deploy_backup(bdir, st, run_id, db)
                errors.append(f"verify_pre_deploy_backup unexpectedly accepted: {label}")
            except vb.BackupVerificationError as exc:
                msg = str(exc)
                for sub in expected_substrings:
                    if sub not in msg:
                        errors.append(
                            f"verify_pre_deploy_backup error for {label} missing {sub!r}: {msg}"
                        )

        # Wrong run_id (stale backup / skipped backup)
        expect_fail("mismatched run_id", run_id="pre-ffffffffffffffff")
        # Wrong database
        expect_fail("mismatched database", db="wrong_db")

        # Corrupted archive -> checksum mismatch
        arch.write_bytes(b"tampered-bytes")
        expect_fail("tampered archive checksum mismatch")

        # opus-R8-3: status file run_id stale while manifest run_id (and everything else) is valid
        arch, st = make_bundle(bdir)
        st_doc = json.loads(st.read_text(encoding="utf-8"))
        st_doc["run_id"] = "pre-stale00000000000"
        st.write_text(json.dumps(st_doc) + "\n", encoding="utf-8")
        expect_fail(
            "stale status file run_id with valid manifest run_id",
            expected_substrings=("Status file", "run_id mismatch"),
        )

        # opus-R8-3: manifest sha256 mismatch while .sha256 checksum file (and everything else) is valid
        arch, st = make_bundle(bdir)
        mp = bdir / f"{arch.name}.meta.json"
        m = json.loads(mp.read_text(encoding="utf-8"))
        m["sha256"] = ("0" * 64) if m["sha256"] != ("0" * 64) else ("1" * 64)
        mp.write_text(json.dumps(m) + "\n", encoding="utf-8")
        expect_fail(
            "mismatched manifest sha256 with valid .sha256 file",
            expected_substrings=("Manifest", "sha256 does not match"),
        )

        # Restore archive, tamper manifest run_id
        arch, st = make_bundle(bdir)
        mp = bdir / f"{arch.name}.meta.json"
        m = json.loads(mp.read_text(encoding="utf-8"))
        m["run_id"] = "pre-stale00000000000"
        mp.write_text(json.dumps(m), encoding="utf-8")
        expect_fail("mismatched manifest run_id")

        # Missing archive
        arch, st = make_bundle(bdir)
        arch.unlink()
        expect_fail("missing archive file")

        # Missing meta.json
        arch, st = make_bundle(bdir)
        (bdir / f"{arch.name}.meta.json").unlink()
        expect_fail("missing manifest file")

        # astra-R5-P3-1: Wrong archive category prefix (mysql-* instead of pre-*) must be rejected
        arch, st = make_bundle(bdir, arch_name="mysql-20261225T000000Z-a1b2c3d4.sql.gz.cms")
        expect_fail("wrong archive prefix mysql-* for pre", expected_substrings=("Invalid archive filename",))

        # astra-R5-P3-1: Truncated 4-field manifest (missing manifest_version / v2 fields) must be rejected
        arch, st = make_bundle(bdir)
        mp = bdir / f"{arch.name}.meta.json"
        m_full = json.loads(mp.read_text(encoding="utf-8"))
        mp.write_text(
            json.dumps({k: m_full[k] for k in ("archive", "sha256", "run_id", "database")}) + "\n",
            encoding="utf-8",
        )
        expect_fail("4-field manifest without manifest_version", expected_substrings=("manifest_version=2",))

        # astra-R5-P3-1: v2 manifest missing required field (source_policy_digest) must be rejected
        arch, st = make_bundle(bdir)
        mp = bdir / f"{arch.name}.meta.json"
        m_trunc = json.loads(mp.read_text(encoding="utf-8"))
        m_trunc.pop("source_policy_digest")
        mp.write_text(json.dumps(m_trunc) + "\n", encoding="utf-8")
        expect_fail("truncated v2 manifest missing source_policy_digest", expected_substrings=("missing required field",))

        # astra-R5-P3-1: Valid empty_db_mode=true v2 manifest is accepted, but catalog_snapshot_consistent=true is rejected
        arch, st = make_bundle(bdir, empty_db_mode=True)
        res_empty = vb.verify_pre_deploy_backup(bdir, st, "pre-0123456789abcdef", "large_lunch_staging")
        if res_empty["archive"] != arch.name:
            errors.append(f"astra-R5-P3-1: valid empty_db_mode v2 manifest rejected or unexpected: {res_empty}")
        mp = bdir / f"{arch.name}.meta.json"
        m_bad_empty = json.loads(mp.read_text(encoding="utf-8"))
        m_bad_empty["catalog_snapshot_consistent"] = True
        mp.write_text(json.dumps(m_bad_empty) + "\n", encoding="utf-8")
        expect_fail("empty_db_mode=true with consistent=true", expected_substrings=("catalog_snapshot_consistent=false",))

        # astra-R6-P3-2: source_policy_digest with trailing LF must be rejected (fullmatch, not match+$)
        arch, st = make_bundle(bdir)
        mp = bdir / f"{arch.name}.meta.json"
        m_lf = json.loads(mp.read_text(encoding="utf-8"))
        m_lf["source_policy_digest"] = ("a" * 64) + "\n"
        mp.write_text(json.dumps(m_lf) + "\n", encoding="utf-8")
        expect_fail("source_policy_digest with trailing LF", expected_substrings=("source_policy_digest",))

    return errors


def _extract_ci_run_blocks(yaml_text: str) -> list[tuple[int, str]]:
    """Pure-stdlib extractor for `run:` shell commands in GitHub Actions workflow YAML."""
    lines = yaml_text.splitlines()
    blocks: list[tuple[int, str]] = []
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*(?:-\s+)?)run:\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        base_indent = len(m.group(1))
        rest = m.group(2).strip()
        if rest and not rest.startswith(("|", ">")):
            blocks.append((i + 1, rest))
            i += 1
            continue
        start_line = i + 2
        i += 1
        body: list[str] = []
        block_indent: int | None = None
        while i < len(lines):
            ln = lines[i]
            if not ln.strip():
                body.append("")
                i += 1
                continue
            cur_indent = len(ln) - len(ln.lstrip(" "))
            if cur_indent <= base_indent:
                break
            if block_indent is None:
                block_indent = cur_indent
            body.append(ln[block_indent:] if len(ln) >= block_indent else ln.lstrip(" "))
            i += 1
        blocks.append((start_line, "\n".join(body)))
    return blocks


def check_no_chained_shell_assertions() -> list[str]:
    """Static check rejecting standalone `test ... && test ...` or `[[ ... ]] && [[ ... ]]` assertions
    in ci.yml run: blocks and deploy/ + scripts/ shell scripts (astra-R4-P2-12, opus-R7-1)."""
    errors: list[str] = []
    chained_re = re.compile(
        r"^\s*(?:test\s+.+&&\s*test\s+[^|&]+|\[\[.+?\]\]\s*&&\s*\[\[.+?\]\]|\[\s+.+?\s+\]\s*&&\s*\[\s+.+?\s+\])(?:\s*#.*)?$"
    )

    # Self-check the regex so a broken regex cannot silently pass
    for sample in ('test "$a" = "1" && test "$b" = "2"', '[[ "$a" == "1" ]] && [[ "$b" == "2" ]]'):
        if not chained_re.match(sample):
            errors.append(f"internal error: chained assertion regex failed to match {sample!r}")

    ci_path = ROOT / ".github/workflows/ci.yml"
    for start_line, block in _extract_ci_run_blocks(ci_path.read_text(encoding="utf-8")):
        for offset, ln in enumerate(block.splitlines()):
            if ln.lstrip().startswith("#"):
                continue
            if chained_re.match(ln):
                errors.append(
                    f".github/workflows/ci.yml:{start_line + offset}: disallowed chained assertion under set -e: {ln.strip()!r}"
                )

    for base_dir in (ROOT / "deploy", ROOT / "scripts"):
        for sh_path in sorted(base_dir.rglob("*.sh")):
            for lineno, ln in enumerate(sh_path.read_text(encoding="utf-8").splitlines(), start=1):
                if ln.lstrip().startswith("#"):
                    continue
                if chained_re.match(ln):
                    errors.append(
                        f"{sh_path.relative_to(ROOT)}:{lineno}: disallowed chained assertion under set -e: {ln.strip()!r}"
                    )

    return errors



def check_restore_manifest_tests() -> list[str]:
    """Unit & static tests for scripts/backup/verify_restore_manifest.py and restore-drill.sh (astra-R5-P2-7, P2-8, P3-3)."""
    errors: list[str] = []
    vrm = _load_module("verify_restore_manifest", ROOT / "scripts/backup/verify_restore_manifest.py")
    rd_text = (ROOT / "scripts/backup/restore-drill.sh").read_text(encoding="utf-8")

    # astra-R5-P3-3: Direct mode usage example must include --ci-test-mode
    if "--ci-test-mode --verify-existing-db" not in rd_text:
        errors.append("astra-R5-P3-3: restore-drill.sh Usage example for direct mode is missing --ci-test-mode")

    # astra-R5-P2-8 static check: restore-drill.sh rejects --expected-source-db when manifest is absent and delegates to verify_restore_manifest.py
    if "verify_restore_manifest.py" not in rd_text:
        errors.append("astra-R5-P2-8: restore-drill.sh does not delegate manifest verification to verify_restore_manifest.py")
    if 'EXPECTED_SOURCE_DB" && "$META_VERIFIED" != "true"' not in rd_text:
        errors.append("astra-R5-P2-8: restore-drill.sh missing final META_VERIFIED guard for --expected-source-db")

    # astra-R5-P2-7 static check: all three scripts capture compgen -e and check CI_TEST_MODE at test branch entries
    for rel in ("scripts/backup/backup-mysql.sh", "scripts/backup/restore-drill.sh", "deploy/init-db-users.sh"):
        txt = (ROOT / rel).read_text(encoding="utf-8")
        if '< <(compgen -e)' in txt:
            errors.append(f"astra-R5-P2-7: {rel} still uses unchecked process substitution < <(compgen -e)")
        if 'if ! _exported_vars="$(compgen -e)"; then' not in txt:
            errors.append(f"astra-R5-P2-7: {rel} must capture compgen -e and exit 2 on failure")

    # Negative Case 1 (astra-R5-P2-8): --expected-source-db + --allow-legacy-no-meta + missing manifest -> MUST fail
    try:
        vrm.validate_restore_preconditions(
            has_meta=False,
            expected_source_db="large_lunch_staging",
            require_consistent_snapshot=False,
            allow_legacy_no_meta=True,
            direct_mode=False,
        )
        errors.append("astra-R5-P2-8: --expected-source-db with --allow-legacy-no-meta and no manifest was allowed")
    except vrm.RestoreManifestError as exc:
        if "--expected-source-db" not in str(exc):
            errors.append(f"astra-R5-P2-8: unexpected precondition error: {exc}")

    valid_sha = "a" * 64
    valid_digest = "b" * 64
    arch_name = "mysql-20261225T000000Z-a1b2c3d4.sql.gz.cms"

    def run_vrm(meta_obj: dict, *, req_consistent: bool = False, allow_legacy: bool = True, expected_db: str = ""):
        with tempfile.TemporaryDirectory() as td:
            mp = Path(td) / f"{arch_name}.meta.json"
            mp.write_text(json.dumps(meta_obj) + "\n", encoding="utf-8")
            return vrm.verify_restore_manifest(
                mp,
                actual_sha=valid_sha,
                base_name=arch_name,
                flyway_ver="12",
                table_count=53,
                catalog_rev=1,
                venues=0,
                offers=0,
                policies=0,
                policy_digest=valid_digest,
                require_consistent_snapshot=req_consistent,
                allow_legacy_manifest=allow_legacy,
                direct_mode=False,
                target_db_name="large_lunch_restore_drill",
                expected_source_db=expected_db,
                active_rel_is_null=True,
            )

    base_v1 = {
        "archive": arch_name,
        "sha256": valid_sha,
        "flyway_version": "12",
        "tables": 53,
        "active_release_id": None,
        "catalog_revision": 1,
        "counts": {"catalog_venue": 0, "catalog_offer": 0, "source_policy": 0},
    }

    # Negative Case 2 (astra-R5-P2-8): --expected-source-db + --allow-legacy-manifest + v1 missing database -> MUST fail
    try:
        run_vrm(dict(base_v1), req_consistent=False, allow_legacy=True, expected_db="large_lunch_staging")
        errors.append("astra-R5-P2-8: v1 manifest missing database passed despite --expected-source-db")
    except vrm.RestoreManifestError as exc:
        if "database" not in str(exc):
            errors.append(f"astra-R5-P2-8: unexpected v1 missing-database error: {exc}")

    # Negative Case 3a/3b/3c/3d (astra-R5-P2-8): --require-consistent-snapshot + --allow-legacy-manifest
    # with missing field, string "false", string "true", or boolean false -> ALL MUST fail
    for label, val in (
        ("missing", object()),
        ('string "false"', "false"),
        ('string "true"', "true"),
        ("int 1", 1),
        ("bool False", False),
    ):
        m = dict(base_v1)
        m["database"] = "large_lunch_staging"
        if isinstance(val, (str, int, bool)):
            m["catalog_snapshot_consistent"] = val
        try:
            run_vrm(m, req_consistent=True, allow_legacy=True, expected_db="large_lunch_staging")
            errors.append(f"astra-R5-P2-8: v1 manifest with catalog_snapshot_consistent={label} passed --require-consistent-snapshot")
        except vrm.RestoreManifestError:
            pass

    # Positive check: v1 manifest with strict JSON boolean True + matching database succeeds
    m_ok = dict(base_v1)
    m_ok["database"] = "large_lunch_staging"
    m_ok["catalog_snapshot_consistent"] = True
    cons, mver, lvl = run_vrm(m_ok, req_consistent=True, allow_legacy=True, expected_db="large_lunch_staging")
    if cons is not True or mver != 1 or lvl != "degraded_legacy_manifest":
        errors.append(f"astra-R5-P2-8: valid v1 manifest returned unexpected tuple {(cons, mver, lvl)}")

    # astra-R6-P3-2: v2 source_policy_digest with trailing LF must be rejected (even with inconsistent snapshot)
    m_v2_lf = {
        "manifest_version": 2,
        "archive": arch_name,
        "sha256": valid_sha,
        "database": "large_lunch_staging",
        "empty_db_mode": False,
        "flyway_version": "12",
        "tables": 53,
        "catalog_snapshot_consistent": False,
        "active_release_id": None,
        "catalog_revision": 1,
        "active_release": None,
        "source_policy_digest": valid_digest + "\n",
        "stable_counts": {"catalog_venue": 0, "catalog_offer": 0, "source_policy": 0},
        "observed_counts": {"users": 0, "auth_session": 0, "ai_request": 0},
    }
    try:
        run_vrm(m_v2_lf, req_consistent=False, allow_legacy=False, expected_db="large_lunch_staging")
        errors.append("astra-R6-P3-2: verify_restore_manifest accepted source_policy_digest with trailing LF")
    except vrm.RestoreManifestError as exc:
        if "source_policy_digest" not in str(exc):
            errors.append(f"astra-R6-P3-2: unexpected error for trailing-LF digest: {exc}")

    return errors


def check_health_monitor_tests() -> list[str]:
    """Behavioral tests for scripts/ops/health-monitor.sh (astra-R5-P1-3, astra-R5-P2-10)."""
    errors: list[str] = []
    hm_sh = ROOT / "scripts/ops/health-monitor.sh"
    base_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}

    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)

        # 1. astra-R5-P1-3: Source check_deploy_state_markers and verify .last-unrecovered-failed alerts without early exit
        stg = td_path / "stg1"
        stg.mkdir()
        p_clean = subprocess.run(
            [
                "bash",
                "-c",
                f'set -euo pipefail; source "{hm_sh}"; ALERTS=(); check_deploy_state_markers "{stg}" 30; printf "%s\n" "${{ALERTS[@]:-}}"',
            ],
            cwd=ROOT,
            env=base_env,
            capture_output=True,
            text=True,
        )
        if p_clean.returncode != 0 or p_clean.stdout.strip() != "":
            errors.append(f"astra-R5-P1-3: clean staging dir emitted unexpected alerts: rc={p_clean.returncode}, out={p_clean.stdout!r}")

        (stg / ".last-unrecovered-failed").write_text("rel-20261225T000001Z.111\n", encoding="utf-8")
        (stg / ".promotion-recovery-needed").write_text("{}", encoding="utf-8")
        p_unrec = subprocess.run(
            [
                "bash",
                "-c",
                f'set -euo pipefail; source "{hm_sh}"; ALERTS=(); check_deploy_state_markers "{stg}" 30; printf "%s\n" "${{ALERTS[@]:-}}"',
            ],
            cwd=ROOT,
            env=base_env,
            capture_output=True,
            text=True,
        )
        alerts_1 = [ln.strip() for ln in p_unrec.stdout.splitlines() if ln.strip()]
        if p_unrec.returncode != 0 or "unrecovered_failed_release:rel-20261225T000001Z.111" not in alerts_1 or "promotion_recovery_needed" not in alerts_1:
            errors.append(f"astra-R5-P1-3: check_deploy_state_markers failed to alert unrecovered release: rc={p_unrec.returncode}, alerts={alerts_1}")

        # 2. astra-R5-P2-10: End-to-end behavioral test when resolve-compose AND resolve_backup_config both fail:
        #    health-monitor.sh MUST NOT exit early, MUST emit JSON with release_pointer_invalid, backup_config_invalid,
        #    promotion_recovery_needed, and unrecovered_failed_release:<dir>, and MUST NOT invoke docker.
        root2 = td_path / "root2"
        env2 = root2 / "env"
        stg2 = root2 / "staging"
        stub_bin = td_path / "stub-bin"
        docker_called = td_path / "docker-was-called"
        env2.mkdir(parents=True, mode=0o700)
        stg2.mkdir(parents=True, mode=0o700)
        stub_bin.mkdir(mode=0o700)

        docker_stub = stub_bin / "docker"
        docker_stub.write_text(f"#!/usr/bin/env bash\ntouch '{docker_called}'\nexit 99\n", encoding="utf-8")
        os.chmod(docker_stub, 0o755)

        # Broken current symlink -> resolve-compose fails
        os.symlink("releases/rel-nonexistent", stg2 / "current")
        (stg2 / ".promotion-recovery-needed").write_text("{}", encoding="utf-8")
        (stg2 / ".last-unrecovered-failed").write_text("rel-20261225T000002Z.222\n", encoding="utf-8")
        # Invalid relative BACKUP_DIR in backup.env -> resolve_backup_config fails
        benv2 = env2 / "backup.env"
        benv2.write_text("BACKUP_DIR=relative/bad-dir\n", encoding="utf-8")
        os.chmod(benv2, 0o600)

        p_hm = subprocess.run(
            ["bash", str(hm_sh)],
            cwd=ROOT,
            env={
                "PATH": f"{stub_bin}:{os.environ.get('PATH', '/usr/bin:/bin')}",
                "LUNCH_ROOT": str(root2),
                "LUNCH_ENV_DIR": str(env2),
                "ALERT_WEBHOOK_URL": "",
            },
            capture_output=True,
            text=True,
        )
        if docker_called.exists():
            errors.append("astra-R5-P2-10: health-monitor.sh invoked docker despite invalid compose pointer")
        if p_hm.returncode != 1:
            errors.append(f"astra-R5-P2-10: health-monitor.sh expected exit 1 on alerts, got {p_hm.returncode} (stderr={p_hm.stderr!r})")
        try:
            rep = json.loads(p_hm.stdout)
        except Exception as exc:
            errors.append(f"astra-R5-P2-10: health-monitor.sh did not emit valid JSON report on helper failures: {exc} (stdout={p_hm.stdout!r}, stderr={p_hm.stderr!r})")
            rep = {}
        rep_alerts = set(rep.get("alerts") or [])
        expected_alerts = {
            "release_pointer_invalid",
            "backup_config_invalid",
            "promotion_recovery_needed",
            "unrecovered_failed_release:rel-20261225T000002Z.222",
        }
        missing_alerts = expected_alerts - rep_alerts
        if rep.get("status") != "ALERT" or missing_alerts:
            errors.append(f"astra-R5-P2-10: health-monitor.sh missing expected alerts {sorted(missing_alerts)} (got status={rep.get('status')!r}, alerts={sorted(rep_alerts)})")

        # 3. astra-R6-P1-1: Newly corrupted or unreadable .deploy-in-progress (mtime=0m) MUST immediately alert
        #    deploy_in_progress_marker_unreadable, and consecutive deploy failing pre-rollout after backfilled pointer
        #    MUST still alert unrecovered_failed_release:<dir>.
        stg3 = td_path / "stg3"
        stg3.mkdir()
        (stg3 / ".deploy-in-progress").write_text("{corrupt-json", encoding="utf-8")
        p_corrupt = subprocess.run(
            [
                "bash",
                "-c",
                f'set -euo pipefail; source "{hm_sh}"; ALERTS=(); check_deploy_state_markers "{stg3}" 30; printf "%s\n" "${{ALERTS[@]:-}}"',
            ],
            cwd=ROOT,
            env=base_env,
            capture_output=True,
            text=True,
        )
        alerts_3 = [ln.strip() for ln in p_corrupt.stdout.splitlines() if ln.strip()]
        if p_corrupt.returncode != 0 or "deploy_in_progress_marker_unreadable" not in alerts_3:
            errors.append(f"astra-R6-P1-1: corrupt .deploy-in-progress did not trigger deploy_in_progress_marker_unreadable: rc={p_corrupt.returncode}, alerts={alerts_3}")

        # 3b. astra-R6-P1-1 end-to-end: pointer write fails after .failed-release -> next preflight backfills pointer ->
        #     second deploy fails pre-rollout -> health-monitor check_deploy_state_markers STILL alerts unrecovered_failed_release
        rm = _load_module("release_manager", ROOT / "deploy/release_manager.py")
        stg4 = td_path / "stg4"
        rel4 = stg4 / "releases"
        rel4.mkdir(parents=True)
        r0 = _make_valid_release(rel4, "rel-20261225T000000Z.000")
        r1 = _make_valid_release(rel4, "rel-20261225T000001Z.111")
        r2 = _make_valid_release(rel4, "rel-20261225T000002Z.222")
        rm.atomic_symlink(f"releases/{r0.name}", stg4 / "current")
        rm.mark_deploy_in_progress(stg4, r1, r0)
        try:
            rm.handle_failed_candidate(
                stg4,
                r1,
                rollout_started=True,
                rollback_succeeded=False,
                replace_fn=lambda _s, _d: (_ for _ in ()).throw(OSError("pointer write failed")),
            )
        except rm.ReleaseError:
            pass
        with contextlib.redirect_stderr(io.StringIO()):
            rm.preflight_check_links(stg4)
        rm.handle_failed_candidate(stg4, r2, rollout_started=False, rollback_succeeded=False)
        p_e2e = subprocess.run(
            [
                "bash",
                "-c",
                f'set -euo pipefail; source "{hm_sh}"; ALERTS=(); check_deploy_state_markers "{stg4}" 30; printf "%s\n" "${{ALERTS[@]:-}}"',
            ],
            cwd=ROOT,
            env=base_env,
            capture_output=True,
            text=True,
        )
        alerts_4 = [ln.strip() for ln in p_e2e.stdout.splitlines() if ln.strip()]
        if p_e2e.returncode != 0 or f"unrecovered_failed_release:{r1.name}" not in alerts_4:
            errors.append(
                f"astra-R6-P1-1 (e2e): health-monitor lost alert after pointer backfill + pre-rollout failure: "
                f"rc={p_e2e.returncode}, alerts={alerts_4}"
            )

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
    checks["release_manager.py lifecycle & recovery tests"] = check_release_manager_tests()
    checks["backup-mysql.sh config/gating/linkage tests"] = check_backup_config_precedence_tests()
    checks["staging_runtime.sh traps & test-var rejection"] = check_staging_runtime_tests()
    checks["verify_backup_artifact.py pre-deploy tests"] = check_pre_deploy_backup_verifier_tests()
    checks["verify_restore_manifest.py & restore-drill tests"] = check_restore_manifest_tests()
    checks["health-monitor.sh marker & helper-failure tests"] = check_health_monitor_tests()
    checks["no chained shell test assertions"] = check_no_chained_shell_assertions()

    failed = False
    for name, errs in checks.items():
        print(f"{name}: {'ok' if not errs else f'{len(errs)} error(s)'}")
        for err in errs:
            print(f"  - {err}")
        failed |= bool(errs)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
