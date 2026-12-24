#!/usr/bin/env python3
"""Structured CI validator for staging deployment Compose, memory profiles, and Nginx parity.

Verifies invariants that `docker compose config --quiet` alone cannot prove:
  1. Zero host port mappings across all services in deploy/compose.staging.yaml.
  2. Every non-variable image reference in deploy/compose.staging.yaml is pinned to an @sha256: digest.
  3. App containers (api, ai, web, migration, cloudflared) enforce read_only, cap_drop: [ALL], no-new-privileges.
  4. Redis entrypoint does not pass --requirepass on CLI argv.
  5. All deploy/profiles/host-*.env memory profiles keep REDIS_MAXMEMORY >= 32 MiB below REDIS_MEM_LIMIT.
  6. deploy/nginx.conf and deploy/nginx.local.conf differ ONLY in the expected edge-forwarding lines.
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


def main() -> int:
    checks = {
        "compose.staging.yaml": check_compose_staging(),
        "memory profiles": check_memory_profiles(),
        "nginx staging/local parity": check_nginx_parity(),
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
