# copyindate

Backs up between a drive (`D:\`) and the local machine (`C:\Users\nlgun`), as the
notebook `runjupyter\copyindate091926_newmachine_one_run_path.ipynb` did.
Every decision is a swappable component, and every rule is a setting in
`copyindate.yml`.

Two jobs:

- **Mass files** (`PortFiles\NLGFiles\NLGMassFiles`) are merged entry by entry by default.
- **Folders** (`PortFiles`, `Downloads`, `.ipynb_checkpoints`) are copied file by
  file, subject to the folder rules.

There are two profiles:

- **`modern`** is the default in `copyindate.yml`: the notebook's rules with its
  defects fixed and your choices applied.
- **`notebook`** reproduces Run All Cells exactly, defects included, so results
  can be checked against the notebook.

## Commands

```
uv run copyindate                       # dry run: drive -> local; shows what would happen
uv run copyindate --apply               # do it
uv run copyindate --to drive --apply    # local -> drive
uv run copyindate --only merge -v       # mass files only, per-file detail on screen
uv run copyindate --filecopy-all --apply        # mass files copied as whole files, no entry merge
uv run copyindate --sync                # dry run of a sync: lists copies, overwrites, deletions
uv run copyindate --sync --apply        # make every target equal its source (asks first)
uv run copyindate --after 2026-11-01 --before 2026-11-30   # only source files modified in November
uv run copyindate --profile notebook    # the exact notebook behaviour
uv run copyindate -fs --to drive --apply   # create missing folders on the target first (new drive)
```

- Command-line options override `copyindate.yml`.
- `--filecopy-all` and `--sync` can't be combined.
- Exit code: 0 on success, 1 if any file was recorded as a problem, 2 if a sync was cancelled.

## Recipes

| To | Run |
|---|---|
| back up the laptop to the drive | `uv run copyindate --to drive --apply` |
| bring the drive's changes to the laptop | `uv run copyindate --apply` |
| update only the mass files | `uv run copyindate --only merge --apply` |
| update only the folders | `uv run copyindate --only mirror --apply` |
| use another drive or folder as the "drive" end | add `--drive-root E:\` (or any folder, e.g. `C:\Backup`) |
| copy only recent changes | add `--after 2026-12-01` |
| set up a new drive | see "Setting up a new drive" below |
| check before changing anything | leave out `--apply` and read the output and `logs\` |

## Setting up a new drive

Every run checks first that all four folders exist on both sides, and stops
otherwise, so a wrong drive letter can't scatter files. On a newly formatted
drive, `--file-setup` (`-fs`) creates them on the target side first:

```
uv run copyindate -fs --to drive --after 1900-01-01          # creates the folders, lists what would be copied
uv run copyindate -fs --to drive --after 1900-01-01 --apply  # copies
```

- **Folders are created even in a dry run.** They're only empty folders, and
  without them the dry run couldn't list anything. Folders already present
  are skipped and their contents left alone.
- **What it refuses:** it never creates the root itself (`D:\` must be
  connected) or anything on the source side, and it won't replace a file
  that's in the way of a folder.
- **Only the jobs selected are set up:** `--only merge` creates just
  `PortFiles\NLGFiles\NLGMassFiles`.
- **`--to drive` matters:** without it, the empty drive would be the source.
- **`--after 1900-01-01`:** without it, files modified before 2020-01-01 (the
  default `after` date) wouldn't be copied.
- **It's still a backup by your rules, not a full disk copy:** excluded
  folders, `*.eml` files and the subfolders of shallow folders such as
  `Downloads` are left out.
- **FAT32 drives:** they can't hold files over 4 GB, so those copies are
  reported as problems.

The same folder creation can run on its own, using the folder list from
`copyindate.yml`:

```
uv run python -m copyindate.dir_setup D:\ --dry-run   # list what is missing
uv run python -m copyindate.dir_setup D:\             # create it
```

## Modes

| | Mass files | Folders | Deletes? |
|---|---|---|---|
| default | merged entry by entry | missing or older target files copied | never |
| `--filecopy-all` | whole `.odt` files copied, same rule as folders | the same | never |
| `--sync` | whole files; target made equal to the source | target made equal to the source | yes, to the Recycle Bin |

All three modes use the same folder rules. Only source files modified within
`after`–`before` (inclusive) take part. Dates are tested on files, never on the
entries inside them.

### `--sync`

1. **Plan.** Every folder pair, mass files included, is compared without
   changing anything. A dry run stops here and lists the plan.
2. **Delete confirmation.** It prints `WARNING - TARGET FILES MAY BE DELETED`
   with the number of target files that aren't on the source and a sample,
   then asks for confirmation. Anything but `yes` cancels the run and nothing
   changes.
3. **Overwrite confirmation.** If any target files are newer than their source
   copy, it prints a second warning and asks whether to overwrite them. `no`
   leaves them in place; the rest of the sync goes ahead.
4. **Apply.** Copies first, then deletions.
   - Deleted files go to the Recycle Bin. On a removable drive, which has none,
     they're moved to `_copyindate_deleted\<date-time>\` in that target root.
   - Folders emptied by the deletions, and absent from the source, are removed.

Never touched by a sync:
- excluded folders and everything under them, wherever they are, which is why
  `.git` must stay on the exclude list (see below);
- the subfolders of shallow folders, which are never managed;
- target files whose source copy is skipped by a rule or the date window;
- mass-file names that don't pass the name filter.

## The `modern` merge rules

Two entries with the same date are **the same entry** if:
- their text is identical apart from case, punctuation and spacing; or
- at most `max_differing_words` (1) significant word differs and at least
  `min_shared_words` (3) significant words are shared. Stop words like
  "the", "and" and "of" don't count. Or
- their word-set similarity is at least `threshold` (0.95). The tiny rounding
  error that used to make 19 of 20 words fall short (D12) is allowed for.

**Except** in two cases, where both entries are kept and a warning is logged:
- a differing word looks like a number or password, because it contains a
  digit or a symbol (`555-1234`, `ACCT88213`, `pa$$word`); hyphens and
  apostrophes don't count;
- a shared word moved more than `max_word_shift` (1) places, so the meaning may
  differ (`dog bites man` / `man bites dog`). Swapping neighbouring words
  (`big red ball` / `red big ball`) is still the same entry.

When two entries are the same, **the version from the newer file** (by
modification time) is kept. A **long-text anomaly** is logged when entries count
as the same by similarity although more than one significant word differs.

Order is fixed: source entries first, then new target entries in their original
order. A second run with nothing new changes nothing, and a target file with
nothing to add isn't rewritten.

Logs show the file, the date and the first `mask_words` (6) words of each
entry, with number- and password-like words shown as `***`.

The `modern` store keeps text before the first date (fixing D10). A tag that
isn't a real month/day/year date stays as text in the entry before it, with a
warning, rather than failing the file (D13). Files are saved to a temporary
file and then swapped in, so an interrupted save can't damage the original.

## Logs

Logs go in the `log_dir` folder, `logs\` beside `copyindate.yml`:

- `copyindate_<YYYY_MM_DD>.log` is the full run log, appended per day, with per-file detail.
- `<YYYY_MM_DD_HHMMSS>_<folder>_{copied,problems,deleted,kept_newer}.txt` are the
  reports of each run. The `notebook` profile writes its `copied_`/`problems_`
  files into the target roots, as the notebook did.

## `copyindate.yml`

This is the standard settings file, beside `pyproject.toml`, found
automatically. `--config other.yml` uses another one. Every key is commented
in the file. A key left out keeps its built-in default, which is the
notebook's value, and an unknown key is an error.

| Key | Used for |
|---|---|
| `profile`, `direction`, `drive_root`, `local_root`, `log_dir` | the run |
| `mass_subpath`, `mirror_dirs` | the folder pairs |
| `after`, `before` | date window on source files (`after` was the notebook's cutoff) |
| `mass_extension`, `mass_skip_pattern`, `skip_unchanged` | mass files |
| `match:` `threshold`, `max_differing_words`, `min_shared_words`, `max_word_shift`, `sensitive_pattern`, `mask_words`, `stopwords` | the `modern` merge rules |
| `exclude`, `shallow`, `keep` | folder rules (`modern`: exact folder names, ignoring case) |
| `skip_files`, `mtime_tolerance` | file rules (`modern`) |
| `components:` | replace a single component, e.g. `{backup: legacy-folder}` |

**Keep `.git` in `exclude`.** The built-in defaults (the notebook's list) don't
include it. A sync run with a settings file that leaves it out would send
target repositories to the Recycle Bin.

## Components

| Seam | `notebook` | `modern` |
|---|---|---|
| `locator` | `first-drive`: the first drive with `PortFiles` | `strict-drive`: fails on none or several; `explicit` whenever `drive_root` is set |
| `selector` | fixed filter | `mass_skip_pattern` |
| `store` | `notebook-odt` | `modern-odt` |
| `merger` | `notebook` | `modern` |
| `backup` | `none` (or `legacy-folder`) | the same |
| `dir_rules` | `notebook`: regex search | `exact` |
| `decider` | `notebook`: `testfilepairs` | `modern`: `skip_files`, `mtime_tolerance` |
| `reporter` | `notebook`: reports in target roots | `log-dir` |

To add an implementation: write a class with the seam's method (see
`interfaces.py`), add one line to `REGISTRY` in `config.py`, and select it in a
profile or under `components:`.

## Notebook defects kept by the `notebook` profile

These are numbered as in `runjupyter\DEFECTS_STUDY.md`:

- **D2:** the `venv` skip rule never matches.
- **D3:** folder rules are substring matches.
- **D8:** the first drive found wins.
- **D10:** text before the first date is lost on rewrite.
- **D11:** the order of added entries comes from a set, so it varies between runs.
- **D12:** 19 of 20 matching words counts as different.
- **D13:** one bad date fails the whole file.
- **D14 (new):** when the first source entry shares no words with the first
  candidate, every score is truncated to an integer, so near-duplicates are
  added. Combined with D11 this makes runs unstable: a later run can drop
  entries an earlier one added.

Deliberate differences from the notebook, even under the `notebook` profile:
- a target mass file with nothing to add is left alone (`skip_unchanged`);
- mass files are subject to the date window too;
- read errors carry their cause;
- a failed write is reported where the notebook stopped.

## Tests

```
uv run --extra test pytest tests -q
```

| File | Checks |
|---|---|
| `test_copyindate_notebook.py` | `notebook` plugins against the frozen notebook code (`tests/legacy_oracle`), exactly |
| `test_copyindate_behaviour.py` | the 14 hand-checkable merge cases, `notebook` behaviour |
| `test_copyindate_modern_behaviour.py` | the same cases with the `modern` rules |
| `test_copyindate_modern.py` | matcher, merger, store, folder rules, decider, locator |
| `test_copyindate_modes.py` | `--sync`, `--filecopy-all`, dates, CLI and the run log |
| `test_copyindate_pipeline.py` | settings, profiles, direction, the full run |
| `test_dir_setup.py` | folder setup, its stand-alone command, and `--file-setup` on a new drive |

## Code map

| File | Holds |
|---|---|
| `interfaces.py` | the seams (Protocols) and shared value types: `CopyDecision`, `DateWindow`, `MergeContext`, reports |
| `notebook.py` | the `notebook` plug-ins: exact ports of the notebook and PyLibNLG code |
| `modern.py` | the `modern` plug-ins: `EntryMatcher`, `ModernMerger`, `ModernOdtStore`, folder and file rules |
| `config.py` | `Settings` (built-in defaults), `REGISTRY` of implementations, `PROFILES`, the settings-file loader |
| `merge.py` | job A: the mass-file merge |
| `mirror.py` | job B: the folder copy; `copy_selected` for `--filecopy-all` |
| `sync.py` | `--sync`: `plan_sync` (reads only), `apply_sync`, `recycle` |
| `dir_setup.py` | `ensure_folders` for `--file-setup`, and its stand-alone command |
| `pipeline.py` | `run`: roots, direction, folder checks, the three modes, sync confirmations |
| `cli.py` | the command line and the run log |
