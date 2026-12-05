"""Behaviour spec for the mass-file merge, profile `notebook`, direction drive -> local.

Each test is one hand-checkable case: an entry on the source (D:) side, an
entry on the target (C:) side for the same date, and what the target file
holds after the run. Real .odt files go through merge_folder, as in a run.

Cases marked SURPRISE are where the notebook's rules may not match intent;
the `modern` profile is to decide them deliberately. Each expected result here
is the notebook's, so a test that fails after a change shows a change of behaviour.
"""
from pathlib import Path

import pytest
from odf import teletype, text
from odf.opendocument import OpenDocumentText, load

from copyindate.config import Settings, build_components
from copyindate.interfaces import RunTimes
from copyindate.merge import merge_folder

TIMES = RunTimes.capture()
DAY = "<3/1/2024>"
OTHER_DAY = "<3/2/2024>"


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def one_word_changed(entry: str) -> str:
    return entry.rsplit(" ", 1)[0] + " changed"


LONG = words(25)            # 24 of 25 shared after one change: 0.96, a near-duplicate
SHORT = words(10)           # 9 of 10: 0.90, counts as different
TWENTY = words(20)          # 19 of 20: 0.9499999999999998, counts as different (D12)


def write_odt(path: Path, paragraphs: list[str]) -> None:
    doc = OpenDocumentText()
    for line in paragraphs:
        p = text.P()
        teletype.addTextToElement(p, line)
        doc.text.addElement(p)
    doc.save(str(path))


def paragraphs(path: Path) -> list[str]:
    return [teletype.extractText(p) for p in load(str(path)).getElementsByType(text.P)]


def run_merge(tmp_path: Path, source: list[str], target: list[str]):
    """scratch.odt on both sides, one merge run; returns (report, target paragraphs)."""
    drive, local = tmp_path / "D", tmp_path / "C"
    drive.mkdir(), local.mkdir()
    write_odt(drive / "scratch.odt", source)
    write_odt(local / "scratch.odt", target)
    parts = build_components(Settings(drive_root=str(drive)), TIMES)
    report = merge_folder(drive, local, parts, TIMES, dry_run=False)
    return report, paragraphs(local / "scratch.odt")


# 1-6, 8: one entry each side, same date --------------------------------------------

@pytest.mark.parametrize("case, source, target, expected", [
    ("1 identical", "Lunch with Sam.", "Lunch with Sam.", ["Lunch with Sam."]),
    ("2 case and punctuation only", "Lunch with Sam.", "lunch  with sam", ["Lunch with Sam."]),
    ("3 one word changed, 25 words", LONG, one_word_changed(LONG), [LONG]),
    ("4 SURPRISE one word changed, 10 words", SHORT, one_word_changed(SHORT),
     [SHORT, one_word_changed(SHORT)]),
    ("5 SURPRISE one word changed, exactly 20 words (D12)", TWENTY, one_word_changed(TWENTY),
     [TWENTY, one_word_changed(TWENTY)]),
    ("6 SURPRISE word order ignored", "dog bites man", "man bites dog", ["dog bites man"]),
    ("8 SURPRISE newer edit on the target loses", "draft " + LONG, "final " + LONG, ["draft " + LONG]),
])
def test_same_date_one_entry_each(tmp_path, case, source, target, expected):
    report, result = run_merge(tmp_path, [DAY + source], [DAY + target])
    assert result == [DAY + e for e in expected], case
    assert report.unchanged == (["scratch.odt"] if case.startswith("1") else [])


def test_7_entry_deleted_on_source_stays_on_target(tmp_path):
    _, result = run_merge(tmp_path, [DAY + "Kept entry"], [DAY + "Kept entry", DAY + "Deleted on D"])
    assert result == [DAY + "Kept entry", DAY + "Deleted on D"]


def test_9_surprise_d14_unrelated_first_entry_keeps_near_duplicate(tmp_path):
    # The first source entry shares no words with the candidate, so every score
    # is truncated to an int and 0.96 becomes 0: the near-duplicate is added.
    _, result = run_merge(tmp_path, [DAY + "zzz qqq", DAY + LONG], [DAY + one_word_changed(LONG)])
    assert result == [DAY + "zzz qqq", DAY + LONG, DAY + one_word_changed(LONG)]


def test_9_control_without_unrelated_entry_drops_near_duplicate(tmp_path):
    _, result = run_merge(tmp_path, [DAY + LONG], [DAY + one_word_changed(LONG)])
    assert result == [DAY + LONG]


def test_10_date_only_on_target_is_kept(tmp_path):
    _, result = run_merge(tmp_path, [OTHER_DAY + "Source day"], [DAY + "Target-only day"])
    assert result == [OTHER_DAY + "Source day", DAY + "Target-only day"]  # newest date first


def test_11_date_only_on_source_is_added(tmp_path):
    _, result = run_merge(tmp_path, [DAY + "Old", OTHER_DAY + "New day"], [DAY + "Old"])
    assert result == [OTHER_DAY + "New day", DAY + "Old"]


def test_12_preamble_kept_when_file_unchanged(tmp_path):
    report, result = run_merge(tmp_path, [DAY + "Entry"], ["Title", DAY + "Entry"])
    assert report.unchanged == ["scratch.odt"] and result == ["Title", DAY + "Entry"]


def test_12_surprise_preamble_lost_when_file_rewritten(tmp_path):
    report, result = run_merge(tmp_path, [DAY + "Entry", OTHER_DAY + "New"], ["Title", DAY + "Entry"])
    assert report.written == ["scratch.odt"] and result == [OTHER_DAY + "New", DAY + "Entry"]  # D10


def test_13_bad_date_skips_whole_file(tmp_path):
    report, result = run_merge(tmp_path, [DAY + "Fine", "<13/45/2020>bad"], [DAY + "Target"])
    assert [name for name, _ in report.problems] == ["scratch.odt"]
    assert result == [DAY + "Target"]  # untouched


def test_14_second_run_changes_nothing(tmp_path):
    source = [DAY + "Lunch with Sam.", DAY + LONG, OTHER_DAY + "Only on D"]
    target = [DAY + "lunch with sam", DAY + "Only on C"]
    run_merge(tmp_path, source, target)
    parts = build_components(Settings(drive_root=str(tmp_path / "D")), TIMES)
    report = merge_folder(tmp_path / "D", tmp_path / "C", parts, TIMES, dry_run=False)
    assert report.unchanged == ["scratch.odt"] and report.written == []
