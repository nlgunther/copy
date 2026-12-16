"""Settings, component selection, root location and the full run."""
import datetime
import os
from pathlib import Path

import pytest
from odf import teletype, text
from odf.opendocument import OpenDocumentText

from copyindate import modern, notebook
from copyindate.cli import main
from copyindate.config import Settings, build_components, load_settings
from copyindate.interfaces import RunTimes
from copyindate.pipeline import run

TIMES = RunTimes(now=datetime.datetime(2026, 12, 5, 8), today=datetime.date(2026, 12, 5))


def make_machine(root: Path, diary_line: str) -> Path:
    mass = root / "PortFiles" / "NLGFiles" / "NLGMassFiles"
    mass.mkdir(parents=True)
    doc = OpenDocumentText()
    p = text.P()
    teletype.addTextToElement(p, f"<1/2/2020>{diary_line}")
    doc.text.addElement(p)
    doc.save(str(mass / "Diary.odt"))
    for name in ("Downloads", ".ipynb_checkpoints"):
        (root / name).mkdir()
    note = root / "PortFiles" / "note.txt"
    note.write_text(diary_line)
    when = datetime.datetime(2025 if "usb" in root.name else 2024, 1, 1).timestamp()
    os.utime(note, (when, when))
    return root


def standard_config(tmp_path: Path, **changes) -> str:
    """The project's copyindate.yml with log_dir (and any `changes`) pointed into tmp_path."""
    import yaml
    from copyindate.config import find_standard_config
    values = yaml.safe_load(find_standard_config().read_text(encoding="utf-8"))
    values.update({"log_dir": str(tmp_path / "logs"), **changes})
    path = tmp_path / "copyindate.yml"
    path.write_text(yaml.safe_dump(values), encoding="utf-8")
    return str(path)


def test_notebook_profile_is_the_default_and_matches_notebook_flags():
    parts = build_components(Settings(), TIMES)
    assert isinstance(parts.locator, notebook.FirstDriveLocator)
    assert isinstance(parts.backup, notebook.NoBackup)          # SAVE_LEGACY = False
    assert Settings().direction == "to_local"                   # FROM_USB = True


def test_component_override_and_unknown_names_raise():
    assert isinstance(build_components(Settings(components={"backup": "legacy-folder"}), TIMES).backup,
                      modern.LegacyCopyBackup)
    assert isinstance(build_components(Settings(components={"backup": "legacy-move"}), TIMES).backup,
                      notebook.LegacyFolderBackup)
    with pytest.raises(ValueError, match="unknown backup"):
        build_components(Settings(components={"backup": "nope"}), TIMES)
    with pytest.raises(ValueError, match="unknown component seams"):
        Settings(components={"colour": "red"})
    with pytest.raises(ValueError, match="direction"):
        Settings(direction="sideways")


def test_load_settings_from_yaml(tmp_path):
    path = tmp_path / "c.yml"
    path.write_text("direction: to_drive\nafter: 2021-03-04\nshallow: [Downloads]\n", encoding="utf-8")
    settings = load_settings(str(path), profile=None)
    assert settings.after == datetime.date(2021, 3, 4)
    assert settings.shallow == ("Downloads",) and settings.direction == "to_drive"
    path.write_text("gdrive: G:/My Drive\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown settings"):
        load_settings(str(path))


def test_first_drive_locator_picks_first_match_and_fails_when_none(tmp_path):
    drives = [tmp_path / d for d in "CDE"]
    for d in drives[1:]:
        (d / "PortFiles").mkdir(parents=True)
    locator = notebook.FirstDriveLocator("home", candidates=[str(d) for d in drives])
    assert locator.locate().drive == str(drives[1])
    with pytest.raises(LookupError):
        notebook.FirstDriveLocator("home", candidates=[str(drives[0])]).locate()


def test_run_applies_merge_then_mirror_in_both_directions(tmp_path):
    usb = make_machine(tmp_path / "usb", "from usb")
    local = make_machine(tmp_path / "local", "from local entirely different")
    settings = Settings(drive_root=str(usb), local_root=str(local))

    report = run(settings, dry_run=False, times=TIMES)
    assert report.source_root == str(usb) and report.problem_count == 0
    assert report.merge.written == ["Diary.odt"]
    assert (local / "PortFiles" / "copied_2026_12_05.txt").exists()

    reverse = run(Settings(drive_root=str(usb), local_root=str(local), direction="to_drive"), times=TIMES)
    assert reverse.source_root == str(local)


def test_run_requires_every_folder(tmp_path):
    usb = make_machine(tmp_path / "usb", "x")
    local = tmp_path / "local"
    local.mkdir()
    with pytest.raises(FileNotFoundError, match="Missing folders"):
        run(Settings(drive_root=str(usb), local_root=str(local)), times=TIMES)


def test_cli_dry_run_by_default(tmp_path):
    usb = make_machine(tmp_path / "usb", "a")
    local = make_machine(tmp_path / "local", "b")
    before = (local / "PortFiles" / "NLGFiles" / "NLGMassFiles" / "Diary.odt").read_bytes()
    assert main(["--config", standard_config(tmp_path), "--drive-root", str(usb), "--local-root", str(local)]) == 0
    assert (local / "PortFiles" / "NLGFiles" / "NLGMassFiles" / "Diary.odt").read_bytes() == before
    assert (local / "PortFiles" / "note.txt").read_text() == "b"


def test_standard_config_file_loads_and_excludes_git():
    from copyindate.config import find_standard_config
    path = find_standard_config()
    assert path is not None and path.name == "copyindate.yml"
    settings = load_settings(str(path))
    assert settings.direction == "to_local" and settings.drive_root == "D:\\"
    assert settings.local_root == "C:\\Users\\nlgun" and ".git" in settings.exclude


def test_cli_to_drive_reverses_direction(tmp_path):
    drive = make_machine(tmp_path / "usb", "from drive")
    local = make_machine(tmp_path / "local", "from local")
    (local / "PortFiles" / "local_only.txt").write_text("x")
    assert main(["--config", standard_config(tmp_path), "--drive-root", str(drive), "--local-root", str(local),
                 "--to", "drive", "--apply"]) == 0
    assert (drive / "PortFiles" / "local_only.txt").exists()


def test_git_folders_are_not_mirrored_with_standard_settings(tmp_path):
    drive = make_machine(tmp_path / "usb", "a")
    local = make_machine(tmp_path / "local", "b")
    (drive / "PortFiles" / "repo" / ".git").mkdir(parents=True)
    (drive / "PortFiles" / "repo" / ".git" / "HEAD").write_text("ref")
    (drive / "PortFiles" / "repo" / "paper.tex").write_text("tex")
    assert main(["--config", standard_config(tmp_path), "--drive-root", str(drive), "--local-root", str(local),
                 "--apply"]) == 0
    assert (local / "PortFiles" / "repo" / "paper.tex").exists()
    assert not (local / "PortFiles" / "repo" / ".git").exists()
