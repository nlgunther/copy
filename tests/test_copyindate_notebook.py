"""The `notebook` plugin set must reproduce the notebook exactly.

Each test runs the frozen notebook code (tests/legacy_oracle) and the package on
the same input and compares the results. Both run in one process, so even the
notebook's set-ordered output (D11) comes out in the same order.
"""
import copy
import datetime
import os
import random
import shutil
import sys
from pathlib import Path

import pytest
from odf import teletype, text
from odf.opendocument import OpenDocumentText, load

sys.path.insert(0, str(Path(__file__).parent / "legacy_oracle"))
import notebook_cells as oracle  # noqa: E402
import proc_docs  # noqa: E402
import similarity as oracle_similarity  # noqa: E402

from copyindate import notebook  # noqa: E402
from copyindate.config import Settings, build_components  # noqa: E402
from copyindate.interfaces import CopyDecision, RunTimes  # noqa: E402
from copyindate.merge import merge_folder  # noqa: E402
from copyindate.mirror import mirror_tree  # noqa: E402

NOW = datetime.datetime(2026, 12, 5, 8, 0, 0)
CUTOFF = datetime.datetime(2020, 1, 1)  # the notebook's cutoff = Settings().after
TIMES = RunTimes(now=NOW, today=NOW.date())
WORDS = ("went to the market bought apples and pears then walked home through the "
         "park where children were playing football near old oak trees").split()


# --- helpers ------------------------------------------------------------------------

def write_odt(path: Path, paragraphs: list[str]) -> None:
    doc = OpenDocumentText()
    for line in paragraphs:
        p = text.P()
        teletype.addTextToElement(p, line)
        doc.text.addElement(p)
    doc.save(str(path))


def paragraphs(path: Path) -> list[str]:
    return [teletype.extractText(p) for p in load(str(path)).getElementsByType(text.P)]


def components(**settings):
    return build_components(Settings(drive_root="unused", **settings), TIMES)


def set_mtime(path: Path, when: datetime.datetime) -> None:
    os.utime(path, (when.timestamp(), when.timestamp()))


def random_line(rng: random.Random, n: int) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(n))


def variant(rng: random.Random, line: str) -> str:
    """Same text with punctuation/case changes, one word swapped, or something new."""
    kind = rng.choice(["punct", "swap", "new", "same"])
    if kind == "punct":
        return line.upper() + "!!"
    if kind == "swap":
        words = line.split()
        words[rng.randrange(len(words))] = "zebra"
        return " ".join(words)
    if kind == "new":
        return random_line(rng, rng.randint(1, 25))
    return line


def random_dated(rng: random.Random, days: list[datetime.date], base=None) -> dict:
    data = {}
    for day in days:
        if base and day in base and rng.random() < 0.8:
            data[day] = [variant(rng, line) for line in base[day]] + [random_line(rng, 5)] * rng.randint(0, 1)
        else:
            data[day] = [random_line(rng, rng.randint(1, 25)) for _ in range(rng.randint(1, 4))]
    return data


# --- text and similarity --------------------------------------------------------------

def test_similarity_matches_pylibnlg_including_float_edge():
    rng = random.Random(1)
    for _ in range(2000):
        a, b = random_line(rng, rng.randint(0, 30)).split(), random_line(rng, rng.randint(0, 30)).split()
        assert notebook.similarity(a, b) == oracle_similarity.similarity(a, b)
    twenty = [f"w{i}" for i in range(20)]
    nineteen = twenty[:19] + ["other"]
    assert notebook.similarity(twenty, nineteen) == oracle_similarity.similarity(twenty, nineteen) < 0.95


@pytest.mark.parametrize("line", ["<1/2/2020> Hello, World!", "  a\n\nb  ", "Ünïcode — dash", "", "<x>"])
def test_convert_helpers_match(line):
    assert notebook.convert(line) == oracle.convert(line)
    assert notebook.convert_tkn(line) == oracle.convert_tkn(line)


# --- merge components ---------------------------------------------------------------

def test_merger_matches_combine_file_dicts_exactly():
    rng = random.Random(7)
    merger = notebook.NotebookMerger()
    for _ in range(300):
        days = [datetime.date(2020, 1, d) for d in rng.sample(range(1, 29), 6)]
        source = random_dated(rng, days[:4])
        target = random_dated(rng, days[2:], base=source)
        expected = oracle.combine_file_dicts(copy.deepcopy(source), copy.deepcopy(target))
        assert merger.merge(source, target) == dict(expected)


def test_merger_d12_nineteen_of_twenty_words_is_added():
    day = datetime.date(2020, 1, 1)
    line = " ".join(f"w{i}" for i in range(20))
    near = " ".join([f"w{i}" for i in range(19)] + ["other"])
    merged = notebook.NotebookMerger().merge({day: [line]}, {day: [near]})
    assert merged == {day: [line, near]}
    assert merged == dict(oracle.combine_file_dicts({day: [line]}, {day: [near]}))


def test_merger_d14_integer_truncation_adds_near_duplicates():
    day = datetime.date(2020, 1, 1)
    source = {day: ["unrelated words here", "the quick brown fox jumps"]}
    target = {day: ["the quick brown fox jumped"]}  # 4 of 5 shared: 0.8, not a duplicate anyway
    target_near = {day: ["completely different", "the quick brown fox jumps today"]}
    for tgt in (target, target_near):
        expected = dict(oracle.combine_file_dicts(copy.deepcopy(source), copy.deepcopy(tgt)))
        assert notebook.NotebookMerger().merge(source, tgt) == expected
    # Pairs that would be duplicates at full precision:
    near = {day: ["a b c d e f g h i j k l m n o p q r s t u"]}           # 21 words
    base = {day: ["zzz", "a b c d e f g h i j k l m n o p q r s t"]}       # first row shares nothing
    expected = dict(oracle.combine_file_dicts(copy.deepcopy(base), copy.deepcopy(near)))
    assert notebook.NotebookMerger().merge(base, near) == expected == {day: base[day] + near[day]}


@pytest.mark.parametrize("paras", [
    ["<1/2/2020>first", "<1/2/2020>second", "<12/31/2019> spaced "],
    ["Title before any date", "<3/4/2021>kept", "continuation paragraph", "", "<3/5/2021>"],
    ["<1/2/2020>a<1/3/2020>two tags in one paragraph"],
    ["no dates at all"],
])
def test_store_read_matches_get_dict_from_file(tmp_path, paras):
    path = tmp_path / "f.odt"
    write_odt(path, paras)
    assert notebook.NotebookOdtStore().read(path) == proc_docs.get_dict_from_file(str(path))


def test_store_read_bad_date_fails_like_notebook(tmp_path):
    path = tmp_path / "f.odt"
    write_odt(path, ["<1/2/2020>ok", "<13/45/2020>bad"])
    with pytest.raises(Exception):
        proc_docs.get_dict_from_file(str(path))
    with pytest.raises(Exception):
        notebook.NotebookOdtStore().read(path)


def test_store_write_matches_save_odf(tmp_path):
    data = {datetime.date(2020, 1, 2): ["first\n", "  \n", "multi\n\n\nline "],
            datetime.date(2021, 5, 6): ["later"]}
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    oracle.save_odf("x.odt", {"x.odt": data}, [None, str(tmp_path / "a")])
    notebook.NotebookOdtStore().write(tmp_path / "b" / "x.odt", data)
    assert paragraphs(tmp_path / "b" / "x.odt") == paragraphs(tmp_path / "a" / "x.odt")


def test_selector_matches_cell_17():
    names = ["Diary.odt", "Diary copy.odt", "diary_2024_01_01.odt", "notes2.odt", "a123.odt",
             "a1234.odt", "x.ODT", "y.txt", "COPY.odt", "info.odt"]
    assert notebook.NotebookSelector().select(names) == set(filter(oracle.odt_filter, names))


# --- merge job end to end -------------------------------------------------------------

def make_mass_folders(root: Path, rng: random.Random) -> tuple[Path, Path]:
    src, tgt = root / "src", root / "tgt"
    src.mkdir(parents=True), tgt.mkdir(parents=True)
    days = [datetime.date(2020, 2, d) for d in range(1, 10)]
    for name in ("Diary.odt", "info.odt", "work.odt"):
        source = random_dated(rng, days[:6])
        target = random_dated(rng, days[3:], base=source)
        for folder, data in ((src, source), (tgt, target)):
            write_odt(folder / name, [f"<{d.month}/{d.day}/{d.year}>{line}"
                                      for d, lines in data.items() for line in lines])
    write_odt(src / "only_source.odt", ["<1/1/2020>unique"])
    write_odt(src / "Diary copy.odt", ["<1/1/2020>ignored"])
    (src / "broken.odt").write_text("not a zip")
    shutil.copy(src / "broken.odt", tgt / "broken.odt")
    return src, tgt


def test_merge_folder_matches_notebook_merge_cells(tmp_path):
    oracle_src, oracle_tgt = make_mass_folders(tmp_path / "oracle", random.Random(3))
    src, tgt = make_mass_folders(tmp_path / "package", random.Random(3))

    unique, written, problems = oracle.run_merge([str(oracle_src), str(oracle_tgt)])
    report = merge_folder(src, tgt, components(), TIMES, dry_run=False, skip_unchanged=False)

    assert (report.copied_unique, report.written) == (unique, written)
    assert [name for name, _ in report.problems] == problems == ["broken.odt"]
    assert sorted(p.name for p in tgt.iterdir()) == sorted(p.name for p in oracle_tgt.iterdir())
    for name in written + unique:
        assert paragraphs(tgt / name) == paragraphs(oracle_tgt / name)


def test_unchanged_target_is_left_alone(tmp_path):
    src, tgt = tmp_path / "src", tmp_path / "tgt"
    src.mkdir(), tgt.mkdir()
    write_odt(src / "same.odt", ["<1/2/2020>a line", "<1/3/2020>b line"])
    write_odt(tgt / "same.odt", ["Preamble kept", "<1/3/2020>b line ", "<1/2/2020>a line"])
    write_odt(src / "more.odt", ["<1/2/2020>a line", "<1/4/2020>new day"])
    write_odt(tgt / "more.odt", ["<1/2/2020>a line"])
    for path in tgt.iterdir():
        set_mtime(path, OLD)
    before = (tgt / "same.odt").read_bytes()

    report = merge_folder(src, tgt, components(), TIMES, dry_run=False)

    assert report.unchanged == ["same.odt"] and report.written == ["more.odt"]
    assert (tgt / "same.odt").read_bytes() == before and (tgt / "same.odt").stat().st_mtime == OLD.timestamp()
    assert paragraphs(tgt / "more.odt") == ["<1/4/2020>new day", "<1/2/2020>a line"]


def test_merge_folder_dry_run_writes_nothing(tmp_path):
    src, tgt = make_mass_folders(tmp_path, random.Random(4))
    before = {p.name: p.read_bytes() for p in tgt.iterdir()}
    report = merge_folder(src, tgt, components(), TIMES, dry_run=True, skip_unchanged=False)
    assert report.written and {p.name: p.read_bytes() for p in tgt.iterdir()} == before


def test_legacy_folder_backup_moves_target_first(tmp_path):
    src, tgt = make_mass_folders(tmp_path, random.Random(5))
    merge_folder(src, tgt, components(components={"backup": "legacy-folder"}), TIMES, dry_run=False,
                 skip_unchanged=False)
    assert (tgt / "legacy" / "Diary_2026_12_05.odt").exists() and (tgt / "Diary.odt").exists()


# --- mirror ---------------------------------------------------------------------------

OLD, MID, NEWER = datetime.datetime(2019, 6, 1), datetime.datetime(2023, 1, 1), datetime.datetime(2024, 1, 1)


def make_tree(root: Path) -> tuple[Path, Path]:
    """Source/target trees covering every notebook rule; mtimes fixed so runs are comparable."""
    src, tgt = root / "PortFiles", root / "target" / "PortFiles"
    files = {
        "a.txt": MID, "old.txt": OLD, "mail.eml": MID, "future.txt": NOW + datetime.timedelta(days=1),
        "stale.txt": NEWER, "fresh.txt": MID,
        "sub/deep/x.txt": MID, "venv/lib/site.py": MID, "proj/.venv/pyvenv.cfg": MID,
        "NLGMassFiles/m.odt": MID, "Thumbs.db/t": MID,
        "Downloads/top.txt": MID, "Downloads/inner/skipped.txt": MID,
        "MyDownloadsBackup/inner/also_skipped.txt": MID,
        "Downloads/Kindle/book.txt": MID, "Downloads/Kindle/notes/n.txt": MID,
        "Kindle/Downloads/inner/k.txt": MID, "Holidays/h.txt": MID, "Holidays/2023/pic.txt": MID,
    }
    for rel, when in files.items():
        path = src / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rel)
        set_mtime(path, when)
    for rel, when in {"stale.txt": MID, "fresh.txt": NEWER}.items():
        path = tgt / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("old " + rel)
        set_mtime(path, when)
    return src, tgt


def tree_state(root: Path) -> dict:
    """{relative path: (content, mtime)}; report files get no mtime (written at run time)."""
    return {p.relative_to(root).as_posix(): (p.read_text(encoding="utf-8"),
                                             None if p.name.startswith(("copied_", "problems_")) else int(p.stat().st_mtime))
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_mirror_tree_matches_notebook_copy_cell(tmp_path):
    settings = Settings(drive_root="unused")
    oracle_src, oracle_tgt = make_tree(tmp_path / "oracle")
    src, tgt = make_tree(tmp_path / "package")

    oracle.run_mirror([[str(oracle_src)], [str(oracle_tgt)]], list(settings.exclude), list(settings.shallow),
                      list(settings.keep), CUTOFF, NOW, TIMES.stamp)
    mirror_tree(str(src), str(tgt), components(), TIMES, dry_run=False)

    expected = {rel: (content.replace(str(tmp_path / "oracle"), str(tmp_path / "package")), mtime)
                for rel, (content, mtime) in tree_state(oracle_tgt).items()}
    assert tree_state(tgt) == expected
    assert "venv/lib/site.py" in expected                       # D2: venv rule never matches
    assert "MyDownloadsBackup/inner/also_skipped.txt" not in expected  # D3: substring match
    assert "Kindle/Downloads/inner/k.txt" in expected            # keep matches the full path
    assert "Downloads/Kindle/book.txt" not in expected           # keep cannot rescue a pruned parent
    assert "mail.eml" not in expected and "old.txt" not in expected and "future.txt" not in expected


def test_mirror_dry_run_writes_nothing(tmp_path):
    src, tgt = make_tree(tmp_path)
    before = tree_state(tgt)
    report = mirror_tree(str(src), str(tgt), components(), TIMES, dry_run=True)
    assert report.copied and tree_state(tgt) == before


def test_copy_decider_matches_testfilepairs(tmp_path):
    src, tgt = make_tree(tmp_path)
    decider = notebook.NotebookCopyDecider(NOW, Settings().window)
    seen = set()
    oracle_tfp = oracle.make_testfilepairs(NOW)
    for path in [p for p in src.rglob("*") if p.is_file()] + [src / "missing.txt"]:
        target = tgt / path.relative_to(src)
        decision = decider.decide(str(path), str(target))
        seen.add(decision)
        assert decision.copies == bool(oracle_tfp(str(path), str(target), CUTOFF))
    assert seen == set(CopyDecision) - {CopyDecision.SKIP_TOO_NEW}  # no --before in the notebook
