#!/usr/bin/env python3
"""Strict parser and validator for managed staging/ops KEY=VALUE env files.

Enforces a single unambiguous syntax across shell scripts, Python validators, and Docker Compose env_file:
  - Reads raw bytes and decodes strictly as UTF-8 (no universal newline translation); splits strictly on LF ('\n').
  - Rejects CR ('\r'), NUL, all control characters other than '\n' and '\t' (including vertical tab '\v',
    form feed '\f', DEL, C1 controls including U+0085 NEL), and Unicode line separators (U+2028, U+2029).
  - Only blank lines, '#' comments, and KEY=VALUE lines (no 'export ' prefix, no leading spaces before KEY).
  - Rejects duplicate keys.
  - Rejects '$' expansion syntax, backticks, backslashes ('\\'), inline comments (space/tab followed by '#'),
    and leading/trailing value whitespace.
  - Rejects quoted values (single or double quotes), with a narrow exception for OPENAI_MODEL_ALLOWLIST
    when formatted as an unquoted JSON array of strings (e.g. OPENAI_MODEL_ALLOWLIST=["gpt-4.1-mini-2025-04-14"]),
    which Docker Compose, awk, and Python all interpret identically.
  - NEVER echoes raw values in error messages (reports only filename, line number, key name, and reason).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
EXPORT_PREFIX_RE = re.compile(r"^[ \t]*export[ \t]+")
INLINE_COMMENT_RE = re.compile(r"[ \t]#")
UNICODE_LINE_SEPS = {"\u0085", "\u2028", "\u2029"}


class EnvFileSyntaxError(ValueError):
    """Raised when a managed env file violates strict KEY=VALUE syntax (never contains raw values)."""


def _is_valid_json_string_array(raw: str) -> bool:
    if not (raw.startswith("[") and raw.endswith("]")):
        return False
    try:
        parsed = json.loads(raw)
    except Exception:
        return False
    return isinstance(parsed, list) and len(parsed) > 0 and all(isinstance(item, str) and item for item in parsed)


def _find_disallowed_control_char(text: str) -> str | None:
    for ch in text:
        code = ord(ch)
        if ch == "\x00":
            return "NUL byte"
        if ch == "\r":
            return "CR (CRLF or bare CR line endings are not allowed)"
        if ch in UNICODE_LINE_SEPS:
            return f"Unicode line separator U+{code:04X}"
        if (code < 0x20 and ch not in ("\n", "\t")) or code == 0x7F or (0x80 <= code <= 0x9F):
            return f"disallowed control character U+{code:04X}"
    return None


def parse_strict_env_text(
    text: str,
    source_name: str = "<env>",
    *,
    allow_keys: set[str] | None = None,
) -> dict[str, str]:
    ctrl_err = _find_disallowed_control_char(text)
    if ctrl_err is not None:
        raise EnvFileSyntaxError(f"{source_name}: file contains {ctrl_err}")

    kv: dict[str, str] = {}
    for lineno, raw in enumerate(text.split("\n"), start=1):
        stripped = raw.strip(" \t")
        if not stripped or stripped.startswith("#"):
            continue
        if EXPORT_PREFIX_RE.match(raw):
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: 'export' prefix is not allowed in managed env files")
        if raw[0] in (" ", "\t"):
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: leading whitespace before key is not allowed")
        if "=" not in raw:
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: malformed line (expected KEY=VALUE)")

        key, val = raw.split("=", 1)
        if not KEY_RE.match(key):
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: invalid key name (expected ^[A-Z][A-Z0-9_]*$ without spaces)")
        if allow_keys is not None and key not in allow_keys:
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: key '{key}' is not in allowlist")
        if key in kv:
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: duplicate key '{key}'")

        if val != val.strip():
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: key '{key}' has disallowed leading or trailing whitespace")
        if "$" in val:
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: key '{key}' contains disallowed '$' variable expansion syntax")
        if "`" in val:
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: key '{key}' contains disallowed backtick character")
        if "\\" in val:
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: key '{key}' contains disallowed backslash character")
        if INLINE_COMMENT_RE.search(val):
            raise EnvFileSyntaxError(
                f"{source_name}:{lineno}: key '{key}' contains disallowed inline comment syntax (whitespace followed by '#')"
            )
        if val and (val[0] in ("'", '"') or val[-1] in ("'", '"')):
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: key '{key}' must not use surrounding quotes")
        if "'" in val:
            raise EnvFileSyntaxError(f"{source_name}:{lineno}: key '{key}' must not contain single quotes")
        if '"' in val:
            if not (key == "OPENAI_MODEL_ALLOWLIST" and _is_valid_json_string_array(val)):
                raise EnvFileSyntaxError(f"{source_name}:{lineno}: key '{key}' must not contain double quotes")

        kv[key] = val
    return kv


def parse_strict_env_file(path: Path, *, allow_keys: set[str] | None = None) -> dict[str, str]:
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise EnvFileSyntaxError(f"{path.name}: unreadable env file ({exc.strerror or 'I/O error'})") from None
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise EnvFileSyntaxError(f"{path.name}: file is not valid UTF-8") from None
    return parse_strict_env_text(text, source_name=path.name, allow_keys=allow_keys)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Strict managed env file validator and reader.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="Validate one or more env files strictly.")
    p_check.add_argument("--allow-keys", help="Comma-separated allowlist of permitted keys.")
    p_check.add_argument("files", nargs="+", type=Path)

    p_get = sub.add_parser("get", help="Validate file strictly and print required KEY value.")
    p_get.add_argument("file", type=Path)
    p_get.add_argument("key")

    p_getopt = sub.add_parser("get-optional", help="Validate file strictly and print optional KEY value.")
    p_getopt.add_argument("file", type=Path)
    p_getopt.add_argument("key")

    p_dump = sub.add_parser("dump-allowlist", help="Validate file strictly against allowlist and emit KEY=VALUE lines.")
    p_dump.add_argument("--allow-keys", required=True, help="Comma-separated allowlist of permitted keys.")
    p_dump.add_argument("file", type=Path)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check":
            allow = {k.strip() for k in args.allow_keys.split(",") if k.strip()} if args.allow_keys else None
            for fpath in args.files:
                parse_strict_env_file(fpath, allow_keys=allow)
            return 0
        if args.cmd == "get":
            kv = parse_strict_env_file(args.file)
            if args.key not in kv:
                print(f"ERROR: Missing key '{args.key}' in {args.file.name}", file=sys.stderr)
                return 1
            sys.stdout.write(kv[args.key] + "\n")
            return 0
        if args.cmd == "get-optional":
            kv = parse_strict_env_file(args.file)
            if args.key in kv:
                sys.stdout.write(kv[args.key] + "\n")
            return 0
        if args.cmd == "dump-allowlist":
            allow = {k.strip() for k in args.allow_keys.split(",") if k.strip()}
            kv = parse_strict_env_file(args.file, allow_keys=allow)
            for k, v in kv.items():
                sys.stdout.write(f"{k}={v}\n")
            return 0
    except EnvFileSyntaxError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3
    return 2


if __name__ == "__main__":
    sys.exit(main())
