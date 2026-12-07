"""--sync, --filecopy-all, --after/--before and the run log, through pipeline.run and the CLI."""
import datetime
import os
from pathlib import Path

import pytest

import copyindate.sync as sync_module
from copyindate.cli import main
from copyindate.config import Settings
from copyindate.interfaces import RunTimes
from copyindate.pipeline import MASS_KEY, run

TIMES = RunTimes(now=datetime.datetime(2026, 12, 5, 12), today=datetime.date(2026, 12, 5))
OLD, MID, NEW = (datetime.datetime(2019, 6, 1), datetime.datetime(2024, 1, 1), datetime.datetime(2025, 1, 1))
MASS = Path("PortFiles/NLGFiles/NLGMassFiles")


def put(path: Path, content: str, when: datetime.datetime) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    os.utime(path, (when.timestamp(), when.timestamp()))
    return path


@pytest.fixture
def machines(tmp_path):
    drive, local = tmp_path / "D", tmp_path / "C"
    for root in (drive, local):
        for folder in (MASS, Path("Downloads"), Path(".ipynb_checkpoints")):
            (root / folder).mkdir(parents=True)
    put(drive / "PortFiles/a.txt", "a new", NEW)
    put(local / "PortFiles/a.txt", "a old", MID)
    put(drive / "PortFiles/newer_on_c.txt", "d version", MID)
    put(local / "PortFiles/newer_on_c.txt", "c version", NEW)
    put(local / "PortFiles/only_on_c.txt", "extra", MID)
    put(local / "PortFiles/old_project/notes.txt", "extra", MID)
    put(local / "PortFiles/old_project/.git/HEAD", "repo", MID)          # excluded: untouched
    put(local / "PortFiles/repo/.git/HEAD", "local repo", MID)           # excluded: untouched
    put(drive / "PortFiles/repo/paper.tex", "tex", MID)
    put(drive / "Downloads/top.txt", "top", MID)
    put(local / "Downloads/sub/keep.txt", "shallow subfolder", MID)      # not managed: untouched
    put(local / "Downloads/only_on_c.txt", "extra", MID)
    put(drive / MASS / "Diary.odt", "drive diary bytes", NEW)
    put(local / MASS / "Diary.odt", "local diary bytes", MID)
    put(local / MASS / "Gone.odt", "local only", MID)
    put(local / MASS / "Diary copy.odt", "filtered name", MID)            # not selected: untouched
    put(drive / "PortFiles/ancient.txt", "before 2020", OLD)
    return drive, local


def settings(drive: Path, local: Path, **changes) -> Settings:
    """modern profile with .git excluded, as in copyindate.yml."""
    return Settings(profile="modern", drive_root=str(drive), local_root=str(local),
                    exclude=Settings().exclude + (".git",), log_dir=str(drive.parent / "logs"), **changes)


@pytest.fixture
def trashed(monkeypatch):
    removed = []

    def fake_recycle(path, target_root, times):
        removed.append(Path(path).relative_to(target_root).as_posix())
        os.remove(path)
    monkeypatch.setattr(sync_module, "recycle", fake_recycle)
    return removed


def answers(*replies):
    replies = list(replies)
    return lambda question: replies.pop(0)


# --- sync ---------------------------------------------------------------------------

def test_sync_dry_run_lists_and_changes_nothing(machines, trashed):
    drive, local = machines
    report = run(settings(drive, local), dry_run=True, mode="sync", times=TIMES)
    assert sorted(report.mirrors["PortFiles"].deleted) == sorted(
        str(local / p) for p in ("PortFiles/only_on_c.txt", "PortFiles/old_project/notes.txt"))
    assert report.mirrors[MASS_KEY].deleted == [str(local / MASS / "Gone.odt")]
    assert trashed == [] and (local / "PortFiles/only_on_c.txt").exists()


def test_sync_apply_makes_targets_equal_within_rules(machines, trashed):
    drive, local = machines
    report = run(settings(drive, local), dry_run=False, mode="sync", times=TIMES, confirm=answers(True, True))
    # paths relative to each pair's target root
    assert sorted(trashed) == sorted(["Gone.odt", "only_on_c.txt", "old_project/notes.txt", "only_on_c.txt"])
    assert (local / "PortFiles/a.txt").read_text() == "a new"
    assert (local / "PortFiles/newer_on_c.txt").read_text() == "d version"     # overwrite confirmed
    assert (local / MASS / "Diary.odt").read_text() == "drive diary bytes"      # whole-file, no merge
    assert (local / "PortFiles/repo/.git/HEAD").read_text() == "local repo"     # excluded
    assert (local / "PortFiles/old_project/.git/HEAD").exists()                 # excluded inside target-only
    assert (local / "Downloads/sub/keep.txt").exists()                          # shallow subfolder
    assert (local / MASS / "Diary copy.odt").exists()                           # name not selected
    assert not (local / "PortFiles/ancient.txt").exists()                       # outside the date window
    assert report.problem_count == 0


def test_sync_cancelled_changes_nothing(machines, trashed):
    drive, local = machines
    before = sorted(p.as_posix() for p in local.rglob("*"))
    report = run(settings(drive, local), dry_run=False, mode="sync", times=TIMES, confirm=answers(False))
    assert report.cancelled and trashed == []
    assert sorted(p.as_posix() for p in local.rglob("*")) == before


def test_sync_can_keep_newer_target_files(machines, trashed):
    drive, local = machines
    report = run(settings(drive, local), dry_run=False, mode="sync", times=TIMES, confirm=answers(True, False))
    assert (local / "PortFiles/newer_on_c.txt").read_text() == "c version"
    assert report.mirrors["PortFiles"].kept_newer == [str(local / "PortFiles/newer_on_c.txt")]
    assert not (local / "PortFiles/only_on_c.txt").exists()


def test_sync_needs_a_prompt_when_applying(machines):
    drive, local = machines
    with pytest.raises(ValueError, match="confirmation"):
        run(settings(drive, local), dry_run=False, mode="sync", times=TIMES)


# --- filecopy-all and dates -----------------------------------------------------------

def test_filecopy_all_copies_mass_files_whole(machines):
    drive, local = machines
    report = run(settings(drive, local), dry_run=False, mode="filecopy", times=TIMES)
    assert report.merge is None and len(report.mirrors[MASS_KEY].copied) == 1
    assert (local / MASS / "Diary.odt").read_text() == "drive diary bytes"
    assert (local / MASS / "Gone.odt").exists()       # filecopy never deletes


def test_before_date_limits_source_files(machines):
    drive, local = machines
    run(settings(drive, local, before=datetime.date(2024, 6, 30)), dry_run=False, mode="filecopy", times=TIMES)
    assert (local / "PortFiles/a.txt").read_text() == "a old"            # modified 2025: left out
    assert (local / MASS / "Diary.odt").read_text() == "local diary bytes"


# --- CLI ----------------------------------------------------------------------------

def test_cli_dates_modes_and_run_log(machines, tmp_path):
    drive, local = machines
    config = tmp_path / "c.yml"
    config.write_text(f"profile: modern\nlog_dir: '{tmp_path / 'runlogs'}'\n", encoding="utf-8")
    base = ["--config", str(config), "--drive-root", str(drive), "--local-root", str(local)]
    assert main(base + ["--filecopy-all", "--after", "2024-06-01", "--apply"]) == 0
    assert (local / "PortFiles/a.txt").read_text() == "a new"
    assert list((tmp_path / "runlogs").glob("copyindate_*.log"))
    assert main(base + ["--sync", "--apply"], confirm=answers(False)) == 2      # cancelled
    with pytest.raises(SystemExit):
        main(base + ["--sync", "--filecopy-all"])
    with pytest.raises(SystemExit):
        main(base + ["--after", "05/12/2026"])
