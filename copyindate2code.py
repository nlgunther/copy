#!/usr/bin/env python
"""
copyindate2code — two backups between a USB drive and a local machine.

1. MERGE of date-tagged "mass" .odt files.  Each paragraph starts with a
   ``<M/D/YYYY>`` tag.  Unique source files are copied across; for files present
   on both sides, a target story is added to the source's stories for that date
   only if it is not already there (exact match after stripping punctuation, then
   cosine similarity below ``--similarity-threshold``).  The merged result is
   written to the target.
2. ONE-WAY CONDITIONAL SYNC of several top-level folders to the same-named
   folders on the other side, copying only stale files, with exclude / shallow /
   keep folder rules, a file-extension skip pattern, a mtime cutoff and a
   future-mtime guard.

Settings come from built-in defaults < YAML config file < command line.

Examples:
    python copyindate2code.py --from-usb                  # USB -> local
    python copyindate2code.py --no-from-usb --save-legacy # local -> USB, archive old targets
    python copyindate2code.py --usb-root E:\\ --cutoff 2021-01-01 --config my.yml

    # copy_config.yml
    from_usb: false
    exclude_dirs: [Thumbs.db, PWPWeb]
"""
import argparse
import math
import os
import re
import shutil
import sys
from collections import defaultdict
from dataclasses import dataclass, field, fields
from datetime import date, datetime
from typing import Any

import yaml
from dateutil.parser import parse as parse_date
from loguru import logger
from odf import teletype, text
from odf.opendocument import OpenDocumentText, load
from odf.text import P

DEFAULT_CONFIG_NAME = "copy_config.yml"
LEGACY_CONFIG_KEYS = {"gdrive"}  # used by the old notebook to locate helper libraries
DATE_TAG = re.compile(r"<\d+\W\d+\W\d+>")


# --------------------------------------------------------------------------- #
# Settings: every former notebook constant lives here, once.
# --------------------------------------------------------------------------- #
def _opt(default: Any, help: str) -> Any:
    return field(default=default, metadata={"help": help})


@dataclass(frozen=True)
class Settings:
    from_usb: bool = _opt(True, "copy USB -> local (--no-from-usb reverses to local -> USB)")
    windows: bool = _opt(os.name == "nt", "locate the USB drive via Windows drive letters")
    save_legacy: bool = _opt(False, "move each merged target file into <target>/legacy before overwriting")
    usb_root: str | None = _opt(None, "USB root folder (the one containing PortFiles); auto-detected if omitted")
    local_root: str = _opt(".", "local root folder (the one containing PortFiles)")
    top_dirs: tuple = _opt(("PortFiles", "Downloads", ".ipynb_checkpoints"),
                           "top-level folders to sync; the first holds the mass files")
    mass_files_subpath: str = _opt(os.path.join("NLGFiles", "NLGMassFiles"),
                                   "mass-files folder, relative to the first top-level folder")
    mass_file_ignore_pattern: str = _opt(r"(?i)\d{4,}|copy",
                                         "regex; .odt files whose names match are not merged (dated files, copies)")
    similarity_threshold: float = _opt(0.95, "stories at least this similar (0-1) count as duplicates")
    cutoff: str = _opt("2020-01-01", "ISO date; source files modified earlier are not synced ('' disables)")
    exclude_dirs: tuple = _opt(
        ("System Volume Information", "RECYCLE.BIN", "Recycled", "Thumbs.db",
         "NLGMassFiles", "PWPWeb", "PWPWebdup", "FamilyWeb"),
        "folder names never entered during the sync")
    shallow_dirs: tuple = _opt(("Downloads", "Holidays", ".ipynb_checkpoints", "NLGMassFiles"),
                               "case-insensitive regexes on folder name; only their top-level files are synced")
    keep_dirs: tuple = _opt(("Kindle",), "case-insensitive regexes on the full path; overrides --shallow-dirs")
    skip_extension_pattern: str = _opt(r"\.eml$|venv", "regex tested against each file's extension; matches are skipped")
    preview_count: int = _opt(5, "how many file names to show in previews")
    log_level: str = _opt("INFO", "loguru level: DEBUG, INFO, WARNING, ...")

    @property
    def cutoff_time(self) -> datetime | None:
        return datetime.fromisoformat(self.cutoff) if self.cutoff else None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     epilog="Unset options fall back to the config file, then built-in defaults.")
    parser.add_argument("--config", help=f"YAML settings file (default: ./{DEFAULT_CONFIG_NAME} if present)")
    for f in fields(Settings):
        flag = "--" + f.name.replace("_", "-")
        help_text = f"{f.metadata['help']} [default: {f.default}]"
        kind = type(f.default)
        if kind is bool:
            parser.add_argument(flag, action=argparse.BooleanOptionalAction, default=None, help=help_text)
        elif kind is tuple:
            parser.add_argument(flag, nargs="*", default=None, help=help_text)
        else:
            parser.add_argument(flag, type=str if f.default is None else kind, default=None, help=help_text)
    return parser


def load_config(path: str | None) -> dict:
    """Return settings from a YAML file; a missing *default* file is fine, a missing explicit one is not."""
    explicit = path is not None
    path = path or DEFAULT_CONFIG_NAME
    if not os.path.isfile(path):
        if explicit:
            raise FileNotFoundError(f"Config file not found: {path}")
        return {}
    with open(path, encoding="utf-8") as fh:
        config = yaml.safe_load(fh) or {}
    unknown = set(config) - {f.name for f in fields(Settings)} - LEGACY_CONFIG_KEYS
    if unknown:
        raise ValueError(f"Unknown keys in {path}: {sorted(unknown)}")
    return {k: v for k, v in config.items() if k not in LEGACY_CONFIG_KEYS}


def resolve_settings(args: argparse.Namespace) -> Settings:
    """Merge defaults < config file < command line (an unset CLI option is None)."""
    values = load_config(args.config)
    values.update({f.name: getattr(args, f.name) for f in fields(Settings) if getattr(args, f.name) is not None})
    values = {k: tuple(v) if isinstance(v, list) else v for k, v in values.items()}
    return Settings(**values)


# --------------------------------------------------------------------------- #
# Locating directories
# --------------------------------------------------------------------------- #
def find_usb_root(windows: bool, folder: str) -> str:
    """
    Return the root that contains ``folder`` on a removable drive.

    Example:
        find_usb_root(True, "PortFiles")   # -> "E:\\"
        find_usb_root(False, "PortFiles")  # -> "/run/media/ken/PortFiles"
    """
    if windows:
        import win32api  # Windows-only dependency, so imported lazily
        drives = [d for d in win32api.GetLogicalDriveStrings().split("\x00") if d]
        candidates = [d for d in drives if os.path.isdir(os.path.join(d, folder))]
    else:
        # Linux mounts USB drives two levels below /run/media (user/label).
        candidates = [os.path.join("/run/media", user, label)
                      for user in _subdirs("/run/media") for label in _subdirs(os.path.join("/run/media", user))
                      if os.path.isdir(os.path.join("/run/media", user, label, folder))]
    if not candidates:
        raise FileNotFoundError(f"No USB drive containing '{folder}' found; pass --usb-root")
    logger.info("Found USB with {}: {}", folder, candidates[0])
    return candidates[0]


def _subdirs(path: str) -> list[str]:
    return [d for d in os.listdir(path) if os.path.isdir(os.path.join(path, d))] if os.path.isdir(path) else []


@dataclass(frozen=True)
class SyncPlan:
    mass_dirs: tuple[str, str]                   # (source, target)
    dir_pairs: tuple[tuple[str, str], ...]       # (source, target) for each top-level folder


def build_plan(cfg: Settings) -> SyncPlan:
    usb = cfg.usb_root or find_usb_root(cfg.windows, cfg.top_dirs[0])
    src_root, tgt_root = (usb, cfg.local_root) if cfg.from_usb else (cfg.local_root, usb)

    def under(root: str, *parts: str) -> str:
        return os.path.normpath(os.path.join(root, *parts))

    mass = (under(src_root, cfg.top_dirs[0], cfg.mass_files_subpath),
            under(tgt_root, cfg.top_dirs[0], cfg.mass_files_subpath))
    pairs = tuple((under(src_root, d), under(tgt_root, d)) for d in cfg.top_dirs)
    plan = SyncPlan(mass, pairs)
    for directory in (*plan.mass_dirs, *(d for pair in pairs for d in pair)):
        if not os.path.isdir(directory):
            raise NotADirectoryError(f"Not a directory: {directory}")
    logger.info("SOURCE mass files: {}; TARGET mass files: {}", *plan.mass_dirs)
    return plan


# --------------------------------------------------------------------------- #
# Part 1: merge date-tagged .odt files
# --------------------------------------------------------------------------- #
def similarity(first: list[str], second: list[str]) -> float:
    """
    Cosine similarity of two token collections viewed as 0/1 vectors (case-insensitive).

    Example:
        similarity("hi".split(), "hi ho".split())   # -> 0.7071... (1/sqrt(2))
        similarity([], "hi ho".split())             # -> 0.0
    """
    a, b = {t.lower() for t in first}, {t.lower() for t in second}
    shared = len(a & b)
    return shared / (math.sqrt(len(a)) * math.sqrt(len(b))) if shared else 0.0


def squash(story: str) -> str:
    """Key for exact-duplicate detection: letters and digits only, lower-case."""
    return re.sub(r"\W", "", str(story).strip()).lower()


def tokenize(story: str) -> list[str]:
    """Lower-case words with a leading ``<tag>`` and punctuation removed, e.g. '<9/1/2020> Hi, you!' -> ['hi','you']."""
    cleaned = re.sub(r"^\s*<.{1,20}>|[^\w ]", " ", str(story).strip().lower())
    return re.sub(r"\s+", " ", cleaned).strip().split()


def parse_stories(raw_text: str) -> dict[date, list[str]]:
    """
    Split text on ``<M/D/YYYY>`` tags into {date: [story, ...]}; text before the first tag is dropped.

    Example:
        parse_stories("<1/2/2020>a<1/2/2020>b<1/3/2020>c")
        # -> {date(2020,1,2): ['a','b'], date(2020,1,3): ['c']}
    """
    stories = defaultdict(list)
    for tag, body in zip(DATE_TAG.findall(raw_text), DATE_TAG.split(raw_text)[1:]):
        stories[parse_date(tag.strip()[1:-1]).date()].append(body)
    return stories


def read_stories(path: str) -> dict[date, list[str]]:
    doc = load(path)
    return parse_stories("\n".join(teletype.extractText(p) for p in doc.getElementsByType(text.P)))


def write_stories(path: str, stories: dict[date, list[str]]) -> None:
    """Write one paragraph per story, newest date first, each prefixed with its ``<M/D/YYYY>`` tag so it can be re-parsed."""
    doc = OpenDocumentText()
    for day, day_stories in sorted(stories.items(), reverse=True):
        tag = f"<{day.month}/{day.day}/{day.year}>"
        for story in (s for s in day_stories if s.strip()):
            para = P()
            teletype.addTextToElement(para, tag + re.sub(r"\n+", "\n", story.strip()))
            doc.text.addElement(para)
    doc.save(path)


def novel_stories(src_stories: list[str], tgt_stories: list[str], threshold: float) -> list[str]:
    """Target stories that match no source story exactly (after squash) and none at similarity >= threshold."""
    seen = {squash(s) for s in src_stories}
    unseen = [s for key, s in {squash(s): s for s in tgt_stories}.items() if key not in seen]
    src_tokens = [tokenize(s) for s in src_stories]
    return [s for s in unseen if all(similarity(t, tokenize(s)) < threshold for t in src_tokens)]


def merge_story_dicts(src: dict, tgt: dict, threshold: float) -> dict:
    """
    Source-authoritative merge: source dates keep their stories plus any novel target stories;
    dates only in the target are added whole.
    """
    merged = {day: list(stories) for day, stories in src.items()}
    for day in src.keys() & tgt.keys():
        added = novel_stories(src[day], tgt[day], threshold)
        if added:
            logger.debug("{}: adding {}", day, added)
            merged[day].extend(added)
    merged.update({day: stories for day, stories in tgt.items() if day not in src})
    return merged


def list_mass_files(directory: str, ignore_pattern: str) -> set[str]:
    return {n for n in os.listdir(directory)
            if os.path.splitext(n)[-1] == ".odt" and not re.search(ignore_pattern, n)}


def archive_to_legacy(target_dir: str, filenames: list[str], today: date) -> None:
    """Move ``name.odt`` to ``<target_dir>/legacy/name_YYYY_MM_DD.odt``; a failed move is logged and skipped."""
    legacy_dir = os.path.join(target_dir, "legacy")
    os.makedirs(legacy_dir, exist_ok=True)
    stamp = today.strftime("%Y_%m_%d")
    for name in filenames:
        stem, ext = os.path.splitext(name)
        try:
            os.rename(os.path.join(target_dir, name), os.path.join(legacy_dir, f"{stem}_{stamp}{ext}"))
        except (FileExistsError, FileNotFoundError) as exc:
            logger.warning("Could not archive {}: {}", name, exc)


def merge_mass_files(src_dir: str, tgt_dir: str, cfg: Settings, today: date) -> list[str]:
    """Copy source-only files, merge common ones into the target; return names that failed to merge."""
    src_names, tgt_names = (list_mass_files(d, cfg.mass_file_ignore_pattern) for d in (src_dir, tgt_dir))
    unique, common = sorted(src_names - tgt_names), sorted(src_names & tgt_names)
    logger.info("{} unique source files (e.g. {}); {} common files (e.g. {})",
                len(unique), unique[:cfg.preview_count], len(common), common[:cfg.preview_count])
    for name in unique:
        shutil.copy2(os.path.join(src_dir, name), os.path.join(tgt_dir, name))

    merged, failed = {}, []
    for name in common:
        try:
            src, tgt = (read_stories(os.path.join(d, name)) for d in (src_dir, tgt_dir))
            merged[name] = merge_story_dicts(src, tgt, cfg.similarity_threshold)
        except Exception as exc:  # one unreadable file must not stop the rest
            logger.error("Could not merge {}: {}", name, exc)
            failed.append(name)
    if cfg.save_legacy:  # only files we are about to rewrite, so a failed merge never loses its target
        archive_to_legacy(tgt_dir, list(merged), today)
    for name, stories in merged.items():
        write_stories(os.path.join(tgt_dir, name), stories)
    logger.info("Merged {} files; {} failed: {}", len(merged), len(failed), failed)
    return failed


# --------------------------------------------------------------------------- #
# Part 2: one-way conditional sync
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class CopyRules:
    exclude: frozenset
    shallow: tuple          # compiled case-insensitive regexes
    keep: tuple
    skip_extension: re.Pattern
    cutoff: datetime | None
    run_start: datetime

    @classmethod
    def from_settings(cls, cfg: Settings, run_start: datetime) -> "CopyRules":
        compile_all = lambda patterns: tuple(re.compile(p, re.IGNORECASE) for p in patterns)
        return cls(frozenset(cfg.exclude_dirs), compile_all(cfg.shallow_dirs), compile_all(cfg.keep_dirs),
                   re.compile(cfg.skip_extension_pattern), cfg.cutoff_time, run_start)


def mtime(path: str) -> datetime:
    return datetime.fromtimestamp(os.path.getmtime(path))


def should_copy(src: str, tgt: str, rules: CopyRules) -> bool:
    """
    True if ``src`` should overwrite ``tgt``: not a skipped extension, not modified after the run
    started (clock-skew guard), not older than the cutoff, and missing or older at the target.
    """
    if rules.skip_extension.search(os.path.splitext(src)[-1]):
        return False
    src_time = mtime(src)
    if src_time > rules.run_start:
        return False
    if rules.cutoff and rules.cutoff > src_time:
        return False
    return not os.path.isfile(tgt) or mtime(tgt) < src_time


def copy_tree(src_dir: str, tgt_dir: str, rules: CopyRules) -> tuple[list[str], list[str]]:
    """Copy stale files from ``src_dir`` into the same relative place in ``tgt_dir``; return (copied, problems) log lines."""
    copied, problems = [], []
    for root, dirs, files in os.walk(src_dir):
        dirs[:] = [d for d in dirs if d not in rules.exclude]
        folder = os.path.basename(root)
        if any(p.search(folder) for p in rules.shallow) and not any(p.search(root) for p in rules.keep):
            logger.info("Only copying top of {} from {}", folder, root)
            dirs[:] = []
        tgt_root = os.path.normpath(os.path.join(tgt_dir, os.path.relpath(root, src_dir)))
        for name in files:
            src, tgt = os.path.join(root, name), os.path.join(tgt_root, name)
            if not should_copy(src, tgt, rules):
                continue
            try:
                os.makedirs(tgt_root, exist_ok=True)  # whole path, not just one level
                shutil.copy2(src, tgt)
                copied.append(f"source: {src}; target: {tgt}")
            except Exception as exc:  # keep going; record the failure
                problems.append(f"source: {src}; target: {tgt} {exc}")
    return copied, problems


def sync_directories(pairs: tuple, rules: CopyRules, today: date) -> None:
    stamp = today.strftime("%Y_%m_%d")
    for src_dir, tgt_dir in pairs:
        logger.info("Copying from {} to {}", src_dir, tgt_dir)
        copied, problems = copy_tree(src_dir, tgt_dir, rules)
        logger.info("{}: {} copied, {} problems", src_dir, len(copied), len(problems))
        for label, lines in (("copied", copied), ("problems", problems)):
            if lines:
                with open(os.path.join(tgt_dir, f"{label}_{stamp}.txt"), "w", encoding="utf-8") as fh:
                    fh.write("\n".join(lines))


# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    cfg = resolve_settings(build_parser().parse_args(argv))
    logger.remove()
    logger.add(sys.stderr, level=cfg.log_level.upper())
    plan = build_plan(cfg)  # validates every directory before anything is written
    today = date.today()
    merge_mass_files(*plan.mass_dirs, cfg, today)
    logger.info("Excluding {}; shallow copy only {}; full copy {}", cfg.exclude_dirs, cfg.shallow_dirs, cfg.keep_dirs)
    sync_directories(plan.dir_pairs, CopyRules.from_settings(cfg, datetime.now()), today)
    return 0


if __name__ == "__main__":
    sys.exit(main())
