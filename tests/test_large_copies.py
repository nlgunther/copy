"""The copy limit: large files are held back, listed, then copied only if asked for."""
import datetime
import os
from pathlib import Path

import pytest

import copyindate.sync as sync_module
from copyindate.bigfiles import GB
from copyindate.cli import main
from copyindate.config import Settings, load_settings
from copyindate.interfaces import LargeFile, RunTimes
from copyindate.large_copies import ask_large, select_large, split_answer
from copyindate.pipeline import MASS_KEY, run

TIMES = RunTimes(now=datetime.datetime(2026, 12, 5, 12), today=datetime.date(2026, 12, 5))
WHEN = datetime.datetime(2025, 1, 1).timestamp()
MASS = Path("PortFiles/NLGFiles/NLGMassFiles")
LIMIT_GB = 1000 / GB      # 1000 bytes, so the tests really copy "large" files


def put(path: Path, size: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    os.utime(path, (WHEN, WHEN))
    return path


@pytest.fixture
def machines(tmp_path):
    drive, local = tmp_path / "D", tmp_path / "C"
    for root in (drive, local):
        for folder in (MASS, Path("Downloads"), Path(".ipynb_checkpoints")):
            (root / folder).mkdir(parents=True)
    put(drive / "PortFiles/small.txt", 999)
    put(drive / "PortFiles/docsearch", 1000)
    put(drive / "PortFiles/sub/video.mp4", 3000)
    put(drive / "Downloads/setup.exe", 2000)
    return drive, local


def settings(drive: Path, local: Path, **changes) -> Settings:
    return Settings(**{"profile": "modern", "drive_root": str(drive), "local_root": str(local),
                       "log_dir": str(drive.parent / "logs"), "large_gb": LIMIT_GB, **changes})


def held_names(report) -> list[str]:
    return sorted(Path(f.source).name for m in report.mirrors.values() for f in m.large)


# --- reading the answer -----------------------------------------------------------------

HELD = [LargeFile(rf"C:\Data\{p}", rf"D:\Data\{p}", 6 * GB) for p in
        ("big.zip", r"old\big.zip", "Video 1.mp4", "a, b.iso")]


def test_split_answer():
    assert split_answer('a.zip, b c.zip ;"d, e.iso"') == ["a.zip", "b c.zip", "d, e.iso"]
    assert split_answer(r'"C:\x\a.zip" "C:\x\b.zip"') == [r"C:\x\a.zip", r"C:\x\b.zip"]
    assert split_answer("  ,, ") == []


@pytest.mark.parametrize("answer, expected", [
    ("", []),
    ("video 1.MP4", [2]),
    (r"C:\Data\big.zip", [0]),
    (r"old\big.zip, C:/Data/Video 1.mp4", [1, 2]),
    ('"a, b.iso"', [3]),
    ("Video 1.mp4, video 1.mp4", [2]),
])
def test_select_by_name_or_path(answer, expected):
    selection = select_large(HELD, answer)
    assert selection.is_clear and selection.chosen == [HELD[i] for i in expected]


def test_select_reports_unknown_and_ambiguous_names():
    selection = select_large(HELD, "big.zip, ig.zip")     # two big.zip; part of a name is no match
    assert selection.ambiguous == ["big.zip"] and selection.unmatched == ["ig.zip"]


def test_ask_repeats_until_clear_and_takes_no_answer_as_none():
    replies = ["big.zip", "nope", r"old\big.zip"]
    assert ask_large(HELD, read=lambda prompt: replies.pop(0)) == [HELD[1]]
    assert replies == []
    assert ask_large(HELD, read=lambda prompt: "") == []

    def closed(prompt):
        raise EOFError
    assert ask_large(HELD, read=closed) == []


# --- in a run ---------------------------------------------------------------------------

def test_dry_run_lists_large_files_and_never_asks(machines):
    def must_not_ask(held):
        raise AssertionError("asked in a dry run")
    report = run(settings(*machines), dry_run=True, times=TIMES, choose_large=must_not_ask)
    assert held_names(report) == ["docsearch", "setup.exe", "video.mp4"]
    assert len(report.mirrors["PortFiles"].copied) == 1


def test_chosen_files_are_copied_after_everything_else(machines):
    drive, local = machines

    def choose(held):
        assert (local / "PortFiles/small.txt").exists()      # the ordinary copies are done
        assert not (local / "PortFiles/sub/video.mp4").exists()
        return select_large(held, "video.mp4").chosen
    report = run(settings(drive, local), dry_run=False, times=TIMES, choose_large=choose)
    assert (local / "PortFiles/sub/video.mp4").stat().st_size == 3000
    assert not (local / "PortFiles/docsearch").exists() and not (local / "Downloads/setup.exe").exists()
    assert report.problem_count == 0

    logs = drive.parent / "logs"
    copied = next(logs.glob("*_PortFiles_copied.txt")).read_text()
    assert "small.txt" in copied and "video.mp4" in copied and "docsearch" not in copied
    assert "docsearch" in next(logs.glob("*_PortFiles_large.txt")).read_text()


def test_without_a_prompt_large_files_stay_uncopied(machines):
    drive, local = machines
    run(settings(drive, local), dry_run=False, times=TIMES)
    assert (local / "PortFiles/small.txt").exists() and not (local / "PortFiles/docsearch").exists()


def test_up_to_date_large_files_are_not_mentioned(machines):
    drive, local = machines
    put(local / "PortFiles/docsearch", 1000)
    assert "docsearch" not in held_names(run(settings(drive, local), times=TIMES))


def test_failed_copy_of_a_chosen_file_is_a_problem(machines, monkeypatch):
    import copyindate.mirror as mirror

    real_copy = mirror.shutil.copy2

    def full_disk(source, target):
        if source.endswith("docsearch"):
            raise OSError(112, "There is not enough space on the disk")
        return real_copy(source, target)
    monkeypatch.setattr(mirror.shutil, "copy2", full_disk)
    report = run(settings(*machines), dry_run=False, times=TIMES,
                 choose_large=lambda held: select_large(held, "docsearch").chosen)
    assert report.problem_count == 1


def test_sync_and_filecopy_hold_back_too(machines, monkeypatch):
    drive, local = machines
    put(drive / MASS / "Diary.odt", 1500)
    monkeypatch.setattr(sync_module, "recycle", lambda *a: None)
    report = run(settings(drive, local), mode="filecopy", times=TIMES)
    assert [Path(f.source).name for f in report.mirrors[MASS_KEY].large] == ["Diary.odt"]
    run(settings(drive, local), dry_run=False, mode="sync", times=TIMES, confirm=lambda q: True,
        choose_large=lambda held: select_large(held, "Diary.odt").chosen)
    assert (local / MASS / "Diary.odt").exists() and not (local / "PortFiles/docsearch").exists()


def test_cancelled_sync_does_not_ask(machines):
    def must_not_ask(held):
        raise AssertionError("asked after a cancelled sync")
    assert run(settings(*machines), dry_run=False, mode="sync", times=TIMES, confirm=lambda q: False,
               choose_large=must_not_ask).cancelled


# --- the setting ------------------------------------------------------------------------

def test_limit_defaults_to_5_gb_and_must_be_positive(tmp_path):
    assert Settings().large_bytes == 5 * GB
    config = tmp_path / "c.yml"
    config.write_text("large_gb: 7\n", encoding="utf-8")
    assert load_settings(str(config)).large_gb == 7
    assert load_settings(str(config), large_gb=2.5).large_gb == 2.5
    with pytest.raises(ValueError, match="positive"):
        Settings(large_gb=0)


def test_cli_option_and_prompt(machines, tmp_path, monkeypatch):
    drive, local = machines
    config = tmp_path / "c.yml"
    config.write_text(f"profile: modern\nlog_dir: '{tmp_path / 'logs'}'\n", encoding="utf-8")
    base = ["--config", str(config), "--drive-root", str(drive), "--local-root", str(local), "--apply"]
    monkeypatch.setattr("builtins.input", lambda prompt: "setup.exe")
    assert main(base + ["--large-gb", str(LIMIT_GB)],
                choose_large=lambda held: ask_large(held, input)) == 0
    assert (local / "Downloads/setup.exe").exists() and not (local / "PortFiles/docsearch").exists()
    assert main(base) == 0                                      # 5 GB default: nothing here is large
    assert (local / "PortFiles/docsearch").exists()
