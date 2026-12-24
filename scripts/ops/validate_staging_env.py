#!/usr/bin/env python3
"""Staging api.env / ai.env pre-flight validator with AuthSettings.java & application.yml parity.

Used by:
  - deploy/staging.sh (before backup and migration) to fail closed on any config Java would reject,
    plus SMTP_USERNAME/SMTP_PASSWORD (when SMTP_AUTH != false), and to emit Nginx cors-origins.conf
    from the exact same normalized AUTH_ALLOWED_ORIGINS list.
  - scripts/ops/check-staging-config.py to unit-test validation rules in-memory without reading secrets.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

PLACEHOLDER_RE = re.compile(r"(PHASE2_REPLACE|CHANGE_ME)", re.I)
TEST_TURNSTILE_RE = re.compile(r"^[123]x0+[A-F]{2}$")
HOSTNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s.]+\.[^@\s]+$")
SAFE_ORIGIN_CHARS_RE = re.compile(r"^https://[A-Za-z0-9.\[\]:-]+$")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "mailpit", "::1"}


def parse_env_file(path: Path) -> dict[str, str]:
    kv: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in raw:
            raise ValueError(f"Malformed env line in {path.name}")
        k, v = raw.split("=", 1)
        kv[k.strip()] = v.strip()
    return kv


def _csv(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def _is_safe_secret(secret: str) -> bool:
    if not secret or not secret.strip():
        return False
    if len(secret.encode("utf-8")) < 32:
        return False
    if secret.startswith("local-") or secret.startswith("CHANGE_ME"):
        return False
    if PLACEHOLDER_RE.search(secret):
        return False
    return True


def _validate_https_origin(origin: str) -> str | None:
    if PLACEHOLDER_RE.search(origin):
        return f"origin contains placeholder: {origin!r}"
    if not SAFE_ORIGIN_CHARS_RE.match(origin):
        return f"origin has disallowed characters or non-https scheme: {origin!r}"
    try:
        parsed = urlsplit(origin)
    except ValueError as exc:
        return f"invalid origin URI {origin!r}: {exc}"
    if parsed.scheme != "https":
        return f"origin must use https scheme: {origin!r}"
    if parsed.username is not None or parsed.password is not None:
        return f"origin must not include userinfo: {origin!r}"
    if parsed.path or parsed.query or parsed.fragment:
        return f"origin must not include path, query, or fragment: {origin!r}"
    try:
        port = parsed.port
    except ValueError:
        return f"origin has invalid port: {origin!r}"
    if port is not None and not (1 <= port <= 65535):
        return f"origin port out of range: {origin!r}"
    host = (parsed.hostname or "").lower()
    if not host:
        return f"origin missing host: {origin!r}"
    if f"{parsed.scheme}://{parsed.netloc}" != origin:
        return f"origin not canonical scheme://authority: {origin!r}"
    if host in LOCAL_HOSTS or host == "example.com" or host.endswith(".example.com") or host.endswith(".test"):
        return f"origin uses local or placeholder host: {origin!r}"
    if not HOSTNAME_RE.match(host):
        return f"origin host is not a valid hostname: {origin!r}"
    return None


def _parse_int_in_range(raw: str, name: str, lo: int, hi: int, errors: list[str]) -> None:
    if not re.fullmatch(r"-?\d+", raw):
        errors.append(f"{name} must be an integer (got {raw!r})")
        return
    val = int(raw)
    if not (lo <= val <= hi):
        errors.append(f"{name} must be in [{lo}, {hi}] (got {val})")


def validate_staging_env_dict(
    api_kv: dict[str, str],
    ai_kv: dict[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    """Validate staging api.env (and optional ai.env) against AuthSettings.java & application.yml.

    Returns (errors, normalized_origins).
    """
    errors: list[str] = []

    # 1. AUTH_ALLOWED_ORIGINS (URI syntax + https + non-local + deduplicated normalized list)
    origins_raw = api_kv.get("AUTH_ALLOWED_ORIGINS", "")
    origins = _csv(origins_raw)
    normalized_origins: list[str] = []
    if not origins:
        errors.append("AUTH_ALLOWED_ORIGINS must contain at least one https origin")
    else:
        seen: set[str] = set()
        for origin in origins:
            err = _validate_https_origin(origin)
            if err:
                errors.append(f"AUTH_ALLOWED_ORIGINS: {err}")
            elif origin not in seen:
                seen.add(origin)
                normalized_origins.append(origin)

    # 2. JWT & internal service credentials (AuthSettings.java:53-80)
    signing_secret = api_kv.get("JWT_SIGNING_SECRET", "")
    java_token = api_kv.get("JAVA_TO_AI_TOKEN", "")
    ai_token = api_kv.get("AI_TO_JAVA_TOKEN", "")
    kid = api_kv.get("JWT_KEY_ID", "v1")
    prev_secret = api_kv.get("JWT_PREVIOUS_SECRET", "")
    prev_kid = api_kv.get("JWT_PREVIOUS_KEY_ID", "")

    if not kid.strip():
        errors.append("JWT_KEY_ID must be non-blank")
    if not _is_safe_secret(signing_secret):
        errors.append("JWT_SIGNING_SECRET must be >= 32 UTF-8 bytes and non-local/non-placeholder")
    if not _is_safe_secret(java_token):
        errors.append("JAVA_TO_AI_TOKEN must be >= 32 UTF-8 bytes and non-local/non-placeholder")
    if not _is_safe_secret(ai_token):
        errors.append("AI_TO_JAVA_TOKEN must be >= 32 UTF-8 bytes and non-local/non-placeholder")

    if signing_secret and ai_token and signing_secret == ai_token:
        errors.append("AI_TO_JAVA_TOKEN must differ from JWT_SIGNING_SECRET")
    if java_token and ai_token and java_token == ai_token:
        errors.append("JAVA_TO_AI_TOKEN must differ from AI_TO_JAVA_TOKEN")
    if java_token and signing_secret and java_token == signing_secret:
        errors.append("JAVA_TO_AI_TOKEN must differ from JWT_SIGNING_SECRET")

    if prev_secret:
        if not prev_kid.strip():
            errors.append("JWT_PREVIOUS_KEY_ID must be non-blank when JWT_PREVIOUS_SECRET is set")
        elif prev_kid == kid:
            errors.append("JWT_PREVIOUS_KEY_ID must differ from JWT_KEY_ID")
        if not _is_safe_secret(prev_secret):
            errors.append("JWT_PREVIOUS_SECRET must be >= 32 UTF-8 bytes and non-local/non-placeholder")
        if prev_secret in {signing_secret, java_token, ai_token}:
            errors.append("JWT_PREVIOUS_SECRET must differ from JWT_SIGNING_SECRET and service tokens")

    if "JWT_ACCESS_TTL_SECONDS" in api_kv and api_kv["JWT_ACCESS_TTL_SECONDS"] != "":
        _parse_int_in_range(api_kv["JWT_ACCESS_TTL_SECONDS"], "JWT_ACCESS_TTL_SECONDS", 60, 1800, errors)
    if "REFRESH_TOKEN_TTL_DAYS" in api_kv and api_kv["REFRESH_TOKEN_TTL_DAYS"] != "":
        _parse_int_in_range(api_kv["REFRESH_TOKEN_TTL_DAYS"], "REFRESH_TOKEN_TTL_DAYS", 1, 14, errors)

    # 3. Staging cookie & Turnstile invariants (AuthSettings.java:89-112)
    if "AUTH_COOKIE_SECURE" in api_kv and api_kv["AUTH_COOKIE_SECURE"].lower() != "true":
        errors.append("AUTH_COOKIE_SECURE must be true in staging")
    if "TURNSTILE_MODE" in api_kv and api_kv["TURNSTILE_MODE"] != "live":
        errors.append("TURNSTILE_MODE must be live in staging")

    ts_secret = api_kv.get("TURNSTILE_SECRET_KEY", "")
    if not ts_secret or PLACEHOLDER_RE.search(ts_secret) or TEST_TURNSTILE_RE.match(ts_secret):
        errors.append("TURNSTILE_SECRET_KEY is empty, placeholder, or a Cloudflare test key")

    hostnames = _csv(api_kv.get("TURNSTILE_ALLOWED_HOSTNAMES", ""))
    if not hostnames:
        errors.append("TURNSTILE_ALLOWED_HOSTNAMES must contain at least one real hostname")
    else:
        for h in hostnames:
            hl = h.lower()
            if (
                PLACEHOLDER_RE.search(h)
                or hl in LOCAL_HOSTS
                or hl == "example.com"
                or hl.endswith(".example.com")
                or hl.endswith(".test")
                or not HOSTNAME_RE.match(hl)
            ):
                errors.append(f"TURNSTILE_ALLOWED_HOSTNAMES contains invalid/local/placeholder host: {h!r}")

    # 4. Mail & SMTP configuration (AuthSettings.java:81-106 + application.yml:27-37)
    mail_from = api_kv.get("MAIL_FROM_ADDRESS", "")
    if (
        not mail_from
        or not EMAIL_RE.match(mail_from)
        or PLACEHOLDER_RE.search(mail_from)
        or mail_from.lower().endswith(".test")
        or mail_from.lower().endswith("@example.com")
        or mail_from.lower().endswith(".example.com")
    ):
        errors.append("MAIL_FROM_ADDRESS is empty, malformed, or uses a test/placeholder domain")

    smtp_host = api_kv.get("SMTP_HOST", "")
    if (
        not smtp_host
        or smtp_host.lower() in LOCAL_HOSTS
        or PLACEHOLDER_RE.search(smtp_host)
        or not HOSTNAME_RE.match(smtp_host.lower())
    ):
        errors.append("SMTP_HOST is empty, malformed, or points to a local/placeholder server")

    if "SMTP_PORT" in api_kv and api_kv["SMTP_PORT"] != "":
        _parse_int_in_range(api_kv["SMTP_PORT"], "SMTP_PORT", 1, 65535, errors)

    smtp_auth = api_kv.get("SMTP_AUTH", "true").lower()
    if smtp_auth != "false":
        smtp_user = api_kv.get("SMTP_USERNAME", "")
        smtp_pass = api_kv.get("SMTP_PASSWORD", "")
        if not smtp_user or PLACEHOLDER_RE.search(smtp_user):
            errors.append("SMTP_USERNAME is required when SMTP_AUTH is enabled")
        if not smtp_pass or PLACEHOLDER_RE.search(smtp_pass):
            errors.append("SMTP_PASSWORD is required when SMTP_AUTH is enabled")

    # 5. Optional cross-file parity with ai.env
    if ai_kv is not None:
        if ai_kv.get("JAVA_TO_AI_TOKEN", "") != java_token:
            errors.append("JAVA_TO_AI_TOKEN mismatch between api.env and ai.env")
        if ai_kv.get("AI_TO_JAVA_TOKEN", "") != ai_token:
            errors.append("AI_TO_JAVA_TOKEN mismatch between api.env and ai.env")
        if api_kv.get("AI_PROVIDER", "mock") != ai_kv.get("AI_PROVIDER", "mock"):
            errors.append("AI_PROVIDER mismatch between api.env and ai.env")

    return errors, normalized_origins


def render_cors_snippet(origins: list[str]) -> str:
    lines = [
        "# Generated by scripts/ops/validate_staging_env.py from normalized AUTH_ALLOWED_ORIGINS.",
        "map $http_origin $lunch_cors_origin {",
        '    default "";',
    ]
    for origin in origins:
        lines.append(f'    "{origin}" "{origin}";')
    lines.append("}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate staging api.env/ai.env with AuthSettings.java parity.")
    parser.add_argument("--api-env", required=True, type=Path)
    parser.add_argument("--ai-env", type=Path)
    parser.add_argument("--write-cors-conf", type=Path)
    args = parser.parse_args()

    try:
        api_kv = parse_env_file(args.api_env)
        ai_kv = parse_env_file(args.ai_env) if args.ai_env else None
    except Exception as exc:
        print(f"ERROR: Failed to parse env file: {exc}", file=sys.stderr)
        return 3

    errors, origins = validate_staging_env_dict(api_kv, ai_kv)
    if errors:
        print("ERROR: Staging api.env pre-flight validation failed (AuthSettings/SMTP parity):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 3

    if args.write_cors_conf:
        out_path = args.write_cors_conf
        content = render_cors_snippet(origins)
        fd, tmp_name = tempfile.mkstemp(prefix=".cors-origins.", dir=str(out_path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(content)
            os.chmod(tmp_name, 0o644)
            os.replace(tmp_name, out_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    return 0


if __name__ == "__main__":
    sys.exit(main())
