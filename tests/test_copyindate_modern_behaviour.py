"""Behaviour spec for the mass-file merge, profile `modern`: the same 14 cases as
test_copyindate_behaviour.py (profile `notebook`), with Ken's decisions of 2026-12-05:

- same entry: at most one significant word differs (with 3+ shared), OR similarity >= 0.95;
- a differing number/password-like word keeps both; a shared word moving 2+ places keeps both;
- a near-duplicate is resolved in favour of the newer file;
- text before the first date and bad date tags are kept; runs are repeatable.
"""
import os
from pathlib import Path

import pytest
from odf import teletype, text
from odf.opendocument import OpenDocumentText, load

from copyindate.config import Settings, build_components
from copyindate.interfaces import RunTimes
from copyindate.merge import merge_folder

TIMES = RunTimes.capture()
DAY, OTHER_DAY = "<3/1/2024>", "<3/2/2024>"
OLDER, NEWER = 1_700_000_000, 1_700_100_000   # file modification times


def words(n: int) -> str:
    return " ".join(f"w{chr(97 + i // 26)}{chr(97 + i % 26)}" for i in range(n))


def one_word_changed(entry: str) -> str:
    return entry.rsplit(" ", 1)[0] + " changed"


LONG, SHORT, TWENTY = words(25), words(10), words(20)


def write_odt(path: Path, paragraphs: list[str], mtime: int) -> None:
    doc = OpenDocumentText()
    for line in paragraphs:
        p = text.P()
        teletype.addTextToElement(p, line)
        doc.text.addElement(p)
    doc.save(str(path))
    os.utime(path, (mtime, mtime))


def paragraphs(path: Path) -> list[str]:
    return [teletype.extractText(p) for p in load(str(path)).getElementsByType(text.P)]


def run_merge(tmp_path: Path, source: list[str], target: list[str], newer: str = "source"):
    drive, local = tmp_path / "D", tmp_path / "C"
    drive.mkdir(exist_ok=True), local.mkdir(exist_ok=True)
    write_odt(drive / "scratch.odt", source, NEWER if newer == "source" else OLDER)
    write_odt(local / "scratch.odt", target, NEWER if newer == "target" else OLDER)
    return merge_again(tmp_path)


def merge_again(tmp_path: Path):
    parts = build_components(Settings(profile="modern", drive_root=str(tmp_path / "D")), TIMES)
    report = merge_folder(tmp_path / "D", tmp_path / "C", parts, TIMES, dry_run=False)
    return report, paragraphs(tmp_path / "C" / "scratch.odt")


@pytest.mark.parametrize("case, source, target, newer, expected", [
    ("1 identical", "Lunch with Sam.", "Lunch with Sam.", "source", ["Lunch with Sam."]),
    ("2 case and punctuation only, source newer", "Lunch with Sam.", "lunch  with sam", "source",
     ["Lunch with Sam."]),
    ("2 case and punctuation only, target newer", "Lunch with Sam.", "lunch  with sam", "target",
     ["lunch  with sam"]),
    ("3 one word changed, 25 words", LONG, one_word_changed(LONG), "source", [LONG]),
    ("4 one word changed, 10 words: now the same", SHORT, one_word_changed(SHORT), "source", [SHORT]),
    ("5 one word changed, 20 words: now the same", TWENTY, one_word_changed(TWENTY), "source", [TWENTY]),
    ("6 word order changes meaning: both kept", "dog bites man", "man bites dog", "source",
     ["dog bites man", "man bites dog"]),
    ("8 newer edit on the target wins", "draft " + LONG, "final " + LONG, "target", ["final " + LONG]),
    ("8 older edit on the target loses", "draft " + LONG, "final " + LONG, "source", ["draft " + LONG]),
    ("guard: a changed number keeps both", "Call Ann about lease 555-1234", "Call Ann about lease 555-1235",
     "target", ["Call Ann about lease 555-1234", "Call Ann about lease 555-1235"]),
])
def test_same_date_one_entry_each(tmp_path, case, source, target, newer, expected):
    _, result = run_merge(tmp_path, [DAY + source], [DAY + target], newer)
    assert result == [DAY + e for e in expected], case


def test_7_entry_deleted_on_source_stays_on_target(tmp_path):
    _, result = run_merge(tmp_path, [DAY + "Kept entry"], [DAY + "Kept entry", DAY + "Deleted on D"])
    assert result == [DAY + "Kept entry", DAY + "Deleted on D"]


def test_9_unrelated_first_entry_no_longer_matters(tmp_path):
    _, result = run_merge(tmp_path, [DAY + "zzz qqq", DAY + LONG], [DAY + one_word_changed(LONG)])
    assert result == [DAY + "zzz qqq", DAY + LONG]


def test_10_and_11_dates_on_one_side_only(tmp_path):
    _, result = run_merge(tmp_path, [OTHER_DAY + "Only on D"], [DAY + "Only on C"])
    assert result == [OTHER_DAY + "Only on D", DAY + "Only on C"]


def test_12_preamble_kept_when_file_rewritten(tmp_path):
    report, result = run_merge(tmp_path, [DAY + "Entry", OTHER_DAY + "New"], ["Title", DAY + "Entry"])
    assert report.written == ["scratch.odt"] and result == ["Title", OTHER_DAY + "New", DAY + "Entry"]


def test_13_bad_date_is_kept_as_text_and_file_still_merged(tmp_path):
    report, result = run_merge(tmp_path, [DAY + "Fine", "<13/45/2020>bad", OTHER_DAY + "New"], [DAY + "Fine"])
    assert report.problems == [] and report.written == ["scratch.odt"]
    # The bad tag's text joins the entry before it, so the target's plain "Fine" is a different entry.
    assert result == [OTHER_DAY + "New", DAY + "Fine\n<13/45/2020>bad", DAY + "Fine"]


def test_14_second_and_third_runs_change_nothing(tmp_path):
    source = [DAY + "Lunch with Sam.", DAY + LONG, DAY + "zzz qqq", OTHER_DAY + "Only on D"]
    target = [DAY + "lunch with sam", DAY + one_word_changed(LONG), DAY + "Only on C"]
    first, _ = run_merge(tmp_path, source, target)
    assert first.written == ["scratch.odt"]
    for _ in range(2):
        report, _ = merge_again(tmp_path)
        assert report.unchanged == ["scratch.odt"] and report.written == []
