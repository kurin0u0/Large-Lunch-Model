#!/usr/bin/env python3
"""Testable release directory and symlink lifecycle manager for deploy/staging.sh.

Enforces safety invariants for immutable staging releases (astra-R3-P1-5/P1-6, opus-R5-1,
astra-R4-P1-1/P1-2/P2-1/P2-2/P2-3/P3-4/P3-5):
  1. Pre-flight link check BEFORE rollout:
     - Fails if `.promotion-recovery-needed` exists (manual repair required).
     - `current` and `previous` must either not exist or be symlinks pointing to valid,
       normal `rel-*` directories inside `releases/` without `.failed-release`.
     - If stale `.deploy-in-progress` exists (e.g. after SIGKILL), prints WARNING, marks the
       interrupted candidate directory in-place if it is not `current`, deletes the marker,
       and continues so the new rollout replaces all services.
  2. Atomic promotion & commit-point reconciliation:
     - `promote_release` updates `previous` and `current` via POSIX rename(2) (`os.replace`).
       If updating `current` fails after updating `previous`, restores `previous` and re-reads
       both symlinks; if recovery fails or is incomplete, preserves both errors, writes
       `.promotion-recovery-needed` (protecting affected dirs from retention), and raises
       `PromotionRecoveryError` (CLI exit code 6).
     - `reconcile_promotion` checks actual post-failure symlink state: returns `"promoted"` if
       `current` already points to candidate; otherwise restores and re-verifies `current` and
       `previous` to pre-promotion targets and returns `"not_promoted"` (or raises
       `PromotionRecoveryError` if restoration fails).
  3. Failed candidate directory handling:
     - Pre-rollout failure: removes the candidate directory (only after confirming neither
       `current` nor `previous` points to it).
     - Post-rollout failure + rollback SUCCEEDED: renames candidate to `releases/failed-rel-*`,
       writes `.failed-release`, and prunes `failed-rel-*` to retain the latest 2.
     - Post-rollout failure + rollback FAILED or NO previous release: leaves candidate IN PLACE
       at its original `rel-*` path, writes `.failed-release`, and records `.last-unrecovered-failed`.
  4. Release-order prune protection & strict deletion:
     - Protects `current`, `previous`, any `.promotion-recovery-needed` directories, and EVERY
       in-place failed directory (`rel-*` with `.failed-release`) created later than `current`
       (or all of them when `current` is absent), because no newer successful rollout has
       recreated `web` yet.
     - Clears `.last-unrecovered-failed` ONLY when `promoted_release == current` AND `current`
       is strictly newer than the protected directory.
     - Reports actual `shutil.rmtree` errors and records removal ONLY after confirming the
       directory no longer exists.
  5. Shared `resolve_current_compose` for auxiliary scripts (`init-db-users.sh`, `backup-mysql.sh`,
     `health-monitor.sh`): validates `current` with the same rules whenever `current` exists,
     and falls back to legacy `staging/compose.staging.yaml` ONLY when `current` does not exist.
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
import time
from pathlib import Path
from typing import Callable

FAILED_MARKER = ".failed-release"
UNRECOVERED_POINTER = ".last-unrecovered-failed"
IN_PROGRESS_MARKER = ".deploy-in-progress"
PROMOTION_RECOVERY_MARKER = ".promotion-recovery-needed"
REQUIRED_FILES = (
    "compose.staging.yaml",
    "nginx.conf",
    "security-headers.conf",
    "cors-origins.conf",
    "images.env",
)
IMAGE_REF_RE = re.compile(r"^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$")
ENV_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
RELEASE_TS_RE = re.compile(r"^(?:failed-)?rel-(\d{8}T\d{6}Z)\.")


class ReleaseError(RuntimeError):
    """Raised when a release directory, link, or promotion invariant is violated."""


class PromotionRecoveryError(ReleaseError):
    """Raised when symlink recovery after a failed promotion is incomplete (manual repair required)."""


def _parse_images_env(path: Path) -> dict[str, str]:
    try:
        raw_bytes = path.read_bytes()
        text = raw_bytes.decode("utf-8")
    except OSError as exc:
        raise ReleaseError(f"Unreadable images.env in '{path.parent}': {exc.strerror}") from None
    except UnicodeDecodeError:
        raise ReleaseError(f"Non-UTF-8 images.env in '{path.parent}'") from None
    if "\x00" in text or "\r" in text:
        raise ReleaseError(f"Invalid control character in '{path}'")
    kv: dict[str, str] = {}
    for lineno, raw in enumerate(text.split("\n"), start=1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if raw[0] in (" ", "\t") or "=" not in raw:
            raise ReleaseError(f"Malformed line {lineno} in '{path}'")
        k, v = raw.split("=", 1)
        if not ENV_KEY_RE.match(k) or k in kv:
            raise ReleaseError(f"Invalid or duplicate key on line {lineno} in '{path}'")
        if v != v.strip() or any(ch in v for ch in ("'", '"', "$", "`", "\\")):
            raise ReleaseError(f"Disallowed syntax for '{k}' on line {lineno} in '{path}'")
        kv[k] = v
    return kv


def is_marked_failed(dir_path: Path) -> bool:
    return (dir_path / FAILED_MARKER).exists() or dir_path.name.startswith("failed-rel-")


def _release_order_key(dir_path: Path) -> tuple[int, str, int, str]:
    m = RELEASE_TS_RE.match(dir_path.name)
    mtime_ns = dir_path.stat().st_mtime_ns if dir_path.exists() else 0
    if m:
        return (1, m.group(1), mtime_ns, dir_path.name)
    return (0, "", mtime_ns, dir_path.name)


def _is_strictly_newer(candidate: Path, baseline: Path) -> bool:
    if candidate.resolve() == baseline.resolve():
        return False
    return _release_order_key(candidate) > _release_order_key(baseline)


def _readlink_or_none(link_path: Path) -> str | None:
    if not os.path.lexists(link_path):
        return None
    if link_path.is_symlink():
        return os.readlink(link_path)
    return f"<non-symlink:{link_path}>"


def _write_json_atomic(path: Path, payload: dict, mode: int = 0o600) -> None:
    tmp_path = path.parent / f".{path.name}.tmp.{secrets.token_hex(4)}"
    tmp_path.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    os.chmod(tmp_path, mode)
    os.replace(tmp_path, path)


def _write_promotion_recovery_marker(staging_dir: Path, *, reason: str, protected_dirs: list[str]) -> None:
    payload = {
        "status": "promotion_recovery_needed",
        "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reason": reason,
        "protected_dirs": sorted(set(d for d in protected_dirs if d)),
    }
    _write_json_atomic(staging_dir / PROMOTION_RECOVERY_MARKER, payload)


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


def resolve_current_compose(staging_dir: Path) -> Path:
    """Resolve active compose.staging.yaml using strict `current` validation.

    Falls back to legacy `staging/compose.staging.yaml` ONLY when `current` does not exist at all.
    If `current` exists but is invalid, broken, non-symlink, outside `releases/`, `failed-rel-*`,
    or contains `.failed-release`, raises `ReleaseError`.
    """
    current_link = staging_dir / "current"
    if not os.path.lexists(current_link):
        return staging_dir / "compose.staging.yaml"
    resolved = _validate_link_slot(staging_dir, "current")
    assert resolved is not None
    return resolved / "compose.staging.yaml"


def mark_deploy_in_progress(
    staging_dir: Path,
    candidate_dir: Path,
    prev_release_dir: Path | None = None,
) -> Path:
    releases_root = (staging_dir / "releases").resolve()
    cand_resolved = candidate_dir.resolve()
    if cand_resolved.parent != releases_root or not cand_resolved.name.startswith("rel-"):
        raise ReleaseError(f"Invalid in-progress candidate directory '{cand_resolved}'")
    prev_name = prev_release_dir.resolve().name if prev_release_dir is not None else None
    now = time.time()
    payload = {
        "candidate": cand_resolved.name,
        "previous": prev_name,
        "started_at": datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "started_epoch": int(now),
    }
    marker_path = staging_dir / IN_PROGRESS_MARKER
    _write_json_atomic(marker_path, payload)
    return marker_path


def clear_deploy_in_progress(staging_dir: Path) -> None:
    marker_path = staging_dir / IN_PROGRESS_MARKER
    if marker_path.exists():
        marker_path.unlink()


def preflight_check_links(staging_dir: Path) -> Path | None:
    """Validate `current` and `previous`, check recovery markers, and clean up stale `.deploy-in-progress`."""
    recovery_marker = staging_dir / PROMOTION_RECOVERY_MARKER
    if recovery_marker.exists():
        raise PromotionRecoveryError(
            f"Refusing deploy while '{recovery_marker}' exists from a previous incomplete promotion recovery; "
            "inspect symlinks and remove marker after manual repair."
        )

    current_target = _validate_link_slot(staging_dir, "current")
    _validate_link_slot(staging_dir, "previous")
    if current_target is None:
        if (staging_dir / "last-good").exists() or (staging_dir / "last-good-config").exists():
            raise ReleaseError(
                "Legacy release record (last-good / last-good-config) detected without atomic 'current' release symlink"
            )

    in_prog = staging_dir / IN_PROGRESS_MARKER
    if in_prog.exists():
        cand_name = ""
        started_at = "unknown"
        try:
            doc = json.loads(in_prog.read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                cand_name = str(doc.get("candidate") or "")
                started_at = str(doc.get("started_at") or "unknown")
        except Exception:
            pass
        print(
            f"WARNING: Found stale {IN_PROGRESS_MARKER} marker (candidate={cand_name or 'unknown'}, started_at={started_at}); "
            "a previous rollout may have been killed mid-flight. Continuing because the new rollout will replace all services.",
            file=sys.stderr,
        )
        if cand_name and cand_name.startswith("rel-") and "/" not in cand_name and ".." not in cand_name:
            cand_path = (staging_dir / "releases" / cand_name)
            if cand_path.is_dir():
                cand_resolved = cand_path.resolve()
                releases_root = (staging_dir / "releases").resolve()
                is_current = current_target is not None and cand_resolved == current_target.resolve()
                if cand_resolved.parent == releases_root and not is_current:
                    handle_failed_candidate(
                        staging_dir,
                        cand_resolved,
                        rollout_started=True,
                        rollback_succeeded=False,
                    )
        in_prog.unlink()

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
    restore_symlink_fn: Callable[[str, Path], None] | None = None,
) -> None:
    """Atomically promote candidate_dir to `current` (and prev_release_dir to `previous`).

    On any error switching `current` after updating `previous`, restores `previous` and re-reads
    both symlinks to verify exact recovery. If recovery fails or is incomplete, preserves both
    exceptions, writes `.promotion-recovery-needed`, and raises `PromotionRecoveryError`.
    """
    do_symlink = symlink_fn or atomic_symlink
    do_restore_symlink = restore_symlink_fn or atomic_symlink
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

    prior_current_target = _readlink_or_none(current_link)
    prior_prev_target = _readlink_or_none(previous_link)
    prev_updated = False

    if prev_release_dir is not None:
        prev_resolved = prev_release_dir.resolve()
        if prev_resolved != cand_resolved:
            validate_release_dir(prev_resolved)
            do_symlink(f"releases/{prev_resolved.name}", previous_link)
            prev_updated = True

    try:
        do_symlink(f"releases/{cand_resolved.name}", current_link)
    except Exception as primary_exc:
        recovery_errors: list[str] = []
        if prev_updated:
            try:
                if prior_prev_target is not None:
                    do_restore_symlink(prior_prev_target, previous_link)
                elif previous_link.is_symlink():
                    previous_link.unlink()
            except Exception as restore_exc:
                recovery_errors.append(f"restore previous failed: {restore_exc}")

        actual_current = _readlink_or_none(current_link)
        actual_previous = _readlink_or_none(previous_link)
        if actual_current != prior_current_target:
            recovery_errors.append(
                f"current mismatch after recovery (expected={prior_current_target!r}, actual={actual_current!r})"
            )
        if actual_previous != prior_prev_target:
            recovery_errors.append(
                f"previous mismatch after recovery (expected={prior_prev_target!r}, actual={actual_previous!r})"
            )

        if recovery_errors:
            protected_names = [cand_resolved.name]
            for target in (prior_current_target, prior_prev_target, actual_current, actual_previous):
                if target and target.startswith("releases/"):
                    protected_names.append(target.split("/", 1)[1])
            _write_promotion_recovery_marker(
                staging_dir,
                reason=f"primary={primary_exc}; recovery={'; '.join(recovery_errors)}",
                protected_dirs=protected_names,
            )
            raise PromotionRecoveryError(
                f"Promotion failed ({primary_exc}) AND symlink recovery incomplete ({'; '.join(recovery_errors)}). "
                f"Manual repair required; affected directories protected via {PROMOTION_RECOVERY_MARKER}."
            ) from primary_exc
        raise


def reconcile_promotion(
    staging_dir: Path,
    candidate_dir: Path,
    prev_release_dir: Path | None = None,
    prior_previous_target: str | None = None,
    *,
    symlink_fn: Callable[[str, Path], None] | None = None,
) -> str:
    """Reconcile actual symlink state after a `promote` invocation returned non-zero.

    Returns:
      - `"promoted"` if `current` already points to `candidate_dir` (commit point passed).
      - `"not_promoted"` after restoring and re-verifying `current` and `previous`.
    Raises `PromotionRecoveryError` if restoration or verification fails.
    """
    do_symlink = symlink_fn or atomic_symlink
    cand_resolved = candidate_dir.resolve()
    releases_root = (staging_dir / "releases").resolve()
    if cand_resolved.parent != releases_root:
        raise ReleaseError(f"Candidate '{cand_resolved}' is not directly inside '{releases_root}'")

    current_link = staging_dir / "current"
    previous_link = staging_dir / "previous"

    if current_link.is_symlink() and current_link.exists():
        if current_link.resolve() == cand_resolved:
            validate_release_dir(cand_resolved)
            return "promoted"

    expected_current = f"releases/{prev_release_dir.resolve().name}" if prev_release_dir is not None else None
    expected_previous = prior_previous_target if prior_previous_target else None
    recovery_errors: list[str] = []

    try:
        if expected_current is not None:
            do_symlink(expected_current, current_link)
        elif current_link.is_symlink():
            current_link.unlink()
    except Exception as exc:
        recovery_errors.append(f"restore current failed: {exc}")

    try:
        if expected_previous is not None:
            do_symlink(expected_previous, previous_link)
        elif previous_link.is_symlink():
            previous_link.unlink()
    except Exception as exc:
        recovery_errors.append(f"restore previous failed: {exc}")

    actual_current = _readlink_or_none(current_link)
    actual_previous = _readlink_or_none(previous_link)
    if actual_current != expected_current:
        recovery_errors.append(
            f"current verification failed (expected={expected_current!r}, actual={actual_current!r})"
        )
    if actual_previous != expected_previous:
        recovery_errors.append(
            f"previous verification failed (expected={expected_previous!r}, actual={actual_previous!r})"
        )

    if recovery_errors:
        protected_names = [cand_resolved.name]
        for target in (expected_current, expected_previous, actual_current, actual_previous):
            if target and target.startswith("releases/"):
                protected_names.append(target.split("/", 1)[1])
        _write_promotion_recovery_marker(
            staging_dir,
            reason="; ".join(recovery_errors),
            protected_dirs=protected_names,
        )
        raise PromotionRecoveryError(
            f"Symlink reconciliation failed ({'; '.join(recovery_errors)}). "
            f"Manual repair required; affected directories protected via {PROMOTION_RECOVERY_MARKER}."
        )

    return "not_promoted"


def _write_failed_marker(dir_path: Path, status: str) -> None:
    payload = {
        "status": status,
        "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _write_json_atomic(dir_path / FAILED_MARKER, payload)


def _protected_paths(staging_dir: Path) -> set[Path]:
    protected: set[Path] = set()
    releases_dir = staging_dir / "releases"
    current_resolved: Path | None = None
    for link_name in ("current", "previous"):
        link_path = staging_dir / link_name
        if os.path.lexists(link_path) and link_path.exists():
            res = link_path.resolve()
            protected.add(res)
            if link_name == "current":
                current_resolved = res

    unrec_file = staging_dir / UNRECOVERED_POINTER
    if unrec_file.is_file():
        name = unrec_file.read_text(encoding="utf-8").strip()
        if name:
            cand = releases_dir / name
            if cand.exists():
                protected.add(cand.resolve())

    rec_file = staging_dir / PROMOTION_RECOVERY_MARKER
    if rec_file.is_file():
        try:
            doc = json.loads(rec_file.read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                for name in doc.get("protected_dirs") or []:
                    if isinstance(name, str) and name:
                        cand = releases_dir / name
                        if cand.exists():
                            protected.add(cand.resolve())
        except Exception:
            pass

    # Protect EVERY in-place failed dir (`rel-*` with `.failed-release`) created later than `current`
    # (or all of them if `current` is absent), because no newer successful rollout has recreated web yet.
    if releases_dir.is_dir():
        for d in releases_dir.iterdir():
            if d.is_dir() and d.name.startswith("rel-") and (d / FAILED_MARKER).exists():
                if current_resolved is None or _is_strictly_newer(d, current_resolved):
                    protected.add(d.resolve())

    return protected


def _remove_dir_verified(dir_path: Path, rmtree_fn: Callable[[Path], None] = shutil.rmtree) -> str | None:
    """Remove dir_path without ignoring errors; return error string on failure or None on verified removal."""
    try:
        rmtree_fn(dir_path)
    except Exception as exc:
        return f"failed to remove '{dir_path.name}': {exc}"
    if dir_path.exists():
        return f"directory '{dir_path.name}' still exists after removal"
    return None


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
        err = _remove_dir_verified(cand_resolved)
        if err:
            raise ReleaseError(err)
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


def _prune_renamed_failed_only(
    staging_dir: Path,
    keep_failed: int = 2,
    *,
    rmtree_fn: Callable[[Path], None] = shutil.rmtree,
) -> list[str]:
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
    remove_errors: list[str] = []
    for d in renamed_failed[keep_failed:]:
        if d.resolve() not in protected:
            err = _remove_dir_verified(d, rmtree_fn=rmtree_fn)
            if err:
                remove_errors.append(err)
            else:
                removed.append(d.name)
    if remove_errors:
        raise ReleaseError("Prune deletion error(s): " + "; ".join(remove_errors))
    return removed


def prune_releases(
    staging_dir: Path,
    *,
    promoted_release: Path | None = None,
    keep_healthy: int = 3,
    keep_failed: int = 2,
    rmtree_fn: Callable[[Path], None] = shutil.rmtree,
) -> dict[str, list[str]]:
    releases_dir = staging_dir / "releases"
    if not releases_dir.is_dir():
        return {"removed_healthy": [], "removed_failed": []}

    current_link = staging_dir / "current"
    current_resolved = current_link.resolve() if (os.path.lexists(current_link) and current_link.exists()) else None

    # Clear the unrecovered-failure guard ONLY when `promoted_release` equals `current` AND
    # `current` is strictly newer than the protected unrecovered directory (or that dir is absent).
    if promoted_release is not None and current_resolved is not None and promoted_release.resolve() == current_resolved:
        unrec_file = staging_dir / UNRECOVERED_POINTER
        if unrec_file.is_file():
            unrec_name = unrec_file.read_text(encoding="utf-8").strip()
            unrec_dir = releases_dir / unrec_name if unrec_name else None
            if unrec_dir is None or not unrec_dir.exists() or _is_strictly_newer(current_resolved, unrec_dir):
                unrec_file.unlink()

    protected = _protected_paths(staging_dir)
    if promoted_release is not None and promoted_release.exists():
        protected.add(promoted_release.resolve())

    all_dirs = [d for d in releases_dir.iterdir() if d.is_dir()]
    healthy_dirs = sorted(
        [d for d in all_dirs if d.name.startswith("rel-") and not (d / FAILED_MARKER).exists()],
        key=_release_order_key,
        reverse=True,
    )
    failed_dirs = sorted(
        [
            d
            for d in all_dirs
            if d.name.startswith("failed-rel-") or (d.name.startswith("rel-") and (d / FAILED_MARKER).exists())
        ],
        key=_release_order_key,
        reverse=True,
    )

    removed_healthy: list[str] = []
    removed_failed: list[str] = []
    remove_errors: list[str] = []

    for d in healthy_dirs[keep_healthy:]:
        if d.resolve() not in protected:
            err = _remove_dir_verified(d, rmtree_fn=rmtree_fn)
            if err:
                remove_errors.append(err)
            else:
                removed_healthy.append(d.name)

    for d in failed_dirs[keep_failed:]:
        if d.resolve() not in protected:
            err = _remove_dir_verified(d, rmtree_fn=rmtree_fn)
            if err:
                remove_errors.append(err)
            else:
                removed_failed.append(d.name)

    if remove_errors:
        raise ReleaseError("Prune deletion error(s): " + "; ".join(remove_errors))

    return {"removed_healthy": removed_healthy, "removed_failed": removed_failed}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage immutable staging release directories and symlinks.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate")
    p_val.add_argument("release_dir", type=Path)

    p_pre = sub.add_parser("preflight")
    p_pre.add_argument("--staging-dir", required=True, type=Path)

    p_res = sub.add_parser("resolve-compose")
    p_res.add_argument("--staging-dir", required=True, type=Path)

    p_mip = sub.add_parser("mark-in-progress")
    p_mip.add_argument("--staging-dir", required=True, type=Path)
    p_mip.add_argument("--candidate-dir", required=True, type=Path)
    p_mip.add_argument("--prev-release-dir", type=Path, default=None)

    p_cip = sub.add_parser("clear-in-progress")
    p_cip.add_argument("--staging-dir", required=True, type=Path)

    p_prom = sub.add_parser("promote")
    p_prom.add_argument("--staging-dir", required=True, type=Path)
    p_prom.add_argument("--candidate-dir", required=True, type=Path)
    p_prom.add_argument("--prev-release-dir", type=Path, default=None)

    p_rec = sub.add_parser("reconcile-promotion")
    p_rec.add_argument("--staging-dir", required=True, type=Path)
    p_rec.add_argument("--candidate-dir", required=True, type=Path)
    p_rec.add_argument("--prev-release-dir", type=Path, default=None)
    p_rec.add_argument("--prior-previous-target", default="")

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
        if args.cmd == "resolve-compose":
            print(str(resolve_current_compose(args.staging_dir)))
            return 0
        if args.cmd == "mark-in-progress":
            mark_deploy_in_progress(args.staging_dir, args.candidate_dir, args.prev_release_dir)
            return 0
        if args.cmd == "clear-in-progress":
            clear_deploy_in_progress(args.staging_dir)
            return 0
        if args.cmd == "promote":
            promote_release(args.staging_dir, args.candidate_dir, args.prev_release_dir)
            return 0
        if args.cmd == "reconcile-promotion":
            state = reconcile_promotion(
                args.staging_dir,
                args.candidate_dir,
                args.prev_release_dir,
                args.prior_previous_target or None,
            )
            print(state)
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
    except PromotionRecoveryError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 6
    except (ReleaseError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 5
    return 2


if __name__ == "__main__":
    sys.exit(main())
