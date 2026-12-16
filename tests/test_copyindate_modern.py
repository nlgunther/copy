"""The `modern` plugin set: matcher rules, merger, store, folder rules, decider, locator."""
import datetime
import os
from pathlib import Path

import pytest
from loguru import logger
from odf import teletype, text
from odf.opendocument import OpenDocumentText, load

from copyindate.interfaces import CopyDecision, DateWindow, MergeContext
from copyindate.modern import (EntryMatcher, ExactDirRules, MatchKind, MatchRules, ModernCopyDecider,
                               ModernMerger, ModernOdtStore, ModernSelector, StrictDriveLocator, _max_shift)

DAY = datetime.date(2024, 3, 1)
NOW = datetime.datetime(2026, 12, 5, 12)
matcher = EntryMatcher(MatchRules())


@pytest.fixture
def log_lines():
    lines = []
    handler = logger.add(lambda m: lines.append(str(m)), level="INFO")
    yield lines
    logger.remove(handler)


def words(n: int) -> str:
    """n distinct all-letter words (digits would count as sensitive): 'waa wab wac ...'."""
    return " ".join(f"w{chr(97 + i // 26)}{chr(97 + i % 26)}" for i in range(n))


# --- matcher ------------------------------------------------------------------------

@pytest.mark.parametrize("a, b, kind", [
    ("Lunch with Sam.", "lunch  with sam", MatchKind.IDENTICAL),
    (words(10), words(9) + " changed", MatchKind.NEAR_DUPLICATE),         # one significant word differs
    (words(20), words(19) + " changed", MatchKind.NEAR_DUPLICATE),        # D12 boundary no longer matters
    (words(10), words(9) + " 1999", MatchKind.KEPT_SENSITIVE),             # a number changed
    ("Lunch", "Dinner", MatchKind.DIFFERENT),                             # min_shared_words guard
    ("met the team at noon", "met the team at five", MatchKind.DIFFERENT),  # only 2 significant shared
    ("Call Ann about lease 555-1234", "Call Ann about lease 555-1235", MatchKind.KEPT_SENSITIVE),
    ("wifi password for cabin pa$$word", "wifi password for cabin pa$$wurd", MatchKind.KEPT_SENSITIVE),
    ("account at bank ACCT88213 opened", "account at bank ACCT88214 opened", MatchKind.KEPT_SENSITIVE),
    ("dog bites man in park", "man bites dog in park", MatchKind.KEPT_REORDERED),
    ("bought big red ball today", "bought red big ball today", MatchKind.NEAR_DUPLICATE),  # adjacent swap
    ("totally unrelated words here", "something else entirely now", MatchKind.DIFFERENT),
])
def test_matcher_kinds(a, b, kind):
    assert matcher.compare(a, b).kind is kind


def test_hyphenated_and_possessive_words_are_not_sensitive():
    assert matcher.compare("Sam's well-known cafe on Main", "Sam's well-known diner on Main").kind \
        is MatchKind.NEAR_DUPLICATE


def test_long_text_anomaly_flagged_when_score_rule_alone_matches():
    long = words(60)
    two_changed = " ".join(long.split()[:58] + ["xa", "xb"])
    c = matcher.compare(long, two_changed)
    assert c.kind is MatchKind.NEAR_DUPLICATE and c.long_text_anomaly and c.differing_words == 2


def test_rules_come_from_settings():
    strict = EntryMatcher(MatchRules(max_differing_words=0))
    assert strict.compare(words(10), words(9) + " changed").kind is MatchKind.DIFFERENT


def test_max_shift():
    assert _max_shift("dog bites man".split(), "man bites dog".split()) == 2
    assert _max_shift("big red ball".split(), "red big ball".split()) == 1


def test_mask_hides_sensitive_words_and_truncates():
    assert matcher.mask("PIN for safe is 4471 and the code ABC-99 is old") == "PIN for safe is *** and …"


# --- merger -------------------------------------------------------------------------

def merge(source, target, target_newer: bool):
    times = (1000.0, 2000.0) if target_newer else (2000.0, 1000.0)
    return ModernMerger(matcher).merge(source, target, MergeContext("f.odt", *times))


def test_newer_file_wins_a_near_duplicate():
    old, new = words(10), words(9) + " changed"
    assert merge({DAY: [old]}, {DAY: [new]}, target_newer=True) == {DAY: [new]}
    assert merge({DAY: [old]}, {DAY: [new]}, target_newer=False) == {DAY: [old]}


def test_order_is_deterministic_and_target_duplicates_collapse():
    source = {DAY: ["alpha beta gamma delta"]}
    target = {DAY: ["one two three four", "five six seven eight", "one two three four", "alpha beta gamma delta"]}
    assert merge(source, target, False) == {DAY: ["alpha beta gamma delta", "one two three four",
                                                  "five six seven eight"]}


def test_d14_case_is_recognised(log_lines):
    long = words(25)
    near = words(24) + " changed"
    assert merge({DAY: ["zzz qqq", long]}, {DAY: [near]}, False) == {DAY: ["zzz qqq", long]}


def test_kept_both_and_anomalies_are_logged_masked(log_lines):
    merge({DAY: ["Call Ann about lease 555-1234"]}, {DAY: ["Call Ann about lease 555-1235"]}, False)
    long = words(60)
    merge({DAY: [long]}, {DAY: [" ".join(long.split()[:58] + ["xa", "xb"])]}, False)
    text_ = "\n".join(log_lines)
    assert "kept both: a differing word looks like a number or password" in text_
    assert "555-123" not in text_ and "***" in text_
    assert "long-text anomaly, 2 words differ" in text_


# --- store --------------------------------------------------------------------------

def write_odt(path: Path, lines: list[str]) -> None:
    doc = OpenDocumentText()
    for line in lines:
        p = text.P()
        teletype.addTextToElement(p, line)
        doc.text.addElement(p)
    doc.save(str(path))


def read_paragraphs(path: Path) -> list[str]:
    return [teletype.extractText(p) for p in load(str(path)).getElementsByType(text.P)]


def test_store_keeps_preamble_and_bad_tags_as_text(tmp_path, log_lines):
    path = tmp_path / "f.odt"
    write_odt(path, ["My diary", "<3/1/2024>first", "<13/45/2020>not a date", "<3/2/24>two-digit year"])
    store = ModernOdtStore()
    parsed = store.parse(path)
    assert parsed.preamble == "My diary\n"
    assert parsed.entries == {DAY: ["first\n<13/45/2020>not a date\n"],
                              datetime.date(2024, 3, 2): ["two-digit year"]}
    assert any("not a valid m/d/y date" in line for line in log_lines)
    store.write(path, {**parsed.entries, datetime.date(2024, 3, 3): ["added"]})
    assert read_paragraphs(path)[:2] == ["My diary", "<3/3/2024>added"]
    assert not list(tmp_path.glob(".~*"))  # temp file replaced the original


def test_selector_reads_its_pattern():
    assert ModernSelector(".odt", r"(?i)\d{3}\d+|copy").select(["a.odt", "a 2024.odt", "x.txt"]) == {"a.odt"}


# --- folder rules, decider, locator --------------------------------------------------

def test_exact_dir_rules():
    rules = ExactDirRules(exclude=[".git", "venv"], shallow=["Downloads"], keep=["Kindle"])
    assert rules.prune("/d/PortFiles", [".git", "src", "VENV", ".gitlab"]) == ["src", ".gitlab"]
    assert rules.prune("/d/MyDownloadsBackup", ["a"]) == ["a"]            # no substring match (D3)
    assert rules.prune("/d/Downloads", ["a"]) == []
    assert rules.prune("/d/Kindle/Downloads", ["a"]) == ["a"]


def set_mtime(path: Path, when: datetime.datetime) -> None:
    os.utime(path, (when.timestamp(), when.timestamp()))


def test_modern_decider(tmp_path):
    decider = ModernCopyDecider(NOW, DateWindow(datetime.date(2020, 1, 1), datetime.date(2026, 6, 30)),
                                ["*.eml"], tolerance=2)
    src, tgt = tmp_path / "s.txt", tmp_path / "t.txt"
    src.write_text("s"), tgt.write_text("t")
    t0 = datetime.datetime(2025, 1, 1, 12)
    set_mtime(src, t0), set_mtime(tgt, t0 - datetime.timedelta(seconds=1))
    assert decider.decide(str(src), str(tgt)) is CopyDecision.SKIP_UP_TO_DATE     # within 2 s
    set_mtime(tgt, t0 - datetime.timedelta(seconds=3))
    assert decider.decide(str(src), str(tgt)) is CopyDecision.COPY_STALE
    set_mtime(src, datetime.datetime(2026, 7, 1))
    assert decider.decide(str(src), str(tgt)) is CopyDecision.SKIP_TOO_NEW
    mail = tmp_path / "Note.EML"
    mail.write_text("m")
    assert decider.decide(str(mail), str(tgt)) is CopyDecision.SKIP_RULE


def test_strict_locator(tmp_path):
    drives = [tmp_path / d for d in "CDE"]
    for d in drives[1:]:
        (d / "PortFiles").mkdir(parents=True)
    with pytest.raises(LookupError, match="Expected one drive"):
        StrictDriveLocator("home", candidates=[str(d) for d in drives]).locate()
    assert StrictDriveLocator("home", candidates=[str(drives[1])]).locate().drive == str(drives[1])


# --- legacy backup ------------------------------------------------------------------

def _odt(path: Path, paragraphs: list[str]) -> None:
    doc = OpenDocumentText()
    for line in paragraphs:
        paragraph = text.P()
        teletype.addTextToElement(paragraph, line)
        doc.text.addElement(paragraph)
    doc.save(str(path))


def _merge_once(tmp_path: Path, now: datetime.datetime):
    from copyindate.config import Settings, build_components
    from copyindate.interfaces import RunTimes
    from copyindate.merge import merge_folder
    times = RunTimes(now=now, today=now.date())
    parts = build_components(Settings(profile="modern", components={"backup": "legacy-folder"}, after=None), times)
    return merge_folder(tmp_path / "s", tmp_path / "t", parts, times, dry_run=False)


def test_legacy_backup_keeps_preamble_and_never_reuses_a_name(tmp_path):
    (tmp_path / "s").mkdir(), (tmp_path / "t").mkdir()
    _odt(tmp_path / "t" / "info.odt", ["Header text", "<1/1/2024>old entry in the target"])
    _odt(tmp_path / "s" / "info.odt", ["<1/2/2024>first new entry from the source"])
    _merge_once(tmp_path, NOW)
    assert ModernOdtStore().parse(tmp_path / "t" / "info.odt").preamble.strip() == "Header text"
    _odt(tmp_path / "s" / "info.odt", ["<1/3/2024>second new entry from the source"])
    _merge_once(tmp_path, NOW + datetime.timedelta(hours=1))
    assert sorted(p.name for p in (tmp_path / "t" / "legacy").iterdir()) == [
        "info_2026_12_05.odt", "info_2026_12_05_130000.odt"]


def test_failed_unique_copy_is_a_problem_not_a_crash(tmp_path, monkeypatch):
    import shutil
    (tmp_path / "s").mkdir(), (tmp_path / "t").mkdir()
    _odt(tmp_path / "s" / "new.odt", ["<1/2/2024>entry"])
    monkeypatch.setattr(shutil, "copy2", lambda *a: (_ for _ in ()).throw(PermissionError("locked")))
    report = _merge_once(tmp_path, NOW)
    assert report.copied_unique == [] and report.problems[0][0] == "new.odt"
