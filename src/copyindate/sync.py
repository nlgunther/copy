"""--sync: make each target folder exactly equal its source, within the folder rules.

Two steps, so the person can confirm in between:
    plan_sync   walks a folder pair and lists copies, newer target files and deletions
    apply_sync  carries out a plan; deletions go to the Recycle Bin

Left untouched on the target: excluded folders and everything under them, the
subfolders of shallow folders (they are not managed), and target files whose
source counterpart is skipped by a rule or the date window (the source has them).

Example:
    plan = plan_sync(r"D:\\Downloads", r"C:\\Users\\nlgun\\Downloads", parts, tolerance=2)
    apply_sync(plan, parts, times, overwrite_newer=False, dry_run=False)
"""
import ctypes
import os
import shutil
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from loguru import logger

from .interfaces import Components, CopyDecision, MirrorReport, RunTimes

DELETED_FOLDER = "_copyindate_deleted"   # Recycle Bin stand-in on removable drives
SKIPPED_BY_RULE = {CopyDecision.SKIP_RULE, CopyDecision.SKIP_TOO_OLD, CopyDecision.SKIP_TOO_NEW,
                   CopyDecision.SKIP_FUTURE, CopyDecision.SKIP_MISSING_SOURCE}


@dataclass
class SyncPlan:
    source_root: str
    target_root: str
    copies: list[tuple[str, str]] = field(default_factory=list)           # target missing, older or different
    newer_in_target: list[tuple[str, str]] = field(default_factory=list)  # target newer: overwrite only if confirmed
    deletions: list[str] = field(default_factory=list)                    # target files with no source counterpart
    skipped: Counter = field(default_factory=Counter)


def plan_sync(source_root: str, target_root: str, parts: Components, tolerance: float,
              include_file: Callable[[str], bool] | None = None, top_level_only: bool = False) -> SyncPlan:
    """List what --sync would do for one folder pair. Reads only."""
    plan = SyncPlan(str(source_root), str(target_root))
    for root, dirs, files in os.walk(source_root):
        all_dirs = set(dirs)
        dirs[:] = [] if top_level_only else parts.dir_rules.prune(root, dirs)
        rel = os.path.relpath(root, source_root)
        target_dir = plan.target_root if rel == os.curdir else os.path.join(plan.target_root, rel)
        files = [f for f in files if include_file is None or include_file(f)]
        for name in files:
            _plan_file(plan, os.path.join(root, name), os.path.join(target_dir, name), parts, tolerance)
        if os.path.isdir(target_dir):
            _plan_deletions(plan, root, target_dir, set(files) | all_dirs, parts, include_file, top_level_only)
    logger.info("Sync plan {} -> {}: {} to copy, {} newer in target, {} to delete", plan.source_root,
                plan.target_root, len(plan.copies), len(plan.newer_in_target), len(plan.deletions))
    return plan


def _plan_file(plan: SyncPlan, source: str, target: str, parts: Components, tolerance: float) -> None:
    decision = parts.decider.decide(source, target)
    if decision in SKIPPED_BY_RULE:
        plan.skipped[decision.name] += 1
    elif not os.path.isfile(target):
        plan.copies.append((source, target))
    else:
        source_stat, target_stat = os.stat(source), os.stat(target)
        same_time = abs(source_stat.st_mtime - target_stat.st_mtime) <= tolerance
        if same_time and source_stat.st_size == target_stat.st_size:
            plan.skipped["EQUAL"] += 1
        elif target_stat.st_mtime > source_stat.st_mtime + tolerance:
            plan.newer_in_target.append((source, target))
        else:
            plan.copies.append((source, target))


def _plan_deletions(plan: SyncPlan, source_dir: str, target_dir: str, source_names: set[str],
                    parts: Components, include_file, top_level_only: bool) -> None:
    for entry in os.scandir(target_dir):
        if entry.name in source_names:
            continue
        if entry.is_dir(follow_symlinks=False):
            # A target-only folder is managed only where the source folder's rules would walk into it.
            if not top_level_only and parts.dir_rules.prune(source_dir, [entry.name]):
                plan.deletions += _files_under(entry.path, parts)
        elif include_file is None or include_file(entry.name):
            plan.deletions.append(entry.path)


def _files_under(folder: str, parts: Components) -> list[str]:
    """Every file under a target-only folder, skipping excluded subfolders (left untouched)."""
    found = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = parts.dir_rules.prune(root, dirs)
        found += [os.path.join(root, f) for f in files]
    return found


def apply_sync(plan: SyncPlan, parts: Components, times: RunTimes, overwrite_newer: bool,
               dry_run: bool, trash: Callable[[str, str, RunTimes], None] | None = None) -> MirrorReport:
    """Carry out a plan. Newer target files are overwritten only if overwrite_newer."""
    trash = trash or recycle
    report = MirrorReport()
    copies = plan.copies + (plan.newer_in_target if overwrite_newer else [])
    report.kept_newer = [] if overwrite_newer else [target for _, target in plan.newer_in_target]
    for source, target in copies:
        line = f"source: {source}; target: {target}"
        if dry_run:
            report.copied.append(line)
            continue
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target)
            report.copied.append(line)
        except Exception as e:  # one failure must not stop the sync; it is reported
            logger.warning("Copy failed: {} {}", line, e)
            report.problems.append(f"{line} {e}")
    for path in plan.deletions:
        if dry_run:
            report.deleted.append(path)
            continue
        try:
            trash(path, plan.target_root, times)
            report.deleted.append(path)
        except Exception as e:
            logger.warning("Delete failed: {} {}", path, e)
            report.problems.append(f"delete: {path} {e}")
    if not dry_run:
        _remove_empty_folders(plan)
        parts.reporter.write(plan.target_root, report, times)
    logger.info("Sync {} -> {}: {} copied, {} deleted, {} newer kept, {} problems{}", plan.source_root,
                plan.target_root, len(report.copied), len(report.deleted), len(report.kept_newer),
                len(report.problems), " (dry run)" if dry_run else "")
    return report


def _remove_empty_folders(plan: SyncPlan) -> None:
    folders = {os.path.dirname(p) for p in plan.deletions}
    for folder in sorted(folders, key=len, reverse=True):
        while os.path.normcase(folder) != os.path.normcase(plan.target_root) and os.path.isdir(folder):
            source_twin = os.path.join(plan.source_root, os.path.relpath(folder, plan.target_root))
            if os.listdir(folder) or os.path.isdir(source_twin):
                break
            os.rmdir(folder)  # empty and absent from the source, so nothing is lost
            folder = os.path.dirname(folder)


def recycle(path: str, target_root: str, times: RunTimes) -> None:
    """Send a file to the Recycle Bin; on a removable drive (no Recycle Bin), move it to
    <target_root>/_copyindate_deleted/<YYYY_MM_DD_HHMMSS>/<relative path> instead."""
    if _is_removable_drive(path):
        rel = os.path.relpath(path, target_root)
        destination = Path(target_root) / DELETED_FOLDER / times.now.strftime("%Y_%m_%d_%H%M%S") / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(path, destination)
        return
    from send2trash import send2trash
    send2trash(path)


def _is_removable_drive(path: str) -> bool:
    if sys.platform != "win32":
        return False
    drive = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
    return ctypes.windll.kernel32.GetDriveTypeW(drive) == 2  # DRIVE_REMOVABLE
