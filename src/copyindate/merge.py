"""Job A: merge two folders of dated-line (.odt) mass files.

Steps, in the notebook's order:
1. List both folders; the selector picks the participating names.
2. Copy names found only in the source.
3. For each common name, read both files and merge them (source is the base).
   A file whose read or merge raises is recorded in problems and not written.
4. Back up, then write, every merged file whose content would change.

With skip_unchanged=False every merged file is rewritten, changed or not, as
the notebook does.
"""
import re
import shutil
from collections import Counter
from pathlib import Path

from loguru import logger

from .interfaces import Components, DatedLines, DateWindow, MergeContext, MergeReport, RunTimes


def merge_folder(source_dir: Path, target_dir: Path, parts: Components, times: RunTimes,
                 dry_run: bool, skip_unchanged: bool = True, window: DateWindow | None = None) -> MergeReport:
    """Merge source_dir into target_dir.

    Example:
        merge_folder(Path("D:/PortFiles/NLGFiles/NLGMassFiles"),
                     Path("C:/Users/nlgun/PortFiles/NLGFiles/NLGMassFiles"), parts, times, dry_run=True)
        # -> MergeReport(copied_unique=['new.odt'], written=['Diary.odt', ...], problems=[])
    """
    report = MergeReport()
    source_names = parts.selector.select(sorted(p.name for p in source_dir.iterdir()))
    if window:
        outside = {n for n in source_names if not window.contains_file(source_dir / n)}
        if outside:
            logger.info("Mass files: {} source file(s) outside the date window, left out", len(outside))
        source_names -= outside
    target_names = parts.selector.select(sorted(p.name for p in target_dir.iterdir()))
    common = sorted(source_names & target_names)
    unique = sorted(source_names - target_names)
    logger.info("Mass files: {} common, {} only in source", len(common), len(unique))

    for name in unique:
        logger.debug("Copy unique source file {}", name)
        try:
            if not dry_run:
                shutil.copy2(source_dir / name, target_dir / name)
            report.copied_unique.append(name)
        except OSError as e:   # one failed copy must not stop the merge; it is reported
            report.problems.append((name, f"{type(e).__name__}: {e}"))

    merged = _merge_common(source_dir, target_dir, common, parts, report)

    for name, (data, target_data) in merged.items():
        if skip_unchanged and same_content(data, target_data):
            logger.debug("Unchanged, left alone: {}", name)
            report.unchanged.append(name)
            continue
        target_path = target_dir / name
        logger.debug("Write merged file {}", target_path)
        try:
            if not dry_run:
                parts.backup.backup(target_path, times)
                parts.store.write(target_path, data)
            report.written.append(name)
        except OSError as e:   # e.g. a locked file or a backup that could not be made
            report.problems.append((name, f"{type(e).__name__}: {e}"))

    for name, error in report.problems:
        logger.warning("Merge problem in {}: {}", name, error)
    logger.info("Mass files: {} written, {} unchanged, {} problems{}", len(report.written),
                len(report.unchanged), len(report.problems), " (dry run)" if dry_run else "")
    return report


def _merge_common(source_dir: Path, target_dir: Path, names: list[str],
                  parts: Components, report: MergeReport) -> dict[str, tuple[DatedLines, DatedLines]]:
    """{name: (merged, target as read)} for every common file that merged without error."""
    merged = {}
    for name in names:
        # Broad catch is deliberate: one bad file must not stop the others.
        # The cause is kept in the report rather than swallowed.
        try:
            source_path, target_path = source_dir / name, target_dir / name
            target = parts.store.read(target_path)
            context = MergeContext(name, source_path.stat().st_mtime, target_path.stat().st_mtime)
            merged[name] = (parts.merger.merge(parts.store.read(source_path), target, context), target)
        except Exception as e:
            report.problems.append((name, f"{type(e).__name__}: {e}"))
    return merged


def same_content(merged: DatedLines, target: DatedLines) -> bool:
    """True if writing `merged` would not change the target's lines.

    Lines are compared per date as multisets after the writer's clean-up
    (strip, collapse blank lines, drop empty), so re-ordering or whitespace
    alone does not count as a change.

    Example:
        same_content({d: ["a", "b "]}, {d: ["b", "a\n"]})  # -> True
        same_content({d: ["a", "b"]}, {d: ["a"]})           # -> False
    """
    return _line_counts(merged) == _line_counts(target)


def _line_counts(data: DatedLines) -> dict:
    counts = {day: Counter(re.sub(r'\n+', '\n', line.strip()) for line in lines if line.strip())
              for day, lines in data.items()}
    return {day: c for day, c in counts.items() if c}
