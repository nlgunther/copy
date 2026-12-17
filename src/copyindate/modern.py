"""The `modern` plugin set: the notebook's rules with its defects fixed and Ken's choices applied.

Differences from notebook.py, by component:
    ModernSelector     name filter read from the settings file
    ModernOdtStore     keeps text before the first date (D10); strict m/d/y dates, a bad
                       tag stays as text and is logged (D13); writes via a temp file
    EntryMatcher       when two entries count as the same (see its docstring)
    ModernMerger       deterministic order (D11), no truncation (D14), newer file wins
    ExactDirRules      exclude/shallow/keep match whole folder names (D3)
    ModernCopyDecider  skip rules by file-name pattern; 2 s timestamp tolerance (FAT/exFAT)
    LogDirReportWriter reports go to the log folder, not into the target roots
    StrictDriveLocator fails when several drives have the marker folder (D8)
    LegacyCopyBackup   copies (not moves) the target to legacy/, never reusing a name
"""
import datetime
import fnmatch
import os
import re
import shutil
import string
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from loguru import logger
from odf import teletype, text
from odf.opendocument import OpenDocumentText, load

from .interfaces import CopyDecision, DatedLines, DateWindow, MergeContext, MirrorReport, Roots, RunTimes
from .notebook import convert, convert_tkn, similarity

ANY_TAG = re.compile(r'<(\d+)\W(\d+)\W(\d+)>')   # what the notebook treats as a date tag
EDGE_PUNCTUATION = ".,;:!?()[]{}\"'“”‘’"


# --- entry matching -----------------------------------------------------------------

@dataclass(frozen=True)
class MatchRules:
    """How EntryMatcher decides; every field comes from `match:` in copyindate.yml."""
    threshold: float = 0.95              # word-set similarity at or above which entries are the same
    max_differing_words: int = 1         # one-word rule: at most this many significant words differ...
    min_shared_words: int = 3            # ...and at least this many significant words are shared
    max_word_shift: int = 1              # a shared word moving further than this = different meaning
    sensitive_pattern: str = r"[\d_]|[^\w'’-]"   # a differing word like this keeps both (numbers, passwords)
    mask_words: int = 6                  # words of an entry shown in the log
    stopwords: tuple[str, ...] = (
        "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from", "had", "has", "have",
        "he", "her", "his", "i", "in", "is", "it", "its", "me", "my", "of", "on", "or", "our", "she",
        "so", "that", "the", "their", "them", "then", "there", "they", "this", "to", "was", "we",
        "were", "with", "you", "your")


class MatchKind(Enum):
    IDENTICAL = "identical apart from case, punctuation and spacing"
    NEAR_DUPLICATE = "near-duplicate"
    DIFFERENT = "different"
    KEPT_SENSITIVE = "kept both: a differing word looks like a number or password"
    KEPT_REORDERED = "kept both: words moved, meaning may differ"

    @property
    def same(self) -> bool:
        return self in (MatchKind.IDENTICAL, MatchKind.NEAR_DUPLICATE)


@dataclass(frozen=True)
class Comparison:
    kind: MatchKind
    score: float = 0.0
    differing_words: int = 0
    long_text_anomaly: bool = False      # same by score although more than max_differing_words differ


class EntryMatcher:
    """Two entries are the same if, after the identical-text check:

    - at most `max_differing_words` significant (non-stop) words differ and at least
      `min_shared_words` are shared, OR their word-set similarity is >= `threshold`;
    - AND no differing word looks sensitive (digits or symbols: phone, account, password);
    - AND no shared word moved more than `max_word_shift` places (dog bites man / man bites dog).

    Example:
        EntryMatcher(MatchRules()).compare("call Ann at 555-1234", "call Ann at 555-1235").kind
        # -> MatchKind.KEPT_SENSITIVE
    """

    def __init__(self, rules: MatchRules):
        self.rules = rules
        self.stopwords = set(rules.stopwords)
        self.sensitive = re.compile(rules.sensitive_pattern)

    def compare(self, a: str, b: str) -> Comparison:
        if convert(a) == convert(b):
            return Comparison(MatchKind.IDENTICAL, 1.0)
        tokens_a, tokens_b = convert_tkn(a).split(), convert_tkn(b).split()
        significant_a = set(tokens_a) - self.stopwords
        significant_b = set(tokens_b) - self.stopwords
        differing = max(len(significant_a - significant_b), len(significant_b - significant_a))
        score = similarity(tokens_a, tokens_b)
        by_words = (differing <= self.rules.max_differing_words
                    and len(significant_a & significant_b) >= self.rules.min_shared_words)
        by_score = score >= self.rules.threshold - 1e-9   # 19/20 is 0.9499999999999998 in floats (D12)
        if not (by_words or by_score):
            return Comparison(MatchKind.DIFFERENT, score, differing)
        if any(self.sensitive.search(w) for w in self._raw_words(a) ^ self._raw_words(b)):
            return Comparison(MatchKind.KEPT_SENSITIVE, score, differing)
        if _max_shift(tokens_a, tokens_b) > self.rules.max_word_shift:
            return Comparison(MatchKind.KEPT_REORDERED, score, differing)
        return Comparison(MatchKind.NEAR_DUPLICATE, score, differing,
                          long_text_anomaly=differing > self.rules.max_differing_words)

    @staticmethod
    def _raw_words(entry: str) -> set[str]:
        stripped = (w.strip(EDGE_PUNCTUATION).lower() for w in re.sub(r'^\s*<[^>]{1,20}>', ' ', entry).split())
        return {w for w in stripped if w}

    def mask(self, entry: str) -> str:
        """First few words for the log, sensitive-looking words replaced by ***."""
        words = entry.split()
        shown = ["***" if self.sensitive.search(w.strip(EDGE_PUNCTUATION)) else w
                 for w in words[:self.rules.mask_words]]
        return " ".join(shown) + (" …" if len(words) > self.rules.mask_words else "")


def _max_shift(tokens_a: list[str], tokens_b: list[str]) -> int:
    """Largest change of place of a shared word, counting shared words only.

    Example: _max_shift("dog bites man".split(), "man bites dog".split())  # -> 2
    """
    shared = set(tokens_a) & set(tokens_b)
    order_a = list(dict.fromkeys(t for t in tokens_a if t in shared))
    order_b = list(dict.fromkeys(t for t in tokens_b if t in shared))
    place_b = {t: i for i, t in enumerate(order_b)}
    return max((abs(i - place_b[t]) for i, t in enumerate(order_a)), default=0)


# --- merger -------------------------------------------------------------------------

class ModernMerger:
    """Source entries are the base; each target entry joins unless it matches one.

    For a match, the version from the newer file (by modification time) is kept.
    Order is deterministic: source entries, then new target entries in target order.
    Every replacement, kept-both case and long-text anomaly is logged, masked.
    """

    def __init__(self, matcher: EntryMatcher):
        self.matcher = matcher

    def merge(self, source: DatedLines, target: DatedLines, context: MergeContext | None = None) -> DatedLines:
        target_newer = bool(context) and context.target_mtime > context.source_mtime
        name = context.name if context else "?"
        merged = {day: list(lines) for day, lines in source.items()}
        for day, target_lines in target.items():
            if day not in merged:
                merged[day] = list(target_lines)
                continue
            for line in target_lines:
                if line.strip():
                    self._place(merged[day], line, target_newer, f"{name} {day}")
        return merged

    def _place(self, lines: list[str], candidate: str, target_newer: bool, where: str) -> None:
        comparisons = [self.matcher.compare(existing, candidate) for existing in lines]
        match = next((i for i, c in enumerate(comparisons) if c.kind.same), None)
        if match is None:
            for existing, c in zip(lines, comparisons):
                if c.kind in (MatchKind.KEPT_SENSITIVE, MatchKind.KEPT_REORDERED):
                    logger.warning("{}: {}: '{}' / '{}'", where, c.kind.value,
                                   self.matcher.mask(existing), self.matcher.mask(candidate))
            lines.append(candidate)
            return
        c = comparisons[match]
        if c.long_text_anomaly:
            logger.warning("{}: long-text anomaly, {} words differ but similarity {:.3f} counts them "
                           "as the same: '{}' / '{}'", where, c.differing_words, c.score,
                           self.matcher.mask(lines[match]), self.matcher.mask(candidate))
        if target_newer and lines[match].strip() != candidate.strip():
            logger.info("{}: target file is newer, its version replaces the source's ({}): '{}' -> '{}'",
                        where, c.kind.value, self.matcher.mask(lines[match]), self.matcher.mask(candidate))
            lines[match] = candidate
        elif c.kind is MatchKind.NEAR_DUPLICATE:
            logger.info("{}: source version kept over near-duplicate: '{}' / '{}'", where,
                        self.matcher.mask(lines[match]), self.matcher.mask(candidate))


# --- mass-file store ----------------------------------------------------------------

class ModernSelector:
    def __init__(self, extension: str, skip_pattern: str):
        self.extension, self.skip = extension, re.compile(skip_pattern)

    def select(self, names: list[str]) -> set[str]:
        return {n for n in names if os.path.splitext(n)[-1] == self.extension and not self.skip.search(n)}


def _tag_date(match: re.Match) -> datetime.date | None:
    """<m/d/yyyy> or <m/d/yy> (yy -> 20yy); None for anything that is not a real date."""
    month, day, year = (int(g) for g in match.groups())
    if len(match.group(3)) == 2:
        year += 2000
    elif len(match.group(3)) != 4:
        return None
    try:
        return datetime.date(year, month, day)
    except ValueError:
        return None


@dataclass
class ParsedFile:
    preamble: str
    entries: DatedLines = field(default_factory=dict)


class ModernOdtStore:
    """Dated-line .odt files. Text before the first date is kept and written back.

    A tag that is not a valid month/day/year date stays part of the text around
    it (and is logged), so nothing is lost and the file is still read.
    """

    def read(self, path: Path) -> DatedLines:
        return self.parse(path).entries

    def parse(self, path: Path) -> ParsedFile:
        doc = load(str(path))
        content = '\n'.join(teletype.extractText(p) for p in doc.getElementsByType(text.P))
        tags = []
        for match in ANY_TAG.finditer(content):
            day = _tag_date(match)
            if day is None:
                logger.warning("{}: '{}' is not a valid m/d/y date; kept as text", Path(path).name, match.group())
            else:
                tags.append((match, day))
        if not tags:
            return ParsedFile(preamble=content)
        parsed = ParsedFile(preamble=content[:tags[0][0].start()])
        for (match, day), following in zip(tags, tags[1:] + [(None, None)]):
            end = following[0].start() if following[0] else len(content)
            parsed.entries.setdefault(day, []).append(content[match.end():end])
        return parsed

    def write(self, path: Path, data: DatedLines) -> None:
        path = Path(path)
        preamble = self.parse(path).preamble.strip() if path.exists() else ""
        doc = OpenDocumentText()
        lines = preamble.split('\n') if preamble else []
        for day, segments in sorted(data.items(), reverse=True):
            lines += [f"<{day.month}/{day.day}/{day.year}>" + re.sub(r'\n+', '\n', s.strip())
                      for s in segments if s.strip()]
        for line in lines:
            paragraph = text.P()
            teletype.addTextToElement(paragraph, line)
            doc.text.addElement(paragraph)
        temporary = path.with_name(f".~{path.name}.tmp")
        doc.save(str(temporary))
        os.replace(temporary, path)   # a crash mid-save leaves the old file intact


class LegacyCopyBackup:
    """Copy the target to legacy/<stem>_<YYYY_MM_DD><ext> before it is rewritten.

    A copy, not a move: the store reads the target's text before the first date
    while writing, so the file must still be there. A second backup on the same
    day gets the time added, so it never overwrites the first.

    Example:
        LegacyCopyBackup().backup(Path("Diary.odt"), times)
        # -> legacy/Diary_2026_12_15.odt, or legacy/Diary_2026_12_15_143005.odt if that exists
    """

    def __init__(self, folder_name: str = "legacy"):
        self.folder_name = folder_name

    def backup(self, target_path: Path, times: RunTimes) -> None:
        legacy = target_path.parent / self.folder_name
        legacy.mkdir(exist_ok=True)
        archived = legacy / f"{target_path.stem}_{times.stamp}{target_path.suffix}"
        if archived.exists():
            archived = legacy / f"{target_path.stem}_{times.now:%Y_%m_%d_%H%M%S}{target_path.suffix}"
        if archived.exists():
            raise FileExistsError(f"backup {archived} already exists; {target_path.name} not rewritten")
        shutil.copy2(target_path, archived)


# --- mirror -------------------------------------------------------------------------

class ExactDirRules:
    """Exclude and shallow match a folder's own name; keep matches any folder on the path.

    All comparisons ignore case. A shallow folder's files are copied, its subfolders
    are not, unless a keep name is on its path.
    """

    def __init__(self, exclude: list[str], shallow: list[str], keep: list[str]):
        self.exclude = {n.lower() for n in exclude}
        self.shallow = {n.lower() for n in shallow}
        self.keep = {n.lower() for n in keep}

    def prune(self, root: str, dirs: list[str]) -> list[str]:
        dirs = [d for d in dirs if d.lower() not in self.exclude]
        path_names = {part.lower() for part in Path(root).parts}
        if os.path.basename(root).lower() in self.shallow and not (path_names & self.keep):
            return []
        return dirs


class ModernCopyDecider:
    """Copy a missing or stale file; skip by file-name pattern, date window and clock.

    Timestamps within `tolerance` seconds count as equal: FAT and exFAT drives
    store modification times in 2-second steps.
    """

    def __init__(self, now: datetime.datetime, window: DateWindow, skip_files: list[str], tolerance: float):
        self.now, self.window, self.tolerance = now.timestamp(), window, tolerance
        self.skip_files = [p.lower() for p in skip_files]

    def decide(self, source: str, target: str) -> CopyDecision:
        if not os.path.isfile(source):
            return CopyDecision.SKIP_MISSING_SOURCE
        name = os.path.basename(source).lower()
        if any(fnmatch.fnmatchcase(name, p) for p in self.skip_files):
            return CopyDecision.SKIP_RULE
        mtime = os.path.getmtime(source)
        if mtime > self.now + self.tolerance:
            return CopyDecision.SKIP_FUTURE
        position = self.window.position(datetime.datetime.fromtimestamp(mtime))
        if position != "inside":
            return CopyDecision.SKIP_TOO_OLD if position == "too_old" else CopyDecision.SKIP_TOO_NEW
        if not os.path.isfile(target):
            return CopyDecision.COPY_NEW
        if os.path.getmtime(target) + self.tolerance < mtime:
            return CopyDecision.COPY_STALE
        return CopyDecision.SKIP_UP_TO_DATE


class LogDirReportWriter:
    """<log_dir>/<YYYY_MM_DD_HHMMSS>_<folder>_{copied,problems,deleted,kept_newer,large}.txt"""

    def __init__(self, log_dir: str):
        self.log_dir = Path(log_dir)

    def write(self, target_root: str, report: MirrorReport, times: RunTimes) -> None:
        stamp = times.now.strftime("%Y_%m_%d_%H%M%S")
        folder = Path(target_root).name or "root"
        for label in ("copied", "problems", "deleted", "kept_newer", "large"):
            lines = getattr(report, label)
            if lines:
                self.log_dir.mkdir(parents=True, exist_ok=True)
                (self.log_dir / f"{stamp}_{folder}_{label}.txt").write_text(
                    '\n'.join(map(str, lines)), encoding='utf-8')


class StrictDriveLocator:
    """The one drive whose root holds `marker`; an error if there are none or several."""

    def __init__(self, local_root: str, marker: str = "PortFiles", candidates: list[str] | None = None):
        self.local_root, self.marker = local_root, marker
        self.candidates = candidates or [f"{letter}:\\" for letter in string.ascii_uppercase]

    def locate(self) -> Roots:
        drives = [d for d in self.candidates if os.path.isdir(os.path.join(d, self.marker))]
        if len(drives) != 1:
            raise LookupError(f"Expected one drive with a top-level {self.marker} folder, found {drives}; "
                              "set drive_root in copyindate.yml or use --drive-root")
        return Roots(drive=drives[0], local=self.local_root)
