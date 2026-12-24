#!/usr/bin/env python3
"""Structured CI validator for staging deployment Compose, memory profiles, Nginx, DB grants, and script invariants.

Verifies invariants that `docker compose config --quiet` alone cannot prove:
  1. Zero host port mappings, pinned @sha256 digests, read_only/cap_drop/no-new-privileges in deploy/compose.staging.yaml.
  2. Redis entrypoint + command + healthcheck: no --requirepass / -a on CLI argv; config file requirepass, umask 077,
     appendonly yes, and maxmemory-policy noeviction are enforced.
  3. All deploy/profiles/host-*.env memory profiles keep REDIS_MAXMEMORY >= 32 MiB below REDIS_MEM_LIMIT.
  4. deploy/nginx.conf and deploy/nginx.local.conf individually satisfy their trust/forwarding/X-Request-Id/error_log
     invariants AND differ ONLY in the allowed edge-forwarding directives.
  5. Every table created by Flyway migrations (ordered DDL + RENAME parser, plus authoritative live information_schema
     table list when --live-tables-file is passed in CI) is covered in deploy/db-app-grants.json; security_audit is
     INSERT-only; catalog_audit and ai_reconciliation omit UPDATE/DELETE.
  6. Canonical Flyway version query consistency across backup/restore/deploy/init/CI (no MAX(version)).
  7. Static safety assertions for deploy/init-db-users.sh (non-destructive wildcard probe; additive-first reconciliation).
  8. Unit tests for scripts/ops/validate_staging_env.py (AuthSettings.java & SMTP pre-flight parity).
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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIGEST_RE = re.compile(r"^[^@\s]+@sha256:[0-9a-f]{64}$")
PLACEHOLDER_IMAGES = {"local/api", "local/ai", "local/web"}
CANONICAL_FLYWAY_QUERY = (
    "SELECT COALESCE((SELECT version FROM flyway_schema_history "
    "WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1), 'NONE')"
)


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

    # Strengthened Redis checks across entrypoint, command, and healthcheck (astra-R2-P2-15).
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
    profiles = sorted((ROOT / "deploy/profiles").glob("host-*.env"))
    if not profiles:
        return ["no host memory profile templates found under deploy/profiles/"]
    for prof in profiles:
        kv: dict[str, str] = {}
        for line in prof.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            k, _, v = line.partition("=")
            kv[k.strip()] = v.strip()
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

    # Individual trust/forwarding/X-Request-Id/error_log assertions per file (astra-R2-P2-8, P2-13, P2-15).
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


def _extract_tables_ordered(sql_files: list[Path]) -> set[str]:
    """Process CREATE TABLE, DROP TABLE, RENAME TABLE, and ALTER TABLE ... RENAME in SQL appearance order."""
    tables: set[str] = set()
    stmt_re = re.compile(
        r"(?P<create>CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:`?[A-Za-z0-9_]+`?\.)?`?(?P<cname>[A-Za-z0-9_]+)`?)"
        r"|(?P<drop>DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?P<dlist>[^;]+))"
        r"|(?P<rename>RENAME\s+TABLE\s+(?P<rlist>[^;]+))"
        r"|(?P<alter>ALTER\s+TABLE\s+(?:`?[A-Za-z0-9_]+`?\.)?`?(?P<aold>[A-Za-z0-9_]+)`?\s+RENAME\s+(?:(?:TO|AS)\s+)?(?:`?[A-Za-z0-9_]+`?\.)?`?(?P<anew>[A-Za-z0-9_]+)`?)",
        re.I | re.S,
    )
    tbl_name_re = re.compile(r"(?:`?[A-Za-z0-9_]+`?\.)?`?([A-Za-z0-9_]+)`?")
    for p in sql_files:
        text = p.read_text(encoding="utf-8")
        text = re.sub(r"--[^\n]*", "", text)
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
    errors: list[str] = []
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
        if CANONICAL_FLYWAY_QUERY not in non_comment:
            errors.append(f"{rel} is missing the exact canonical Flyway version query")
        # Ensure no rogue version SELECT on flyway_schema_history bypasses the canonical query.
        for m in re.finditer(r"SELECT\s+[^;\"'\n]*FROM\s+flyway_schema_history[^;\"'\n]*", non_comment, re.I):
            clause = m.group(0)
            if "COUNT(*)" in clause.upper():
                continue
            if "ORDER BY installed_rank DESC LIMIT 1" not in clause or "version IS NOT NULL" not in clause:
                errors.append(f"{rel} has non-canonical flyway_schema_history query: {clause!r}")
    return errors


def check_init_db_users_safety() -> list[str]:
    """Static regression assertions for astra-R2-P0-1 (safe wildcard probe) & astra-R2-P1-1 (no REVOKE ALL)."""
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
    if 'DROP DATABASE IF EXISTS \\`${CREATED_PROBE_DB}\\`;' not in non_comment:
        errors.append("deploy/init-db-users.sh cleanup trap must only drop CREATED_PROBE_DB")
    if "REFUSED_PRE_MIGRATE_ALREADY_INITIALIZED" not in non_comment:
        errors.append("deploy/init-db-users.sh must emit stable refusal marker when pre-migrate is rejected")
    for var_name, table_name in (
        ("CUR_USER_PRIVS", "information_schema.USER_PRIVILEGES"),
        ("CUR_SCHEMA_PRIVS", "information_schema.SCHEMA_PRIVILEGES"),
        ("CUR_TABLE_PRIVS", "information_schema.TABLE_PRIVILEGES"),
        ("CUR_COL_PRIVS", "information_schema.COLUMN_PRIVILEGES"),
    ):
        pattern = rf'{var_name}="\$\(mysql_root\s+(?:-[A-Za-z-]+\s+)*(?:-r|--raw)\b[^\n]*-e\s+"[^"\n]*{re.escape(table_name)}'
        if not re.search(pattern, non_comment):
            errors.append(
                f"deploy/init-db-users.sh must pass -r (--raw) when reading {table_name} into {var_name}"
            )
    return errors


def check_staging_env_validator_tests() -> list[str]:
    """In-memory unit tests for scripts/ops/validate_staging_env.py (AuthSettings.java + SMTP parity)."""
    errors: list[str] = []
    mod_path = ROOT / "scripts/ops/validate_staging_env.py"
    spec = importlib.util.spec_from_file_location("validate_staging_env", mod_path)
    if spec is None or spec.loader is None:
        return [f"cannot load {mod_path}"]
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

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

    bad_cases = [
        ("short JWT secret", {**base_api, "JWT_SIGNING_SECRET": "short"}, base_ai),
        ("duplicate service tokens", {**base_api, "JAVA_TO_AI_TOKEN": "c" * 40}, {**base_ai, "JAVA_TO_AI_TOKEN": "c" * 40}),
        ("token equals JWT secret", {**base_api, "AI_TO_JAVA_TOKEN": "a" * 40}, {**base_ai, "AI_TO_JAVA_TOKEN": "a" * 40}),
        ("origin with path", {**base_api, "AUTH_ALLOWED_ORIGINS": "https://staging.largelunch.org/app"}, base_ai),
        ("origin with http", {**base_api, "AUTH_ALLOWED_ORIGINS": "http://staging.largelunch.org"}, base_ai),
        ("comma-only hostnames", {**base_api, "TURNSTILE_ALLOWED_HOSTNAMES": " , , "}, base_ai),
        ("cloudflare test key", {**base_api, "TURNSTILE_SECRET_KEY": "2x00000000000000000000AB"}, base_ai),
        ("missing SMTP_USERNAME", {**base_api, "SMTP_USERNAME": ""}, base_ai),
        ("bad JWT TTL", {**base_api, "JWT_ACCESS_TTL_SECONDS": "30"}, base_ai),
        ("AI_PROVIDER mismatch", base_api, {**base_ai, "AI_PROVIDER": "openai"}),
    ]
    for label, api_case, ai_case in bad_cases:
        c_errs, _ = mod.validate_staging_env_dict(api_case, ai_case)
        if not c_errs:
            errors.append(f"validate_staging_env unexpectedly accepted invalid case: {label}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-tables-file", type=Path, default=None)
    args = parser.parse_args()

    checks = {
        "compose.staging.yaml": check_compose_staging(),
        "memory profiles": check_memory_profiles(),
        "nginx staging/local rules & parity": check_nginx_parity(),
        "db-app-grants.json vs migrations": check_db_app_grants(args.live_tables_file),
        "flyway version query consistency": check_flyway_version_queries(),
        "init-db-users.sh safety assertions": check_init_db_users_safety(),
        "validate_staging_env.py unit tests": check_staging_env_validator_tests(),
    }
    failed = False
    for name, errs in checks.items():
        print(f"{name}: {'ok' if not errs else f'{len(errs)} error(s)'}")
        for err in errs:
            print(f"  - {err}")
        failed |= bool(errs)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
