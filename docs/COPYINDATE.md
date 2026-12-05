# copyindate

Runs the copy notebook (`runjupyter\copyindate091926_newmachine_one_run_path.ipynb`)
as a command, with every decision behind a swappable component.

The default profile, `notebook`, reproduces Run All Cells exactly, defects
included, so you can check results against what the notebook gives. A `modern`
profile that fixes the defects comes next.

## Quick start

```
uv run copyindate                      # dry run: D:\ -> C:\Users\nlgun, report only
uv run copyindate --apply              # do it
uv run copyindate --to drive --apply   # C:\Users\nlgun -> D:\ (notebook FROM_USB = False)
uv run copyindate --only merge -v      # mass files only, per-file detail
uv run copyindate --drive-root E:\     # another drive, this once
```

The exit code is 1 if any file was recorded as a problem.

What one run does, in the notebook's order:

1. Take the drive and local roots from `copyindate.yml` (`D:\` and `C:\Users\nlgun`).
   Without them, the drive root is the first drive letter whose root holds `PortFiles`
   (the notebook's search) and the local root is your home folder.
2. Merge `PortFiles\NLGFiles\NLGMassFiles`:
   - copy `.odt` files that exist only in the source;
   - merge the files found on both sides;
   - write a merged file to the target only if its lines would change.
     Files with nothing to add are left alone, so their timestamps and any
     text before the first date stay as they are.
3. Mirror `PortFiles`, `Downloads` and `.ipynb_checkpoints`, copying only
   missing or stale files. Write `copied_<date>.txt` and `problems_<date>.txt`
   in each target root.

## Configuration

The standard settings are in `copyindate.yml` at the project root, beside
`pyproject.toml`. It is found automatically (else `copyindate.yml` in the
current folder), and the first log line names the file used. It sets the
direction, both roots, and the exclude list with `.git` added.
Command-line options override it; `--config other.yml` replaces it.

Every key is optional; a key that no file sets keeps the notebook's value.

```yaml
profile: notebook
direction: to_local            # drive -> local; or to_drive. CLI: --to local|drive
drive_root: 'D:\'              # null: search drive letters for PortFiles
local_root: C:\Users\nlgun
mass_subpath: PortFiles/NLGFiles/NLGMassFiles
mirror_dirs: [PortFiles, Downloads, .ipynb_checkpoints]
exclude: [System Volume Information, RECYCLE.BIN, Recycled, Thumbs.db, NLGMassFiles, PWPWeb, PWPWebdup, DjangoWebApps]
shallow: [Downloads, Holidays, .ipynb_checkpoints, NLGMassFiles]
keep: [Kindle]
cutoff: 2020-01-01
threshold: 0.95
skip_unchanged: true           # false = rewrite every merged file, as the notebook does
components: {backup: legacy-folder}   # override one seam (here: SAVE_LEGACY = True)
```

An unknown key, profile or component name is an error.

## Components (seams)

| Seam | Decides | `notebook` implementation |
|---|---|---|
| `locator` | drive and local roots | `first-drive` (or `explicit` when `drive_root` is set) |
| `selector` | which `.odt` names take part | skips names with 4+ digits or "copy" |
| `store` | reading/writing dated lines | `proc_docs.get_dict_from_file` / `save_odf` |
| `merger` | combining source and target lines | `combine_file_dicts` |
| `backup` | what happens before overwrite | `none` (or `legacy-folder`) |
| `dir_rules` | which folders are walked | exclude by name; shallow/keep by regex search |
| `decider` | copy this file or not | `testfilepairs` |
| `reporter` | report files | `copied_`/`problems_` text files |

To add an implementation: write a class with the seam's method (see
`interfaces.py`), add one line to `REGISTRY` in `config.py`, and select it in a
profile or under `components:`.

## Notebook defects the `notebook` profile keeps on purpose

These are numbered as in `runjupyter\DEFECTS_STUDY.md`, plus one found while
porting:

- **D2:** the `venv` skip rule tests only the extension, so it never matches.
- **D3:** shallow and keep rules are substring regex matches.
  `MyDownloadsBackup` counts as shallow. `keep` only rescues a shallow
  folder whose own path contains `Kindle`, never a folder below a pruned
  parent.
- **D8:** the first drive with `PortFiles` wins. The package logs a warning
  when there are several.
- **D10:** text before the first date in a file is lost when it is rewritten.
- **D11:** added lines come out of a set, so their order can change between runs.
- **D12:** 19 of 20 matching words scores 0.9499999999999998, so the line
  counts as different.
- **D13:** one unparseable date fails the whole file.
- **D14 (new):** the notebook builds its similarity matrix with
  `np.apply_along_axis`, which takes the result's type from the first score.
  When the first source line and the first candidate share no words, that
  score is the integer `0`. Every score is then truncated to an integer, so
  anything below 1.0 becomes 0 and near-duplicates are added as new lines.
  Combined with D11, this makes the merge **unstable between runs**: each run
  gets a new random set order, so a near-duplicate added by one run can be
  dropped by the next, and a second run with nothing new on the source side
  can still rewrite a file. The `modern` merger will fix this.

One deliberate difference from the notebook: by default, a target mass file
with nothing to add is not rewritten. "Nothing to add" means that, for every
date, the target already has the same lines; order and surrounding whitespace
are ignored. Set `skip_unchanged: false` for an exact replica of the notebook,
which rewrites every merged file. For an unchanged file, rewriting only
re-sorts and re-spaces its lines and drops any text before the first date.

Differences from the notebook that don't change results:

- read failures carry their cause (D9);
- `testfilepairs`' `None` is named `SKIP_MISSING_SOURCE` (D1);
- a file whose write fails is reported, where the notebook stopped.

## Correctness tests

`tests/legacy_oracle/` holds the notebook's code, frozen. The cells are copied
verbatim and only wrapped in functions; each edit is marked `# ORACLE:`.
`tests/test_copyindate_notebook.py` runs it beside the package on the same
inputs:

- 300 random merges;
- `.odt` read and write;
- the file-name filter;
- every copy decision;
- whole merge and mirror runs.

The results must match exactly. The whole-merge test runs with
`skip_unchanged=False`.

`tests/test_copyindate_behaviour.py` is the behaviour spec. It runs 16
hand-checkable merge cases on real `.odt` files, each with its expected result
written out. Cases marked SURPRISE are where the notebook's rules may not match
intent, and the `modern` profile is to decide them deliberately.

```
uv run --extra test pytest tests -q
```
