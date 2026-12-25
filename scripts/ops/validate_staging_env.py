#!/usr/bin/env python3
"""Staging api.env / ai.env pre-flight validator with AuthSettings.java & application.yml parity.

Used by:
  - deploy/staging.sh (before backup and migration) to fail closed on any config Java would reject,
    plus SMTP_USERNAME/SMTP_PASSWORD (when SMTP_AUTH != false), and to emit Nginx cors-origins.conf
    from the exact same normalized AUTH_ALLOWED_ORIGINS list.
  - scripts/ops/check-staging-config.py and scripts/ops/test_staging_ops.py to unit-test validation
    rules in-memory without reading secrets.

Security & parity invariants:
  - Uses strict managed env syntax (env_file.py: rejects quotes, '$' expansion, 'export' prefix,
    and duplicate keys) so shell, Python, and Docker Compose interpret identical effective values.
  - Enforces Java java.net.URI hostname rules (rightmost DNS label must start with an ASCII letter).
  - Never echoes raw configuration values in error output (reports only variable name, 1-based list
    index, and failure reason).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from env_file import EnvFileSyntaxError, parse_strict_env_file  # noqa: E402

PLACEHOLDER_RE = re.compile(r"(PHASE2_REPLACE|CHANGE_ME)", re.I)
TEST_TURNSTILE_RE = re.compile(r"^[123]x0+[A-F]{2}$")
DNS_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
TOPLABEL_RE = re.compile(r"^[A-Za-z](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s.]+\.[^@\s]+$")
SAFE_ORIGIN_CHARS_RE = re.compile(r"^https://[A-Za-z0-9.\[\]:-]+$")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "mailpit", "::1"}


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse managed env file using strict syntax (no quotes, '$' expansion, export, or duplicate keys)."""
    return parse_strict_env_file(path)


def is_valid_java_hostname(host: str) -> bool:
    """Match Java java.net.URI RFC 2396 hostname rules (rightmost label must start with ASCII letter)."""
    if not host or len(host) > 253 or host.endswith(".") or host.startswith("."):
        return False
    labels = host.split(".")
    if not labels:
        return False
    for label in labels[:-1]:
        if not DNS_LABEL_RE.match(label):
            return False
    return bool(TOPLABEL_RE.match(labels[-1]))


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
        return "contains placeholder marker"
    if not SAFE_ORIGIN_CHARS_RE.match(origin):
        return "must use https scheme with allowed authority characters only"
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return "invalid URI syntax"
    if parsed.scheme != "https":
        return "must use https scheme"
    if parsed.username is not None or parsed.password is not None:
        return "must not include userinfo"
    if parsed.path or parsed.query or parsed.fragment:
        return "must not include path, query, or fragment"
    try:
        port = parsed.port
    except ValueError:
        return "has invalid port"
    if port is not None and not (1 <= port <= 65535):
        return "port out of range [1, 65535]"
    host = (parsed.hostname or "").lower()
    if not host:
        return "missing host"
    if f"{parsed.scheme}://{parsed.netloc}" != origin:
        return "is not canonical scheme://authority"
    if host in LOCAL_HOSTS or host == "example.com" or host.endswith(".example.com") or host.endswith(".test"):
        return "uses local or placeholder host"
    if not is_valid_java_hostname(host):
        return "host is not a valid Java URI DNS hostname (rightmost label must start with ASCII letter)"
    return None


def _parse_int_in_range(raw: str, name: str, lo: int, hi: int, errors: list[str]) -> None:
    if not re.fullmatch(r"-?\d+", raw):
        errors.append(f"{name} must be an integer")
        return
    val = int(raw)
    if not (lo <= val <= hi):
        errors.append(f"{name} must be in [{lo}, {hi}]")


def validate_staging_env_dict(
    api_kv: dict[str, str],
    ai_kv: dict[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    """Validate staging api.env (and optional ai.env) against AuthSettings.java & application.yml.

    Returns (errors, normalized_origins). Error messages never echo raw config values.
    """
    errors: list[str] = []

    # 1. AUTH_ALLOWED_ORIGINS (URI syntax + Java hostname + https + non-local + deduplicated normalized list)
    origins_raw = api_kv.get("AUTH_ALLOWED_ORIGINS", "")
    origins = _csv(origins_raw)
    normalized_origins: list[str] = []
    if not origins:
        errors.append("AUTH_ALLOWED_ORIGINS must contain at least one https origin")
    else:
        seen: set[str] = set()
        for idx, origin in enumerate(origins, start=1):
            err = _validate_https_origin(origin)
            if err:
                errors.append(f"AUTH_ALLOWED_ORIGINS[{idx}]: {err}")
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

    # 2b. Database port pinned to 3306 in staging (astra-R4-P2-6)
    if "DB_PORT" in api_kv and api_kv["DB_PORT"] != "" and api_kv["DB_PORT"] != "3306":
        errors.append("DB_PORT must be 3306 in staging")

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
        for idx, h in enumerate(hostnames, start=1):
            hl = h.lower()
            if PLACEHOLDER_RE.search(h):
                errors.append(f"TURNSTILE_ALLOWED_HOSTNAMES[{idx}]: contains placeholder marker")
            elif hl in LOCAL_HOSTS or hl == "example.com" or hl.endswith(".example.com") or hl.endswith(".test"):
                errors.append(f"TURNSTILE_ALLOWED_HOSTNAMES[{idx}]: uses local or placeholder host")
            elif not is_valid_java_hostname(hl):
                errors.append(f"TURNSTILE_ALLOWED_HOSTNAMES[{idx}]: invalid Java URI DNS hostname")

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
        or not is_valid_java_hostname(smtp_host.lower())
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
    except EnvFileSyntaxError as exc:
        print(f"ERROR: Failed to parse env file: {exc}", file=sys.stderr)
        return 3
    except Exception:
        print("ERROR: Failed to parse env file due to unexpected I/O error", file=sys.stderr)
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
