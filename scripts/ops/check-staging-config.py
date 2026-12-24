#!/usr/bin/env python3
"""Structured CI validator for staging deployment Compose, memory profiles, and Nginx parity.

Verifies invariants that `docker compose config --quiet` alone cannot prove:
  1. Zero host port mappings across all services in deploy/compose.staging.yaml.
  2. Every non-variable image reference in deploy/compose.staging.yaml is pinned to an @sha256: digest.
  3. App containers (api, ai, web, migration, cloudflared) enforce read_only, cap_drop: [ALL], no-new-privileges.
  4. Redis entrypoint does not pass --requirepass on CLI argv.
  5. All deploy/profiles/host-*.env memory profiles keep REDIS_MAXMEMORY >= 32 MiB below REDIS_MEM_LIMIT.
  6. deploy/nginx.conf and deploy/nginx.local.conf differ ONLY in the expected edge-forwarding lines.
  7. Every table created by Flyway migrations is covered in deploy/db-app-grants.json (granted or excluded with reason).
  8. Flyway version queries across backup/restore/deploy/CI use ORDER BY installed_rank DESC LIMIT 1 (never MAX(version)).
"""

from __future__ import annotations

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

    redis_entry = " ".join(str(x) for x in (services.get("redis", {}).get("entrypoint") or []))
    if "--requirepass" in redis_entry:
        errors.append("redis entrypoint must not pass --requirepass on CLI argv")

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


def check_nginx_parity() -> list[str]:
    staging = normalize_nginx(ROOT / "deploy/nginx.conf")
    local = normalize_nginx(ROOT / "deploy/nginx.local.conf")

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

    s_canon = canonicalize(staging)
    l_canon = canonicalize(local)
    if s_canon != l_canon:
        return [
            "deploy/nginx.conf and deploy/nginx.local.conf diverged outside the allowed edge-forwarding directives"
        ]
    return []


def check_db_app_grants() -> list[str]:
    errors: list[str] = []
    mig_dir = ROOT / "services/business-api/src/main/resources/db/migration"
    sql_files = sorted(
        mig_dir.glob("V*__*.sql"),
        key=lambda p: int(re.match(r"V(\d+)__", p.name).group(1)),
    )
    if not sql_files:
        return [f"no Flyway migration files found under {mig_dir}"]

    mig_tables: set[str] = set()
    for p in sql_files:
        text = p.read_text(encoding="utf-8")
        text = re.sub(r"--[^\n]*", "", text)
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        for m in re.finditer(
            r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:`?[A-Za-z0-9_]+`?\.)?`?([A-Za-z0-9_]+)`?",
            text,
            re.I,
        ):
            mig_tables.add(m.group(1))
        for m in re.finditer(
            r"DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:`?[A-Za-z0-9_]+`?\.)?`?([A-Za-z0-9_]+)`?",
            text,
            re.I,
        ):
            mig_tables.discard(m.group(1))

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

    for audit_tbl in ("security_audit", "catalog_audit", "ai_reconciliation"):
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
    canonical_snippet = "FROM flyway_schema_history WHERE success = 1 AND version IS NOT NULL ORDER BY installed_rank DESC LIMIT 1"
    targets = [
        "scripts/backup/backup-mysql.sh",
        "scripts/backup/restore-drill.sh",
        "deploy/staging.sh",
        ".github/workflows/ci.yml",
    ]
    for rel in targets:
        text = (ROOT / rel).read_text(encoding="utf-8")
        non_comment = "\n".join(
            ln for ln in text.splitlines() if not ln.lstrip().startswith("#")
        )
        if re.search(r"MAX\s*\(\s*version\s*\)", non_comment, re.I):
            errors.append(f"{rel} must not use string MAX(version) on flyway_schema_history")
        if canonical_snippet not in non_comment:
            errors.append(f"{rel} is missing the canonical Flyway version query ({canonical_snippet})")
    return errors


def main() -> int:
    checks = {
        "compose.staging.yaml": check_compose_staging(),
        "memory profiles": check_memory_profiles(),
        "nginx staging/local parity": check_nginx_parity(),
        "db-app-grants.json vs migrations": check_db_app_grants(),
        "flyway version query consistency": check_flyway_version_queries(),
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
