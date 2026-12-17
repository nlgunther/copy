"""The bigfiles scan and its command line. Sparse files stand in for huge ones."""
import argparse
import os
from pathlib import Path

import pytest

from copyindate import bigfiles
from copyindate.bigfiles import GB, find_large_files, gb_argument, main, to_bytes


def sparse(path: Path, size: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.truncate(size)
    return path


def test_finds_files_at_or_over_the_floor_largest_first(tmp_path):
    at_floor = sparse(tmp_path / "a" / "at_floor.bin", 1000)
    biggest = sparse(tmp_path / "a" / "b" / "biggest", 5000)
    sparse(tmp_path / "under.bin", 999)
    result = find_large_files(str(tmp_path), 1000)
    assert [f.path for f in result.large] == [str(biggest), str(at_floor)]
    assert result.files_seen == 3 and result.unreadable == []


def test_links_are_not_followed(tmp_path):
    big = sparse(tmp_path / "real" / "big.bin", 1000)
    try:
        os.symlink(tmp_path, tmp_path / "real" / "loop", target_is_directory=True)
        os.symlink(big, tmp_path / "alias.bin")
    except OSError:
        pytest.skip("creating links needs extra rights on this system")
    assert [f.path for f in find_large_files(str(tmp_path), 1000).large] == [str(big)]


def test_unreadable_folder_is_recorded_and_the_scan_goes_on(tmp_path, monkeypatch):
    big = sparse(tmp_path / "open" / "big.bin", 1000)
    (tmp_path / "locked").mkdir()
    real_scandir = os.scandir

    def scandir(path):
        if Path(path).name == "locked":
            raise PermissionError("denied")
        return real_scandir(path)
    monkeypatch.setattr(bigfiles.os, "scandir", scandir)
    result = find_large_files(str(tmp_path), 1000)
    assert [f.path for f in result.large] == [str(big)]
    assert result.unreadable == [str(tmp_path / "locked")]


def test_sizes_in_gb():
    assert to_bytes(5) == 5 * 1024 ** 3 and to_bytes(0.5) == GB // 2
    assert gb_argument("2.5") == 2.5
    for bad in ("0", "-1", "nan", "inf", "five"):
        with pytest.raises(argparse.ArgumentTypeError):
            gb_argument(bad)


def test_cli_defaults_to_5_gb_and_prints_only_results_on_stdout(tmp_path, capsys):
    sparse(tmp_path / "five.bin", 5 * GB)
    sparse(tmp_path / "just_under.bin", 5 * GB - 1)
    assert main([str(tmp_path)]) == 0
    out, err = capsys.readouterr()
    assert out.count("\n") == 1 and "5.0 GB" in out and out.rstrip().endswith("five.bin")
    assert "1 large file(s)" in err


def test_cli_floor_option_and_missing_folder(tmp_path, capsys):
    sparse(tmp_path / "two.bin", 2 * GB)
    assert main([str(tmp_path), "--large-gb", "1.5"]) == 0
    assert "two.bin" in capsys.readouterr().out
    assert main([str(tmp_path / "absent")]) == 2
