"""Component interfaces (the plug-in seams) and the small value types they share.

The core jobs in merge.py and mirror.py depend only on what is defined here.
A plugin set (e.g. notebook.py) supplies one object per seam; config.py picks
which objects by name.

    Seam            Used by     Decides
    RootLocator     pipeline    where the source and target roots are
    OdtSelector     merge       which file names in a mass-file folder take part
    DatedStore      merge       how a dated-line file is read and written
    LineMerger      merge       how a source and target {date: [lines]} combine
    Backup          merge       what happens to a target file before overwrite
    DirRules        mirror      which subfolders os.walk descends into
    CopyDecider     mirror      whether one file is copied
    ReportWriter    mirror      what is written after a folder pair is mirrored
"""
import datetime
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Protocol

from .bigfiles import in_gb

DatedLines = dict[datetime.date, list[str]]


@dataclass(frozen=True)
class RunTimes:
    """Clock readings taken once per run, so every component sees the same moment.

    Example:
        RunTimes.capture()  # -> RunTimes(now=datetime(2026, 12, 5, 8, 0), today=date(2026, 12, 5))
    """
    now: datetime.datetime
    today: datetime.date

    @classmethod
    def capture(cls) -> "RunTimes":
        now = datetime.datetime.now()
        return cls(now=now, today=now.date())

    @property
    def stamp(self) -> str:
        """Date as used in report and legacy file names: 2026_12_05."""
        return str(self.today).replace('-', '_')


@dataclass(frozen=True)
class DateWindow:
    """Inclusive date range for source files, by modification time; None = open-ended.

    Example:
        DateWindow(after=date(2020, 1, 1), before=date(2024, 12, 31)).position(mtime)
        # -> "inside", "too_old" or "too_new"
    """
    after: datetime.date | None = None
    before: datetime.date | None = None

    def position(self, mtime: datetime.datetime) -> str:
        if self.after and mtime < datetime.datetime.combine(self.after, datetime.time()):
            return "too_old"
        if self.before and mtime.date() > self.before:
            return "too_new"
        return "inside"

    def contains_file(self, path) -> bool:
        return self.position(datetime.datetime.fromtimestamp(Path(path).stat().st_mtime)) == "inside"


@dataclass(frozen=True)
class MergeContext:
    """What a merger may need beyond the two files' entries."""
    name: str
    source_mtime: float
    target_mtime: float


class CopyDecision(Enum):
    """Every outcome of CopyDecider.decide. Only COPY_* members cause a copy."""
    COPY_NEW = "copy: target missing"
    COPY_STALE = "copy: target older"
    SKIP_UP_TO_DATE = "skip: target up to date"
    SKIP_RULE = "skip: file pattern rule"
    SKIP_TOO_OLD = "skip: before the --after date"
    SKIP_TOO_NEW = "skip: after the --before date"
    SKIP_FUTURE = "skip: timestamp in the future"
    SKIP_MISSING_SOURCE = "skip: source is not a file"

    @property
    def copies(self) -> bool:
        return self in (CopyDecision.COPY_NEW, CopyDecision.COPY_STALE)


@dataclass(frozen=True)
class Roots:
    """The two machines' roots. The run direction decides which is the source."""
    drive: str
    local: str


@dataclass(frozen=True)
class LargeFile:
    """A copy held back because the source file is at or over the size limit."""
    source: str
    target: str
    size: int

    def __str__(self) -> str:
        return f"{in_gb(self.size):>10}  source: {self.source}; target: {self.target}"


@dataclass
class MergeReport:
    copied_unique: list[str] = field(default_factory=list)
    written: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)  # merged result adds nothing; left alone
    problems: list[tuple[str, str]] = field(default_factory=list)  # (file name, error)


@dataclass
class MirrorReport:
    copied: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    decisions: dict[CopyDecision, int] = field(default_factory=dict)
    large: list[LargeFile] = field(default_factory=list)   # held back; those copied on request are in `copied` too
    deleted: list[str] = field(default_factory=list)       # --sync: sent to the recycle bin
    kept_newer: list[str] = field(default_factory=list)    # --sync: newer target files left in place


class RootLocator(Protocol):
    def locate(self) -> Roots: ...


class OdtSelector(Protocol):
    def select(self, names: list[str]) -> set[str]: ...


class DatedStore(Protocol):
    def read(self, path: Path) -> DatedLines: ...
    def write(self, path: Path, data: DatedLines) -> None: ...


class LineMerger(Protocol):
    def merge(self, source: DatedLines, target: DatedLines, context: MergeContext | None = None) -> DatedLines: ...


class Backup(Protocol):
    def backup(self, target_path: Path, times: RunTimes) -> None: ...


class DirRules(Protocol):
    def prune(self, root: str, dirs: list[str]) -> list[str]: ...


class CopyDecider(Protocol):
    def decide(self, source: str, target: str) -> CopyDecision: ...


class ReportWriter(Protocol):
    def write(self, target_root: str, report: MirrorReport, times: RunTimes) -> None: ...


@dataclass(frozen=True)
class Components:
    """One object per seam; built by config.build_components."""
    locator: RootLocator
    selector: OdtSelector
    store: DatedStore
    merger: LineMerger
    backup: Backup
    dir_rules: DirRules
    decider: CopyDecider
    reporter: ReportWriter
