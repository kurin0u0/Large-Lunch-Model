#!/usr/bin/env python3
"""Shared exact privilege & role verifier for managed MySQL accounts.

Used by BOTH:
  - deploy/init-db-users.sh (post-reconciliation verification for all 4 managed accounts)
  - deploy/staging.sh (pre-rollout verify_app_table_grants for llm_app)

Verifies for a managed account ('user'@'host', default host='%'):
  1. SELF_CURRENT_USER strictly equals f"{user}@{host}" (never prefix-matched).
  2. Global (static + dynamic with per-privilege grantable flag), schema-level, table-level,
     and column-level (must be empty) privileges match the exact expected set on BOTH the
     account's own connection view AND root's authoritative view.
  3. Root's view of mysql.global_grants matches expected dynamic privileges by name AND
     WITH_GRANT_OPTION='N'.
  4. Root's view of mysql.role_edges and mysql.default_roles is completely empty (any role
     assigned to a managed account is rejected).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

MIGRATOR_SCHEMA_PRIVS = {
    "ALTER",
    "CREATE",
    "DELETE",
    "DROP",
    "INDEX",
    "INSERT",
    "REFERENCES",
    "SELECT",
    "UPDATE",
}
BACKUP_SCHEMA_PRIVS = {"SELECT", "SHOW VIEW", "TRIGGER", "EVENT"}
BACKUP_DYNAMIC_PRIVS = {"SHOW_ROUTINE": "N"}


def escape_db_grant_pattern(db_name: str) -> str:
    return db_name.replace("_", "\\_")


def build_expected_spec(
    role: str,
    db_name: str,
    db_grant_pattern: str,
    *,
    grants_file: Path | None = None,
    apply_table_grants: bool = True,
) -> dict:
    if role == "migrator":
        return {
            "dynamic_global": {},
            "schema": {db_grant_pattern: set(MIGRATOR_SCHEMA_PRIVS)},
            "table": {},
        }
    if role == "backup":
        return {
            "dynamic_global": dict(BACKUP_DYNAMIC_PRIVS),
            "schema": {db_grant_pattern: set(BACKUP_SCHEMA_PRIVS)},
            "table": {},
        }
    if role == "monitor":
        return {
            "dynamic_global": {},
            "schema": {},
            "table": {(db_name, "ai_request"): {"SELECT"}} if apply_table_grants else {},
        }
    if role == "app":
        if apply_table_grants:
            if grants_file is None:
                raise ValueError("--grants-file is required when verifying role=app with apply_table_grants=true")
            doc = json.loads(grants_file.read_text(encoding="utf-8"))
            table_map = {(db_name, tbl): {p.upper() for p in privs} for tbl, privs in doc["grants"].items()}
        else:
            table_map = {}
        return {
            "dynamic_global": {},
            "schema": {},
            "table": table_map,
        }
    raise ValueError(f"Unknown managed role: {role!r}")


def _check_priv_view(
    view_name: str,
    expected: dict,
    user_privs_raw: str,
    schema_privs_raw: str,
    table_privs_raw: str,
    col_privs_raw: str,
) -> list[str]:
    errors: list[str] = []
    expected_global_privs = set(expected["dynamic_global"].keys())

    # Global privileges (information_schema.USER_PRIVILEGES: PRIVILEGE_TYPE \t IS_GRANTABLE)
    seen_usage = False
    actual_global: dict[str, str] = {}
    for line in user_privs_raw.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 2:
            errors.append(f"[{view_name}] malformed USER_PRIVILEGES row: {parts!r}")
            continue
        priv, gr = parts[0].strip().upper(), parts[1].strip().upper()
        if priv == "USAGE":
            seen_usage = True
            if gr != "NO":
                errors.append(f"[{view_name}] global USAGE unexpectedly grantable ({gr})")
        else:
            actual_global[priv] = gr

    if not seen_usage and not actual_global:
        errors.append(f"[{view_name}] empty USER_PRIVILEGES (missing baseline USAGE row)")

    for priv in sorted(expected_global_privs | set(actual_global.keys())):
        if priv in expected_global_privs and priv not in actual_global:
            errors.append(f"[{view_name}] missing global/dynamic privilege: {priv}")
        elif priv not in expected_global_privs and priv in actual_global:
            errors.append(f"[{view_name}] unexpected global/dynamic privilege: {priv} (grantable={actual_global[priv]})")
        elif actual_global[priv] != "NO":
            errors.append(f"[{view_name}] global/dynamic privilege {priv} unexpectedly grantable ({actual_global[priv]})")

    # Schema privileges (information_schema.SCHEMA_PRIVILEGES: TABLE_SCHEMA \t PRIVILEGE_TYPE \t IS_GRANTABLE)
    actual_schema: dict[str, set[str]] = {}
    for line in schema_privs_raw.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            errors.append(f"[{view_name}] malformed SCHEMA_PRIVILEGES row: {parts!r}")
            continue
        sch, priv, gr = parts[0], parts[1].strip().upper(), parts[2].strip().upper()
        if gr != "NO":
            errors.append(f"[{view_name}] schema privilege {sch}:{priv} unexpectedly grantable ({gr})")
        actual_schema.setdefault(sch, set()).add(priv)

    exp_schema = expected["schema"]
    for sch in sorted(set(exp_schema.keys()) | set(actual_schema.keys())):
        exp_set = exp_schema.get(sch, set())
        act_set = actual_schema.get(sch, set())
        if exp_set - act_set:
            errors.append(f"[{view_name}] missing schema privileges on {sch}: {sorted(exp_set - act_set)}")
        if act_set - exp_set:
            errors.append(f"[{view_name}] unexpected schema privileges on {sch}: {sorted(act_set - exp_set)}")

    # Table privileges (information_schema.TABLE_PRIVILEGES: TABLE_SCHEMA \t TABLE_NAME \t PRIVILEGE_TYPE \t IS_GRANTABLE)
    actual_table: dict[tuple[str, str], set[str]] = {}
    for line in table_privs_raw.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 4:
            errors.append(f"[{view_name}] malformed TABLE_PRIVILEGES row: {parts!r}")
            continue
        sch, tbl, priv, gr = parts[0], parts[1], parts[2].strip().upper(), parts[3].strip().upper()
        if gr != "NO":
            errors.append(f"[{view_name}] table privilege {sch}.{tbl}:{priv} unexpectedly grantable ({gr})")
        actual_table.setdefault((sch, tbl), set()).add(priv)

    exp_table = expected["table"]
    for key in sorted(set(exp_table.keys()) | set(actual_table.keys())):
        exp_set = exp_table.get(key, set())
        act_set = actual_table.get(key, set())
        if exp_set - act_set:
            errors.append(f"[{view_name}] missing table privileges on {key[0]}.{key[1]}: {sorted(exp_set - act_set)}")
        if act_set - exp_set:
            errors.append(f"[{view_name}] unexpected table privileges on {key[0]}.{key[1]}: {sorted(act_set - exp_set)}")

    # Column privileges (information_schema.COLUMN_PRIVILEGES: TABLE_SCHEMA \t TABLE_NAME \t COLUMN_NAME \t PRIVILEGE_TYPE \t IS_GRANTABLE)
    for line in col_privs_raw.splitlines():
        if line.strip():
            errors.append(f"[{view_name}] unexpected column privilege: {line.strip()}")

    return errors


def verify_managed_user_hosts(
    managed_users: list[str],
    root_mysql_users_raw: str,
    expected_host: str = "%",
) -> list[str]:
    """Verify from root's view of mysql.user that managed usernames only exist for expected_host
    and that zero anonymous (empty username) accounts exist (astra-R4-P1-5)."""
    errors: list[str] = []
    managed_set = {u for u in managed_users if u}
    seen_expected: set[str] = set()

    for raw_line in root_mysql_users_raw.splitlines():
        line = raw_line.rstrip("\r\n")
        if line == "":
            continue
        parts = line.split("\t")
        if len(parts) != 2:
            errors.append(f"[root] malformed mysql.user row: {parts!r}")
            continue
        u, h = parts[0], parts[1]
        if u == "":
            errors.append(f"[root] unexpected anonymous MySQL account in mysql.user: ''@'{h}'")
        elif u in managed_set:
            if h != expected_host:
                errors.append(
                    f"[root] unexpected non-'{expected_host}' host for managed account in mysql.user: {u}@{h}"
                )
            else:
                seen_expected.add(u)

    for u in sorted(managed_set - seen_expected):
        errors.append(f"[root] missing expected managed account in mysql.user: {u}@{expected_host}")
    return errors


def verify_account_grants(
    *,
    role: str,
    user: str,
    host: str,
    db_name: str,
    db_grant_pattern: str,
    grants_file: Path | None,
    apply_table_grants: bool,
    self_current_user: str,
    self_user_privs: str,
    self_schema_privs: str,
    self_table_privs: str,
    self_col_privs: str,
    root_user_privs: str,
    root_schema_privs: str,
    root_table_privs: str,
    root_col_privs: str,
    root_global_grants: str,
    root_role_edges: str,
    root_default_roles: str,
    managed_users: list[str] | None = None,
    root_mysql_users: str | None = None,
) -> list[str]:
    expected = build_expected_spec(
        role,
        db_name,
        db_grant_pattern,
        grants_file=grants_file,
        apply_table_grants=apply_table_grants,
    )
    errors: list[str] = []

    expected_cur_user = f"{user}@{host}"
    actual_cur_user = self_current_user.strip()
    if actual_cur_user != expected_cur_user:
        errors.append(
            f"[self] CURRENT_USER() mismatch: got '{actual_cur_user}', expected exact '{expected_cur_user}'"
        )

    # Dynamic global privileges from root view (mysql.global_grants: PRIV \t WITH_GRANT_OPTION)
    actual_dyn: dict[str, str] = {}
    for line in root_global_grants.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 2:
            errors.append(f"[root] malformed mysql.global_grants row: {parts!r}")
            continue
        actual_dyn[parts[0].strip().upper()] = parts[1].strip().upper()

    exp_dyn = expected["dynamic_global"]
    for priv in sorted(set(exp_dyn.keys()) | set(actual_dyn.keys())):
        if priv in exp_dyn and priv not in actual_dyn:
            errors.append(f"[root] missing dynamic privilege in mysql.global_grants: {priv}")
        elif priv not in exp_dyn and priv in actual_dyn:
            errors.append(
                f"[root] unexpected dynamic privilege in mysql.global_grants: {priv} (WITH_GRANT_OPTION={actual_dyn[priv]})"
            )
        elif actual_dyn[priv] != exp_dyn[priv]:
            errors.append(
                f"[root] dynamic privilege {priv} WITH_GRANT_OPTION mismatch: got {actual_dyn[priv]}, expected {exp_dyn[priv]}"
            )

    # Role assignments from root view (mysql.role_edges & mysql.default_roles must be completely empty)
    for line in root_role_edges.splitlines():
        if line.strip():
            errors.append(f"[root] unexpected role granted in mysql.role_edges: {line.strip()}")
    for line in root_default_roles.splitlines():
        if line.strip():
            errors.append(f"[root] unexpected default role in mysql.default_roles: {line.strip()}")

    errors.extend(
        _check_priv_view(
            "self",
            expected,
            self_user_privs,
            self_schema_privs,
            self_table_privs,
            self_col_privs,
        )
    )
    errors.extend(
        _check_priv_view(
            "root",
            expected,
            root_user_privs,
            root_schema_privs,
            root_table_privs,
            root_col_privs,
        )
    )
    if managed_users is not None:
        errors.extend(verify_managed_user_hosts(managed_users, root_mysql_users or "", expected_host=host))
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify exact effective privileges and zero roles for a managed MySQL account.")
    parser.add_argument("--role", required=True, choices=["migrator", "app", "backup", "monitor"])
    parser.add_argument("--user", required=True)
    parser.add_argument("--host", default="%")
    parser.add_argument("--db-name", required=True)
    parser.add_argument("--db-grant-pattern", default=None)
    parser.add_argument("--grants-file", type=Path, default=None)
    parser.add_argument("--apply-table-grants", default="true", choices=["true", "false"])
    parser.add_argument(
        "--managed-users",
        default=None,
        help="Comma-separated managed MySQL usernames to verify exclusive host and zero anonymous accounts via ROOT_MYSQL_USERS.",
    )
    args = parser.parse_args(argv)

    managed_list = (
        [u.strip() for u in args.managed_users.split(",") if u.strip()]
        if args.managed_users is not None
        else None
    )
    db_pat = args.db_grant_pattern if args.db_grant_pattern is not None else escape_db_grant_pattern(args.db_name)
    errors = verify_account_grants(
        role=args.role,
        user=args.user,
        host=args.host,
        db_name=args.db_name,
        db_grant_pattern=db_pat,
        grants_file=args.grants_file,
        apply_table_grants=(args.apply_table_grants == "true"),
        self_current_user=os.environ.get("SELF_CURRENT_USER", ""),
        self_user_privs=os.environ.get("SELF_USER_PRIVS", ""),
        self_schema_privs=os.environ.get("SELF_SCHEMA_PRIVS", ""),
        self_table_privs=os.environ.get("SELF_TABLE_PRIVS", ""),
        self_col_privs=os.environ.get("SELF_COL_PRIVS", ""),
        root_user_privs=os.environ.get("ROOT_USER_PRIVS", ""),
        root_schema_privs=os.environ.get("ROOT_SCHEMA_PRIVS", ""),
        root_table_privs=os.environ.get("ROOT_TABLE_PRIVS", ""),
        root_col_privs=os.environ.get("ROOT_COL_PRIVS", ""),
        root_global_grants=os.environ.get("ROOT_GLOBAL_GRANTS", ""),
        root_role_edges=os.environ.get("ROOT_ROLE_EDGES", ""),
        root_default_roles=os.environ.get("ROOT_DEFAULT_ROLES", ""),
        managed_users=managed_list,
        root_mysql_users=os.environ.get("ROOT_MYSQL_USERS", "") if managed_list is not None else None,
    )
    if errors:
        print(
            f"ERROR: Exact grant/role verification failed for role={args.role} account '{args.user}'@'{args.host}' on '{args.db_name}':",
            file=sys.stderr,
        )
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"OK: Verified exact grants, dynamic privileges, zero column grants, zero roles, and exact CURRENT_USER() for '{args.user}'@'{args.host}' (role={args.role})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
