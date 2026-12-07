"""dir_setup.ensure_folders, its stand-alone command, and copyindate --file-setup (-fs)."""
import datetime
import os
from pathlib import Path

import pytest
from odf import teletype, text
from odf.opendocument import OpenDocumentText

from copyindate import dir_setup
from copyindate.cli import main
from copyindate.config import Settings
from copyindate.dir_setup import ensure_folders
from copyindate.pipeline import run

LAYOUT = ["PortFiles/NLGFiles/NLGMassFiles", "PortFiles", "Downloads", ".ipynb_checkpoints"]


# --- ensure_folders -------------------------------------------------------------------

def test_creates_missing_folders_with_parents(tmp_path):
    setup = ensure_folders(tmp_path, LAYOUT)
    assert all((tmp_path / p).is_dir() for p in LAYOUT)
    assert setup.created == [str(tmp_path / p) for p in ["PortFiles/NLGFiles/NLGMassFiles", "Downloads",
                                                         ".ipynb_checkpoints"]]
    assert setup.present == [str(tmp_path / "PortFiles")]   # made as a parent a moment earlier


def test_skips_present_folders_and_keeps_their_contents(tmp_path):
    (tmp_path / "Downloads").mkdir()
    (tmp_path / "Downloads" / "keep.txt").write_text("mine")
    setup = ensure_folders(tmp_path, LAYOUT)
    assert str(tmp_path / "Downloads") in setup.present
    assert (tmp_path / "Downloads" / "keep.txt").read_text() == "mine"
    assert ensure_folders(tmp_path, LAYOUT).created == []    # second call: nothing to do


def test_dry_run_creates_nothing(tmp_path):
    setup = ensure_folders(tmp_path, LAYOUT, dry_run=True)
    assert len(setup.created) == 4 and list(tmp_path.iterdir()) == []


def test_missing_root_is_refused(tmp_path):
    with pytest.raises(FileNotFoundError, match="is the drive connected"):
        ensure_folders(tmp_path / "no_such_drive", LAYOUT)


def test_file_in_the_way_is_refused_not_replaced(tmp_path):
    (tmp_path / "PortFiles").write_text("a file, not a folder")
    with pytest.raises(NotADirectoryError, match="is a file"):
        ensure_folders(tmp_path, ["PortFiles/NLGFiles/NLGMassFiles"])
    assert (tmp_path / "PortFiles").read_text() == "a file, not a folder"


def test_stand_alone_command_uses_the_settings_file(tmp_path, capsys):
    config = tmp_path / "c.yml"
    config.write_text("mirror_dirs: [Music, Pictures]\nmass_subpath: Notes/Mass\n", encoding="utf-8")
    drive = tmp_path / "drive"
    drive.mkdir()
    assert dir_setup.main([str(drive), "--config", str(config)]) == 0
    assert sorted(p.relative_to(drive).as_posix() for p in drive.rglob("*")) == \
        ["Music", "Notes", "Notes/Mass", "Pictures"]
    assert "3 created, 0 already present" in capsys.readouterr().out


# --- copyindate --file-setup ---------------------------------------------------------------

def make_local(root: Path) -> Path:
    """A local machine with one mass file and a few ordinary files, all after 2020."""
    mass = root / "PortFiles/NLGFiles/NLGMassFiles"
    mass.mkdir(parents=True)
    doc = OpenDocumentText()
    p = text.P()
    teletype.addTextToElement(p, "<1/2/2024>entry")
    doc.text.addElement(p)
    doc.save(str(mass / "Diary.odt"))
    for rel in ("PortFiles/notes.txt", "PortFiles/math/paper.tex", "Downloads/file.pdf",
                ".ipynb_checkpoints/x-checkpoint.ipynb"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(rel)
    old = root / "PortFiles/ancient.txt"
    old.write_text("1999")
    os.utime(old, (datetime.datetime(1999, 1, 1).timestamp(),) * 2)
    return root


def test_new_drive_is_set_up_and_filled(tmp_path):
    local, drive = make_local(tmp_path / "C"), tmp_path / "D"
    drive.mkdir()
    config = tmp_path / "c.yml"
    config.write_text(f"profile: modern\nlog_dir: '{tmp_path / 'logs'}'\n", encoding="utf-8")
    args = ["--config", str(config), "--drive-root", str(drive), "--local-root", str(local),
            "-fs", "--to", "drive", "--after", "1900-01-01", "--apply"]
    assert main(args) == 0
    copied = sorted(p.relative_to(drive).as_posix() for p in drive.rglob("*") if p.is_file())
    assert copied == [".ipynb_checkpoints/x-checkpoint.ipynb", "Downloads/file.pdf",
                      "PortFiles/NLGFiles/NLGMassFiles/Diary.odt", "PortFiles/ancient.txt",
                      "PortFiles/math/paper.tex", "PortFiles/notes.txt"]
    assert main(args) == 0   # second run: folders present, nothing new to copy


def test_without_file_setup_an_empty_drive_is_refused(tmp_path):
    local, drive = make_local(tmp_path / "C"), tmp_path / "D"
    drive.mkdir()
    with pytest.raises(FileNotFoundError, match="Missing folders"):
        run(Settings(drive_root=str(drive), local_root=str(local), direction="to_drive"), dry_run=True)


def test_file_setup_creates_only_the_selected_jobs_folders_even_in_a_dry_run(tmp_path):
    local, drive = make_local(tmp_path / "C"), tmp_path / "D"
    drive.mkdir()
    report = run(Settings(drive_root=str(drive), local_root=str(local), direction="to_drive"),
                 dry_run=True, jobs=("merge",), setup_target=True)
    assert sorted(p.relative_to(drive).as_posix() for p in drive.rglob("*")) == \
        ["PortFiles", "PortFiles/NLGFiles", "PortFiles/NLGFiles/NLGMassFiles"]
    assert report.merge.copied_unique == ["Diary.odt"]                  # dry run: listed, not copied
    assert not (drive / "PortFiles/NLGFiles/NLGMassFiles/Diary.odt").exists()


def test_file_setup_never_creates_source_folders(tmp_path):
    local, drive = tmp_path / "C", tmp_path / "D"
    local.mkdir(), drive.mkdir()
    with pytest.raises(FileNotFoundError, match="Missing folders"):
        run(Settings(drive_root=str(drive), local_root=str(local), direction="to_drive"),
            dry_run=True, setup_target=True)
    assert list(local.iterdir()) == []
