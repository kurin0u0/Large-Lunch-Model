#!/usr/bin/env python3
"""Testable release directory and symlink lifecycle manager for deploy/staging.sh.

Enforces safety invariants for immutable staging releases (astra-R3-P1-5, astra-R3-P1-6, opus-R5-1):
  1. Pre-flight link check BEFORE rollout: `current` and `previous` must either not exist at all
     or be symlinks pointing to valid, normal `rel-*` directories inside `releases/` without a
     `.failed-release` marker. Any non-symlink directory/file or corrupt/failed target aborts
     before touching any release state.
  2. Atomic promotion: updates `previous` and `current` via POSIX rename(2) (`os.replace`). If
     updating `current` fails after updating `previous`, restores `previous` to its prior state
     and raises an error so `deploy/staging.sh` enters the unified rollback path.
  3. Failed candidate directory handling:
     - Pre-rollout failure: removes the candidate directory (only after confirming neither
       `current` nor `previous` points to it).
     - Post-rollout failure + rollback SUCCEEDED (containers are back on `previous`): renames
       the candidate directory to `releases/failed-rel-*`, writes `.failed-release`, and prunes
       `failed-rel-*` to retain the latest 2.
     - Post-rollout failure + rollback FAILED or NO previous release (containers may still mount
       the candidate directory): leaves the candidate directory IN PLACE at its original `rel-*`
       path, writes `.failed-release` inside it, and records it in `.last-unrecovered-failed` so
       no cleanup can move or delete it while containers may still mount it.
  4. `validate_release_dir` rejects `failed-rel-*`, non-`rel-*`, any directory containing
     `.failed-release`, incomplete configs, or malformed `images.env`.
  5. Pruning never deletes or moves `current`, `previous`, or any unrecovered failed candidate
     directory that has not been superseded by a newer successful promotion.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import secrets
import shutil
import sys
from pathlib import Path
from typing import Callable

FAILED_MARKER = ".failed-release"
UNRECOVERED_POINTER = ".last-unrecovered-failed"
REQUIRED_FILES = (
    "compose.staging.yaml",
    "nginx.conf",
    "security-headers.conf",
    "cors-origins.conf",
    "images.env",
)
IMAGE_REF_RE = re.compile(r"^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$")
ENV_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


class ReleaseError(RuntimeError):
    """Raised when a release directory, link, or promotion invariant is violated."""


def _parse_images_env(path: Path) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ReleaseError(f"Unreadable images.env in '{path.parent}': {exc.strerror}") from None
    if "\x00" in text or "\r" in text:
        raise ReleaseError(f"Invalid control character in '{path}'")
    kv: dict[str, str] = {}
    for lineno, raw in enumerate(text.splitlines(), start=1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if raw[0] in (" ", "\t") or "=" not in raw:
            raise ReleaseError(f"Malformed line {lineno} in '{path}'")
        k, v = raw.split("=", 1)
        if not ENV_KEY_RE.match(k) or k in kv:
            raise ReleaseError(f"Invalid or duplicate key on line {lineno} in '{path}'")
        if v != v.strip() or any(ch in v for ch in ("'", '"', "$", "`")):
            raise ReleaseError(f"Disallowed syntax for '{k}' on line {lineno} in '{path}'")
        kv[k] = v
    return kv


def is_marked_failed(dir_path: Path) -> bool:
    return (dir_path / FAILED_MARKER).exists() or dir_path.name.startswith("failed-rel-")


def validate_release_dir(dir_path: Path) -> dict[str, str]:
    if not dir_path.is_dir():
        raise ReleaseError(f"Release directory missing: '{dir_path}'")
    base = dir_path.name
    if base.startswith("failed-rel-") or not base.startswith("rel-"):
        raise ReleaseError(f"Refusing failed or non-release directory '{dir_path}' (expected rel-*)")
    if (dir_path / FAILED_MARKER).exists():
        raise ReleaseError(f"Refusing failed release directory '{dir_path}' (contains {FAILED_MARKER})")
    for fname in REQUIRED_FILES:
        fpath = dir_path / fname
        if not fpath.is_file() or fpath.stat().st_size == 0:
            raise ReleaseError(f"Incomplete release directory '{dir_path}' (missing or empty {fname})")
    kv = _parse_images_env(dir_path / "images.env")
    refs: dict[str, str] = {}
    for key in ("API_IMAGE", "AI_IMAGE", "WEB_IMAGE"):
        ref = kv.get(key, "")
        if not IMAGE_REF_RE.match(ref):
            raise ReleaseError(f"Invalid or missing {key} digest in '{dir_path / 'images.env'}'")
        refs[key] = ref
    return refs


def _validate_link_slot(staging_dir: Path, link_name: str) -> Path | None:
    link_path = staging_dir / link_name
    if not os.path.lexists(link_path):
        return None
    if not link_path.is_symlink():
        raise ReleaseError(
            f"Refusing non-symlink '{link_path}' (expected absent or symlink to a valid releases/rel-* directory)"
        )
    if not link_path.exists():
        raise ReleaseError(f"Broken symlink '{link_path}' -> '{os.readlink(link_path)}'")
    resolved = link_path.resolve()
    releases_root = (staging_dir / "releases").resolve()
    try:
        resolved.relative_to(releases_root)
    except ValueError:
        raise ReleaseError(
            f"Symlink '{link_path}' points outside '{releases_root}': '{resolved}'"
        ) from None
    if resolved.parent != releases_root:
        raise ReleaseError(
            f"Symlink '{link_path}' must point directly to a child directory under '{releases_root}': '{resolved}'"
        )
    validate_release_dir(resolved)
    return resolved


def preflight_check_links(staging_dir: Path) -> Path | None:
    """Validate both `current` and `previous` BEFORE touching anything. Returns resolved current dir or None."""
    current_target = _validate_link_slot(staging_dir, "current")
    _validate_link_slot(staging_dir, "previous")
    if current_target is None:
        if (staging_dir / "last-good").exists() or (staging_dir / "last-good-config").exists():
            raise ReleaseError(
                "Legacy release record (last-good / last-good-config) detected without atomic 'current' release symlink"
            )
    return current_target


def atomic_symlink(target: str, link_path: Path) -> None:
    if os.path.lexists(link_path) and not link_path.is_symlink():
        raise ReleaseError(f"Refusing to replace non-symlink path '{link_path}'")
    parent = link_path.parent
    tmp_link = parent / f".{link_path.name}.tmp.{secrets.token_hex(6)}"
    os.symlink(target, tmp_link)
    try:
        os.replace(tmp_link, link_path)
    except Exception:
        if os.path.lexists(tmp_link):
            os.unlink(tmp_link)
        raise


def promote_release(
    staging_dir: Path,
    candidate_dir: Path,
    prev_release_dir: Path | None = None,
    *,
    symlink_fn: Callable[[str, Path], None] | None = None,
) -> None:
    """Atomically promote candidate_dir to `current` (and prev_release_dir to `previous`).

    On any error during symlink switching, restores `previous` if it was already updated and re-raises
    so the caller enters the rollback path.
    """
    do_symlink = symlink_fn or atomic_symlink
    cand_resolved = candidate_dir.resolve()
    releases_root = (staging_dir / "releases").resolve()
    if cand_resolved.parent != releases_root:
        raise ReleaseError(f"Candidate '{cand_resolved}' is not directly inside '{releases_root}'")
    validate_release_dir(cand_resolved)

    current_link = staging_dir / "current"
    previous_link = staging_dir / "previous"
    if os.path.lexists(current_link) and not current_link.is_symlink():
        raise ReleaseError(f"Cannot promote: '{current_link}' is not a symlink")
    if os.path.lexists(previous_link) and not previous_link.is_symlink():
        raise ReleaseError(f"Cannot promote: '{previous_link}' is not a symlink")

    prior_prev_target: str | None = os.readlink(previous_link) if previous_link.is_symlink() else None
    prev_updated = False

    if prev_release_dir is not None:
        prev_resolved = prev_release_dir.resolve()
        if prev_resolved != cand_resolved:
            validate_release_dir(prev_resolved)
            do_symlink(f"releases/{prev_resolved.name}", previous_link)
            prev_updated = True

    try:
        do_symlink(f"releases/{cand_resolved.name}", current_link)
    except Exception:
        if prev_updated:
            try:
                if prior_prev_target is not None:
                    atomic_symlink(prior_prev_target, previous_link)
                elif previous_link.is_symlink():
                    previous_link.unlink()
            except Exception:
                pass
        raise


def _write_failed_marker(dir_path: Path, status: str) -> None:
    marker_path = dir_path / FAILED_MARKER
    payload = {
        "status": status,
        "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    tmp_path = dir_path / f".failed-marker.tmp.{secrets.token_hex(4)}"
    tmp_path.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, marker_path)


def _protected_paths(staging_dir: Path) -> set[Path]:
    protected: set[Path] = set()
    releases_dir = staging_dir / "releases"
    for link_name in ("current", "previous"):
        link_path = staging_dir / link_name
        if os.path.lexists(link_path) and link_path.exists():
            protected.add(link_path.resolve())
    unrec_file = staging_dir / UNRECOVERED_POINTER
    if unrec_file.is_file():
        name = unrec_file.read_text(encoding="utf-8").strip()
        if name:
            cand = releases_dir / name
            if cand.exists():
                protected.add(cand.resolve())
    return protected


def handle_failed_candidate(
    staging_dir: Path,
    candidate_dir: Path,
    *,
    rollout_started: bool,
    rollback_succeeded: bool,
) -> dict[str, str]:
    releases_root = (staging_dir / "releases").resolve()
    cand_resolved = candidate_dir.resolve()
    if cand_resolved.parent != releases_root or not cand_resolved.name.startswith("rel-"):
        raise ReleaseError(
            f"Refusing failed-candidate path '{cand_resolved}' (must be a direct 'rel-*' child of '{releases_root}')"
        )

    if not candidate_dir.exists():
        return {"action": "absent", "path": str(cand_resolved)}

    protected = _protected_paths(staging_dir)
    if cand_resolved in protected:
        return {"action": "protected_untouched", "path": str(cand_resolved)}

    if not rollout_started:
        shutil.rmtree(cand_resolved)
        return {"action": "removed", "path": str(cand_resolved)}

    if rollback_succeeded:
        failed_dir = releases_root / f"failed-{cand_resolved.name}"
        os.rename(cand_resolved, failed_dir)
        _write_failed_marker(failed_dir, "rolled_back")
        _prune_renamed_failed_only(staging_dir)
        return {"action": "renamed", "path": str(failed_dir)}

    # Rollback failed or no previous release existed: running containers may still bind-mount
    # files under cand_resolved. NEVER rename or delete it; mark it in place instead.
    _write_failed_marker(cand_resolved, "unrecovered_failure")
    unrec_tmp = staging_dir / f".unrecovered.tmp.{secrets.token_hex(4)}"
    unrec_tmp.write_text(cand_resolved.name + "\n", encoding="utf-8")
    os.chmod(unrec_tmp, 0o600)
    os.replace(unrec_tmp, staging_dir / UNRECOVERED_POINTER)
    return {"action": "marked_in_place", "path": str(cand_resolved)}


def _prune_renamed_failed_only(staging_dir: Path, keep_failed: int = 2) -> list[str]:
    releases_dir = staging_dir / "releases"
    if not releases_dir.is_dir():
        return []
    protected = _protected_paths(staging_dir)
    renamed_failed = sorted(
        [d for d in releases_dir.iterdir() if d.is_dir() and d.name.startswith("failed-rel-")],
        key=lambda d: d.name,
        reverse=True,
    )
    removed: list[str] = []
    for d in renamed_failed[keep_failed:]:
        if d.resolve() not in protected:
            shutil.rmtree(d, ignore_errors=True)
            removed.append(d.name)
    return removed


def prune_releases(
    staging_dir: Path,
    *,
    promoted_release: Path | None = None,
    keep_healthy: int = 3,
    keep_failed: int = 2,
) -> dict[str, list[str]]:
    releases_dir = staging_dir / "releases"
    if not releases_dir.is_dir():
        return {"removed_healthy": [], "removed_failed": []}

    current_link = staging_dir / "current"
    current_resolved = current_link.resolve() if (os.path.lexists(current_link) and current_link.exists()) else None

    # Clear the unrecovered-failure guard ONLY when a newer successful promotion is verified as `current`
    # (meaning rollout ran `up -d --force-recreate web` against the new release).
    if promoted_release is not None and current_resolved is not None and promoted_release.resolve() == current_resolved:
        unrec_file = staging_dir / UNRECOVERED_POINTER
        if unrec_file.exists():
            unrec_file.unlink()

    protected = _protected_paths(staging_dir)
    if promoted_release is not None and promoted_release.exists():
        protected.add(promoted_release.resolve())

    # If no healthy `current` exists at all, protect ALL in-place marked-failed dirs so we never delete a mounted dir.
    all_dirs = [d for d in releases_dir.iterdir() if d.is_dir()]
    if current_resolved is None:
        for d in all_dirs:
            if d.name.startswith("rel-") and (d / FAILED_MARKER).exists():
                protected.add(d.resolve())

    healthy_dirs = sorted(
        [d for d in all_dirs if d.name.startswith("rel-") and not (d / FAILED_MARKER).exists()],
        key=lambda d: d.name,
        reverse=True,
    )
    failed_dirs = sorted(
        [
            d
            for d in all_dirs
            if d.name.startswith("failed-rel-") or (d.name.startswith("rel-") and (d / FAILED_MARKER).exists())
        ],
        key=lambda d: (d.stat().st_mtime, d.name),
        reverse=True,
    )

    removed_healthy: list[str] = []
    for d in healthy_dirs[keep_healthy:]:
        if d.resolve() not in protected:
            shutil.rmtree(d, ignore_errors=True)
            removed_healthy.append(d.name)

    removed_failed: list[str] = []
    for d in failed_dirs[keep_failed:]:
        if d.resolve() not in protected:
            shutil.rmtree(d, ignore_errors=True)
            removed_failed.append(d.name)

    return {"removed_healthy": removed_healthy, "removed_failed": removed_failed}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage immutable staging release directories and symlinks.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate")
    p_val.add_argument("release_dir", type=Path)

    p_pre = sub.add_parser("preflight")
    p_pre.add_argument("--staging-dir", required=True, type=Path)

    p_prom = sub.add_parser("promote")
    p_prom.add_argument("--staging-dir", required=True, type=Path)
    p_prom.add_argument("--candidate-dir", required=True, type=Path)
    p_prom.add_argument("--prev-release-dir", type=Path, default=None)

    p_fail = sub.add_parser("handle-failure")
    p_fail.add_argument("--staging-dir", required=True, type=Path)
    p_fail.add_argument("--candidate-dir", required=True, type=Path)
    p_fail.add_argument("--rollout-started", required=True, choices=["true", "false"])
    p_fail.add_argument("--rollback-succeeded", required=True, choices=["true", "false"])

    p_prune = sub.add_parser("prune")
    p_prune.add_argument("--staging-dir", required=True, type=Path)
    p_prune.add_argument("--promoted-release", type=Path, default=None)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "validate":
            validate_release_dir(args.release_dir)
            return 0
        if args.cmd == "preflight":
            cur = preflight_check_links(args.staging_dir)
            if cur is not None:
                print(str(cur))
            return 0
        if args.cmd == "promote":
            promote_release(args.staging_dir, args.candidate_dir, args.prev_release_dir)
            return 0
        if args.cmd == "handle-failure":
            res = handle_failed_candidate(
                args.staging_dir,
                args.candidate_dir,
                rollout_started=(args.rollout_started == "true"),
                rollback_succeeded=(args.rollback_succeeded == "true"),
            )
            if res["action"] == "renamed":
                print(
                    f"NOTICE: Rollback succeeded; renamed failed candidate to '{res['path']}' (retaining latest 2 failed-rel-*).",
                    file=sys.stderr,
                )
            elif res["action"] == "marked_in_place":
                print(
                    f"NOTICE: Kept unrecovered failed candidate in place at '{res['path']}' with {FAILED_MARKER} marker so running container mounts remain valid.",
                    file=sys.stderr,
                )
            return 0
        if args.cmd == "prune":
            prune_releases(args.staging_dir, promoted_release=args.promoted_release)
            return 0
    except ReleaseError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 5
    return 2


if __name__ == "__main__":
    sys.exit(main())
