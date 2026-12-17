"""Job B: one-way conditional sync of a folder tree.

Walks the source tree top-down. DirRules prunes the subfolders to descend
into; CopyDecider decides per file; ReportWriter records the result.
Target folders are created only when a file is copied into them.

Paths are handled as plain strings joined with os.path.join, so report lines
read exactly as the notebook wrote them for the same root strings.
"""
import os
import shutil
from collections import Counter

from loguru import logger

from .bigfiles import DEFAULT_LARGE_GB, in_gb, to_bytes
from .interfaces import Components, LargeFile, MirrorReport, RunTimes

DEFAULT_LARGE_BYTES = to_bytes(DEFAULT_LARGE_GB)


def mirror_tree(source_root: str, target_root: str, parts: Components,
                times: RunTimes, dry_run: bool, large_bytes: int = DEFAULT_LARGE_BYTES) -> MirrorReport:
    """Copy stale and missing files from source_root to target_root, holding back large ones.

    Example:
        mirror_tree(r"D:\\PortFiles", r"C:\\Users\\nlgun\\PortFiles", parts, times, dry_run=False)
        # -> MirrorReport(copied=['source: D:\\PortFiles\\a.txt; target: C:\\...\\a.txt'], problems=[], ...)
    """
    source_root, target_root = str(source_root), str(target_root)
    logger.info("Mirror {} -> {}", source_root, target_root)
    report = MirrorReport()
    decisions = Counter()
    for root, dirs, files in os.walk(source_root):
        dirs[:] = parts.dir_rules.prune(root, dirs)
        rel = os.path.relpath(root, source_root)
        target_dir = target_root if rel == os.curdir else os.path.join(target_root, rel)
        for name in files:
            source, target = os.path.join(root, name), os.path.join(target_dir, name)
            decision = parts.decider.decide(source, target)
            decisions[decision] += 1
            if decision.copies:
                copy_or_hold(source, target, report, dry_run, large_bytes)
    report.decisions = dict(decisions)
    if not dry_run:
        parts.reporter.write(target_root, report, times)
    logger.info("Mirror done: {} copied, {} large held back, {} problems{}; {}", len(report.copied),
                len(report.large), len(report.problems), " (dry run)" if dry_run else "",
                {d.name: n for d, n in decisions.items()})
    return report


def copy_or_hold(source: str, target: str, report: MirrorReport, dry_run: bool, large_bytes: int) -> None:
    """Copy one file, unless it is at least large_bytes: then record it in report.large instead."""
    try:
        size = os.path.getsize(source)
    except OSError as e:
        logger.warning("Cannot read the size of {}: {}", source, e)
        report.problems.append(f"source: {source}; target: {target} {e}")
        return
    if size >= large_bytes:
        logger.warning("Large file held back: {} ({})", source, in_gb(size))
        report.large.append(LargeFile(source, target, size))
        return
    copy_file(source, target, report, dry_run)


def copy_file(source: str, target: str, report: MirrorReport, dry_run: bool) -> None:
    """Copy one file whatever its size, recording the result in the report."""
    line = f"source: {source}; target: {target}"
    logger.debug("Copy {}", line)
    if dry_run:
        report.copied.append(line)
        return
    # Broad catch mirrors the notebook: any copy failure is recorded and the walk continues.
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(source, target)
        report.copied.append(line)
    except Exception as e:
        logger.warning("Copy failed: {} {}", line, e)
        report.problems.append(f"{line} {e}")


def copy_selected(source_dir: str, target_dir: str, names: list[str], parts: Components,
                  times: RunTimes, dry_run: bool, large_bytes: int = DEFAULT_LARGE_BYTES) -> MirrorReport:
    """File-level copy of the named files in one folder (top level only): --filecopy-all
    uses this for the mass files in place of the entry-by-entry merge."""
    logger.info("File copy {} -> {} ({} files)", source_dir, target_dir, len(names))
    report = MirrorReport()
    decisions = Counter()
    for name in sorted(names):
        source, target = os.path.join(source_dir, name), os.path.join(target_dir, name)
        decision = parts.decider.decide(source, target)
        decisions[decision] += 1
        if decision.copies:
            copy_or_hold(source, target, report, dry_run, large_bytes)
    report.decisions = dict(decisions)
    if not dry_run:
        parts.reporter.write(target_dir, report, times)
    logger.info("File copy done: {} copied, {} large held back, {} problems{}", len(report.copied),
                len(report.large), len(report.problems), " (dry run)" if dry_run else "")
    return report
