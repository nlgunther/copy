"""The `notebook` plugin set: an exact port of copyindate091926_newmachine_one_run_path.ipynb.

Archaic on purpose. Each class reproduces the notebook's behaviour, defects
included, so a run can be checked against Run All Cells. The defect numbers
refer to runjupyter/DEFECTS_STUDY.md; the `modern` set is where they get fixed.

Ported from: PyLibNLG similarity.py (similarity), proc_docs.py
(get_dict_from_file), and the notebook's combine_file_dicts, save_odf,
testfilepairs and copy loop. numpy is not needed: the notebook's similarity
matrix is reproduced with plain loops, computing the same floats.
"""
import datetime
import hashlib
import math
import os
import re
import string
from collections import defaultdict
from pathlib import Path

from dateutil.parser import parse as parse_date
from loguru import logger
from odf import teletype, text
from odf.opendocument import OpenDocumentText, load

from .interfaces import CopyDecision, DatedLines, DateWindow, MergeContext, MirrorReport, Roots, RunTimes

DATE_TAG = r'<\d+\W\d+\W\d+>'


# --- text helpers (notebook cell 8) -------------------------------------------------

def convert(s: str) -> str:
    """Keep word characters only, lower-cased: 'Hello, World!' -> 'helloworld'."""
    return re.sub(r'\W', '', str(s).strip()).lower()


def convert_tkn(s: str) -> str:
    """Drop a leading <...> tag and punctuation, collapse spaces: '<1/2/2020> Hi, you' -> 'hi you'."""
    return re.sub(r'\s+', ' ', re.sub(r'^\s*<.{1,20}>|[^\w ]', ' ', str(s).strip().lower())).strip()


def hindex(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def similarity(first: list[str], second: list[str]) -> float:
    """Binary cosine (Ochiai) over lower-cased token sets; PyLibNLG similarity.py.

    Keeps the original float arithmetic, so 19 of 20 shared words gives
    0.9499999999999998, below 0.95 (D12).

    Example:
        similarity("hi".split(), "hi ho".split())  # -> 0.7071067811865475
    """
    first_set, second_set = set(map(str.lower, first)), set(map(str.lower, second))
    sizes = len(first_set), len(second_set), len(first_set & second_set)
    if 0 in sizes:
        return 0
    return sizes[2] / (math.sqrt(sum([1] * sizes[0])) * math.sqrt(sum([1] * sizes[1])))


# --- locator (cells 10-12) ----------------------------------------------------------

class FirstDriveLocator:
    """Drive root = first drive letter whose root holds `marker` (D8: silently the first).

    Drive letters are tried A-Z, the order win32api.GetLogicalDriveStrings returns.
    `candidates` replaces the drive list, for tests.
    """

    def __init__(self, local_root: str, marker: str = "PortFiles", candidates: list[str] | None = None):
        self.local_root = local_root
        self.marker = marker
        self.candidates = candidates or [f"{letter}:\\" for letter in string.ascii_uppercase]

    def locate(self) -> Roots:
        drives = [d for d in self.candidates if os.path.isdir(os.path.join(d, self.marker))]
        if not drives:
            raise LookupError(f"No drive has a top-level {self.marker} folder")
        if len(drives) > 1:
            logger.warning("Several drives have {}: {}; using {} as the notebook does",
                           self.marker, drives, drives[0])
        return Roots(drive=drives[0], local=self.local_root)


# --- mass-file merge (cells 17, 22, 36) ---------------------------------------------

class NotebookSelector:
    """`.odt` names, skipping dated copies (4+ digits) and names containing 'copy'."""

    def select(self, names: list[str]) -> set[str]:
        return {n for n in names
                if os.path.splitext(n)[-1] == '.odt' and not re.search(r'(?i)\d{3}\d+|copy', n)}


class NotebookOdtStore:
    """proc_docs.get_dict_from_file and the notebook's save_odf.

    read: joins all paragraphs with newlines and splits on date tags. Text before
    the first tag is dropped (D10); segments keep their raw whitespace; dates go
    through dateutil, and one bad date fails the whole file (D13).
    write: dates newest first, one paragraph per non-blank segment.
    """

    def read(self, path: Path) -> DatedLines:
        # proc_docs.get_paras prints and returns None on failure; the notebook then
        # fails with a TypeError (D9). Raising the original error has the same
        # outcome (the file lands in problems) with a clearer message.
        doc = load(str(path))
        content = '\n'.join(teletype.extractText(p) for p in doc.getElementsByType(text.P))
        data = defaultdict(list)
        for tag, segment in zip(re.findall(DATE_TAG, content), re.split(DATE_TAG, content)[1:]):
            data[parse_date(tag.strip()[1:-1]).date()].append(segment)
        return data

    def write(self, path: Path, data: DatedLines) -> None:
        doc = OpenDocumentText()
        for day, segments in sorted(data.items(), reverse=True):
            for segment in segments:
                if not segment.strip():
                    continue
                paragraph = text.P()
                teletype.addTextToElement(paragraph, f"<{day.month}/{day.day}/{day.year}>"
                                                     + re.sub(r'\n+', '\n', segment.strip()))
                doc.text.addElement(paragraph)
        doc.save(str(path))


class NotebookMerger:
    """combine_file_dicts: the source is the base; target lines are added if new.

    For a date in both files, a target line is a candidate if its convert() hash
    is not among the source's; a candidate is added if its similarity to every
    source line is below the threshold. Candidates come out of a set, so their
    order varies between runs (D11). When the first source line and the first
    candidate share no words, all scores are truncated to integers (D14), so
    near-duplicates are added too. Dates only in the target are added whole.

    Example:
        NotebookMerger().merge({d: ["Went out."]}, {d: ["went out", "Stayed home."]})
        # -> {d: ["Went out.", "Stayed home."]}
    """

    def __init__(self, threshold: float = 0.95):
        self.threshold = threshold

    def merge(self, source: DatedLines, target: DatedLines, context: MergeContext | None = None) -> DatedLines:
        merged = {day: list(lines) for day, lines in source.items()}
        common = set(source) & set(target)
        for day in common:
            merged[day].extend(self._new_lines(merged[day], target[day]))
        merged.update({day: lines for day, lines in target.items() if day not in common})
        return merged

    def _new_lines(self, source_lines: list[str], target_lines: list[str]) -> list[str]:
        source_hashes = [hindex(convert(s)) for s in source_lines]
        target_hashes = [hindex(convert(s)) for s in target_lines]
        by_hash = dict(zip(target_hashes, target_lines))
        candidates = [by_hash[h] for h in list(set(target_hashes) - set(source_hashes))]
        if not candidates:
            return []
        rows = [convert_tkn(s).split() for s in source_lines]
        columns = [convert_tkn(c).split() for c in candidates]
        scores = [[similarity(row, column) for column in columns] for row in rows]
        # D14: the notebook builds this matrix with np.apply_along_axis, which takes
        # the dtype from the first score. similarity() returns the int 0 when nothing
        # is shared, so if scores[0][0] is that int, every score is truncated to an
        # int: anything below 1.0 becomes 0, and near-duplicates count as new.
        if type(scores[0][0]) is int:
            scores = [[int(s) for s in row] for row in scores]
        return [c for j, c in enumerate(candidates)
                if all(row[j] < self.threshold for row in scores)]


class NoBackup:
    """SAVE_LEGACY = False: the target file is overwritten in place."""

    def backup(self, target_path: Path, times: RunTimes) -> None:
        pass


class LegacyFolderBackup:
    """SAVE_LEGACY = True: move the target to legacy/<stem>_<YYYY_MM_DD><ext> first.

    A rename that fails because the file exists or is missing is logged and the
    write goes ahead, as in the notebook.
    """

    def __init__(self, folder_name: str = "legacy"):
        self.folder_name = folder_name

    def backup(self, target_path: Path, times: RunTimes) -> None:
        legacy = target_path.parent / self.folder_name
        legacy.mkdir(exist_ok=True)
        archived = legacy / f"{target_path.stem}_{times.stamp}{target_path.suffix}"
        try:
            os.rename(target_path, archived)
        except (FileExistsError, FileNotFoundError) as e:
            logger.warning("Could not archive {} to {}: {}", target_path.name, archived, e)


# --- mirror (cells 52, 55) ----------------------------------------------------------

class NotebookDirRules:
    """Exclude: exact folder names. Shallow/keep: case-insensitive regex search (D3).

    A folder whose own name matches a shallow pattern is not descended into,
    unless its full path matches a keep pattern. Its files are still copied.
    """

    def __init__(self, exclude: list[str], shallow: list[str], keep: list[str]):
        self.exclude, self.shallow, self.keep = set(exclude), list(shallow), list(keep)

    def prune(self, root: str, dirs: list[str]) -> list[str]:
        dirs = [d for d in dirs if d not in self.exclude]
        shallow = any(re.search('(?i)' + p, os.path.basename(root)) for p in self.shallow)
        keep = any(re.search('(?i)' + p, root) for p in self.keep)
        if shallow and not keep:
            logger.debug("Only copy top of {}", root)
            return []
        return dirs


class NotebookCopyDecider:
    """testfilepairs. The '.eml|venv' rule is tested on the extension only (D2).

    The notebook's cutoff is the window's `after` date; `before` is a copyindate addition.
    """

    def __init__(self, now: datetime.datetime, window: DateWindow):
        self.now, self.window = now, window

    def decide(self, source: str, target: str) -> CopyDecision:
        if not os.path.isfile(source):
            logger.warning("This path does not exist {}", source)
            return CopyDecision.SKIP_MISSING_SOURCE
        mtime = _mtime(source)
        if re.search(r'\.eml$|venv', os.path.splitext(source)[-1]):
            return CopyDecision.SKIP_RULE
        if mtime > self.now:
            return CopyDecision.SKIP_FUTURE
        position = self.window.position(mtime)
        if position == "too_old":
            return CopyDecision.SKIP_TOO_OLD
        if position == "too_new":
            return CopyDecision.SKIP_TOO_NEW
        if not os.path.isfile(target):
            return CopyDecision.COPY_NEW
        return CopyDecision.COPY_STALE if _mtime(target) < mtime else CopyDecision.SKIP_UP_TO_DATE


def _mtime(path: str) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(os.path.getmtime(path))


class NotebookReportWriter:
    """copied_<YYYY_MM_DD>.txt and problems_<YYYY_MM_DD>.txt in the target root, if non-empty."""

    def write(self, target_root: str, report: MirrorReport, times: RunTimes) -> None:
        for label, lines in (("copied", report.copied), ("problems", report.problems)):
            if lines:
                with open(os.path.join(target_root, f"{label}_{times.stamp}.txt"), 'w', encoding='utf-8') as f:
                    f.write('\n'.join(lines))
