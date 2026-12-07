"""One run: locate roots, then handle the mass files and mirror each folder pair.

Three modes for the mass files and the folder pairs:
    merge     (default) mass files entry by entry; folders copy missing/stale files
    filecopy  (--filecopy-all) mass files copied as whole files, like the folders
    sync      (--sync) every pair, mass files included, made equal to its source;
              target-only files go to the Recycle Bin after confirmation
"""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from loguru import logger

from .config import Settings, build_components
from .dir_setup import ensure_folders
from .interfaces import Components, MergeReport, MirrorReport, RunTimes
from .merge import merge_folder
from .mirror import copy_selected, mirror_tree
from .sync import apply_sync, plan_sync

JOBS = ("merge", "mirror")
MODES = ("merge", "filecopy", "sync")
MASS_KEY = "mass files"
SAMPLE = 10   # paths shown in a confirmation

Confirm = Callable[[str], bool]


@dataclass
class RunReport:
    source_root: str
    target_root: str
    merge: MergeReport | None = None
    mirrors: dict[str, MirrorReport] = field(default_factory=dict)
    cancelled: bool = False

    @property
    def problem_count(self) -> int:
        merge_problems = len(self.merge.problems) if self.merge else 0
        return merge_problems + sum(len(m.problems) for m in self.mirrors.values())


def run(settings: Settings, dry_run: bool = True, jobs: tuple[str, ...] = JOBS,
        times: RunTimes | None = None, mode: str = "merge", confirm: Confirm | None = None,
        setup_target: bool = False) -> RunReport:
    """Run the selected jobs; nothing is written when dry_run is True.

    `confirm` asks the person a yes/no question; --sync needs it unless dry_run.
    `setup_target` (--file-setup) first creates the selected jobs' folders that are
    missing on the target side, even in a dry run: only empty folders, so a dry run
    of a new drive can show what would be copied.

    Example:
        run(Settings(drive_root="D:\\\\"), dry_run=True)
        # -> RunReport(source_root='D:\\\\', target_root='C:\\\\Users\\\\nlgun', merge=..., mirrors={...})
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, not {mode!r}")
    times = times or RunTimes.capture()
    parts = build_components(settings, times)
    roots = parts.locator.locate()
    source, target = (roots.drive, roots.local) if settings.direction == "to_local" else (roots.local, roots.drive)
    logger.info("Run {} ({}): {} -> {} ({}, profile {}, dates {} to {})", "+".join(jobs), mode, source, target,
                "dry run" if dry_run else "applying", settings.profile,
                settings.after or "any", settings.before or "any")

    subpaths = ([settings.mass_subpath] if "merge" in jobs else []) + \
               (list(settings.mirror_dirs) if "mirror" in jobs else [])
    if setup_target:
        setup = ensure_folders(target, subpaths)
        logger.info("Folder setup on {}: {} created, {} already present", target,
                    len(setup.created), len(setup.present))

    mass_pair = _pair(source, target, settings.mass_subpath)
    mirror_pairs = {name: _pair(source, target, name) for name in settings.mirror_dirs}
    pairs = ([mass_pair] if "merge" in jobs else []) + (list(mirror_pairs.values()) if "mirror" in jobs else [])
    _require_folders([p for pair in pairs for p in pair])

    report = RunReport(source_root=source, target_root=target)
    if mode == "sync":
        _run_sync(report, settings, parts, times, jobs, mass_pair, mirror_pairs, dry_run, confirm)
        return report
    if "merge" in jobs and mode == "merge":
        report.merge = merge_folder(*map(Path, mass_pair), parts, times, dry_run,
                                    settings.skip_unchanged, settings.window)
    if "merge" in jobs and mode == "filecopy":
        names = parts.selector.select(sorted(os.listdir(mass_pair[0])))
        report.mirrors[MASS_KEY] = copy_selected(*mass_pair, names, parts, times, dry_run)
    if "mirror" in jobs:
        report.mirrors.update({name: mirror_tree(*pair, parts, times, dry_run)
                               for name, pair in mirror_pairs.items()})
    return report


def _run_sync(report: RunReport, settings: Settings, parts: Components, times: RunTimes,
              jobs: tuple[str, ...], mass_pair, mirror_pairs, dry_run: bool, confirm: Confirm | None) -> None:
    selected = lambda name: name in parts.selector.select([name])  # noqa: E731
    plans = {}
    if "merge" in jobs:
        plans[MASS_KEY] = plan_sync(*mass_pair, parts, settings.mtime_tolerance,
                                    include_file=selected, top_level_only=True)
    if "mirror" in jobs:
        plans.update({name: plan_sync(*pair, parts, settings.mtime_tolerance)
                      for name, pair in mirror_pairs.items()})

    deletions = [p for plan in plans.values() for p in plan.deletions]
    newer = [t for plan in plans.values() for _, t in plan.newer_in_target]
    overwrite_newer = True
    if not dry_run:
        if confirm is None:
            raise ValueError("--sync needs a confirmation prompt unless it is a dry run")
        logger.warning("WARNING - TARGET FILES MAY BE DELETED: {} file(s) in {} are not in {} "
                       "and will go to the Recycle Bin{}", len(deletions), report.target_root,
                       report.source_root, _sample(deletions))
        if not confirm("Delete them and make the target equal the source?"):
            logger.warning("Sync cancelled; nothing was changed")
            report.cancelled = True
            return
        if newer:
            logger.warning("WARNING - {} target file(s) are NEWER than their source and would be "
                           "overwritten{}", len(newer), _sample(newer))
            overwrite_newer = confirm("Overwrite the newer target files too?")
            if not overwrite_newer:
                logger.info("Newer target files will be left in place")
    report.mirrors = {name: apply_sync(plan, parts, times, overwrite_newer, dry_run)
                      for name, plan in plans.items()}


def _sample(paths: list[str]) -> str:
    if not paths:
        return ""
    shown = "\n    ".join(paths[:SAMPLE])
    more = f"\n    … and {len(paths) - SAMPLE} more" if len(paths) > SAMPLE else ""
    return f":\n    {shown}{more}"


def _pair(source: str, target: str, subpath: str) -> tuple[str, str]:
    return tuple(os.path.normpath(os.path.join(root, subpath)) for root in (source, target))


def _require_folders(paths: list[str]) -> None:
    # The notebook asserts every folder exists before touching anything.
    missing = [p for p in paths if not os.path.isdir(p)]
    if missing:
        raise FileNotFoundError(f"Missing folders: {missing}")
