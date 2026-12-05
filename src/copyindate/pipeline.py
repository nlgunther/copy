"""One run, in the notebook's order: locate roots, merge the mass files, mirror each folder pair."""
import os
from pathlib import Path
from dataclasses import dataclass, field

from loguru import logger

from .config import Settings, build_components
from .interfaces import MergeReport, MirrorReport, RunTimes
from .merge import merge_folder
from .mirror import mirror_tree

JOBS = ("merge", "mirror")


@dataclass
class RunReport:
    source_root: str
    target_root: str
    merge: MergeReport | None = None
    mirrors: dict[str, MirrorReport] = field(default_factory=dict)

    @property
    def problem_count(self) -> int:
        merge_problems = len(self.merge.problems) if self.merge else 0
        return merge_problems + sum(len(m.problems) for m in self.mirrors.values())


def run(settings: Settings, dry_run: bool = True, jobs: tuple[str, ...] = JOBS,
        times: RunTimes | None = None) -> RunReport:
    """Run the selected jobs; nothing is written when dry_run is True.

    Example:
        run(Settings(), dry_run=True)
        # -> RunReport(source_root='D:\\', target_root='C:\\Users\\nlgun', merge=..., mirrors={...})
    """
    times = times or RunTimes.capture()
    parts = build_components(settings, times)
    roots = parts.locator.locate()
    source, target = (roots.drive, roots.local) if settings.direction == "to_local" else (roots.local, roots.drive)
    logger.info("Run {}: {} -> {} ({}, profile {})", "+".join(jobs), source, target,
                "dry run" if dry_run else "applying", settings.profile)

    mass_pair = _pair(source, target, settings.mass_subpath)
    mirror_pairs = {name: _pair(source, target, name) for name in settings.mirror_dirs}
    pairs = ([mass_pair] if "merge" in jobs else []) + (list(mirror_pairs.values()) if "mirror" in jobs else [])
    _require_folders([p for pair in pairs for p in pair])

    report = RunReport(source_root=source, target_root=target)
    if "merge" in jobs:
        report.merge = merge_folder(*map(Path, mass_pair), parts, times, dry_run,
                                    settings.skip_unchanged)
    if "mirror" in jobs:
        report.mirrors = {name: mirror_tree(*pair, parts, times, dry_run)
                          for name, pair in mirror_pairs.items()}
    return report


def _pair(source: str, target: str, subpath: str) -> tuple[str, str]:
    return tuple(os.path.normpath(os.path.join(root, subpath)) for root in (source, target))


def _require_folders(paths: list[str]) -> None:
    # The notebook asserts every folder exists before touching anything.
    missing = [p for p in paths if not os.path.isdir(p)]
    if missing:
        raise FileNotFoundError(f"Missing folders: {missing}")
