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

**New here?** Start with "The routine update" just below. It's the
notebook's job, step by step.

## The routine update: what the notebook did

This is the everyday job. It's what Run All Cells in the old notebook did, done
with one command.

**What the notebook did on each run** (with `FROM_USB = True`):

1. Found the USB drive: the first drive letter with a `PortFiles` folder at its root.
2. **Merged the mass files.** For every `.odt` file in
   `PortFiles\NLGFiles\NLGMassFiles` on both sides, it added the drive's new
   dated entries to the laptop's copy. Files only on the drive were copied over.
3. **Copied newer files** from the drive's `PortFiles`, `Downloads` and
   `.ipynb_checkpoints` to the same folders under `C:\Users\nlgun`. It copied
   only files that were missing or older on the laptop, and skipped the
   excluded and shallow folders.

With `FROM_USB = False`, the same thing happened in the other direction.
`copyindate` does all three steps in one run, in the same order.

### Step by step

**1. Plug in the drive and check its letter.** `copyindate.yml` expects `D:\`
(`drive_root`). If Windows gave it another letter, add `--drive-root E:\` (for
example) to every command below. See
["Using a different drive letter"](#using-a-different-drive-letter).

**2. Open a terminal in the project folder:**

```
cd C:\Users\nlgun\personal\nlgcode\copy
```

**3. Choose the direction:**

| You want to | Notebook setting | Add to the command |
|---|---|---|
| bring the drive's changes to the laptop | `FROM_USB = True` | nothing (the default) |
| bring the laptop's changes to the drive | `FROM_USB = False` | `--to drive` |

**4. Dry run: see what would happen, change nothing.**

```
uv run copyindate
```

(or `uv run copyindate --to drive`)

**5. Read the output.** These lines matter:

| Line | What to check |
|---|---|
| `Run merge+mirror (merge): D:\ -> C:\Users\nlgun (dry run, …)` | the direction is the one you want, and it says **dry run** |
| `Mass files: 2 source file(s) outside the date window, left out` | mass files not modified since `after` (2020-01-01) are skipped |
| `Mass files: N written, M unchanged, P problems (dry run)` | N files would be rewritten; files with nothing new are left alone |
| `… source version kept over near-duplicate: '…' / '…'` | an entry exists on both sides in slightly different wording; the newer file's wording wins |
| `WARNING … kept both: …` | two similar entries both kept, because a number or password-like word differs, or words moved |
| `WARNING … long-text anomaly …` | two long entries count as the same although several words differ |
| `Mirror done: X copied, N large held back, 0 problems (dry run); {…}` | one line per folder; X files would be copied |
| `N large file(s) held back, not copied:` | files of 5 GB or more; with `--apply` you're asked which to copy (see "Large files") |

Numbers and password-like words show as `***` in these lines. The full detail
of every run is in `logs\copyindate_<date>.log`.

**6. Apply.** This writes to the target side only. The source side is only
read. Rewritten mass files are backed up first, to `legacy\<name>_<date>.odt`
in the mass-files folder, because `copyindate.yml` sets
`components: {backup: legacy-folder}`. The file is copied, so it stays in
place; a second backup on the same day gets the time added to its name.

```
uv run copyindate --apply
```

(or `uv run copyindate --to drive --apply`)

**7. Check the result.**
- **Last line:** it should show no `ERROR … problem(s)` line. The exit code is
  0 on success and 1 if any file had a problem.
- **Problems:** they're listed as warnings during the run, and in
  `logs\<date-time>_<folder>_problems.txt`.
- **Copies:** everything copied is listed in `logs\<date-time>_<folder>_copied.txt`.
- **Undoing a mass-file merge:** copy the file back from the `legacy\` folder.

### Keeping both machines up to date (round trip)

When both the drive and the laptop have new work, run the two directions one
after the other, drive → laptop first:

```
uv run copyindate --apply
uv run copyindate --to drive --apply
```

The first run brings the drive's new entries and files to the laptop. The
second then takes the combined result back to the drive. Dry-run each
direction first, as in steps 4 and 5.

### Updating only part

| Only | Run |
|---|---|
| the mass files | `uv run copyindate --only merge --apply` |
| the folders (`PortFiles`, `Downloads`, `.ipynb_checkpoints`) | `uv run copyindate --only mirror --apply` |
| files changed since a date | add `--after 2026-12-01` |

### Doing exactly what the notebook did

`copyindate.yml` uses the `modern` rules, which fix the notebook's defects (see
"The `modern` merge rules" below). To get the notebook's own behaviour, defects
included, use the ready-made `notebook.yml`:

```
uv run copyindate --config notebook.yml            # dry run
uv run copyindate --config notebook.yml --apply
```

It searches for the drive as the notebook did, rewrites every shared mass file,
keeps no backups and uses the notebook's exclude list. Two cautions:

- That exclude list doesn't skip `.git` folders, so git repositories under
  `PortFiles` are copied file by file. That can fail on read-only git files, or
  orphan commits on the target.
- One deliberate difference remains: mass files older than the `after` date
  (2020-01-01) are skipped, where the notebook merged them. Add
  `--after 1900-01-01` to include them.

### Notebook settings and where they went

| In the notebook | In copyindate |
|---|---|
| `FROM_USB = True` / `False` | default / `--to drive` (`direction:` in `copyindate.yml`) |
| `SAVE_LEGACY` | `components: {backup: legacy-folder}` or `{backup: none}`; `legacy-move` is the notebook's exact rename |
| the drive search for `PortFiles` | `drive_root: 'D:\'` (or `null` to search), `--drive-root` |
| the local root, the parent of `runjupyter` | `local_root: 'C:\Users\nlgun'`, `--local-root` |
| `'PortFiles Downloads .ipynb_checkpoints'` | `mirror_dirs:` |
| `NLGFiles\NLGMassFiles` | `mass_subpath:` |
| `cutoff = datetime(2020,1,1)` | `after:`, `--after` |
| `exclude`, `shallow_list`, `keep_list` | `exclude:`, `shallow:`, `keep:` |
| `sim_thresh = 0.95` | `match: threshold:` (`modern`), `threshold:` (`notebook`) |
| the name filter `\d{3}\d+\|copy` | `mass_skip_pattern:` |
| `copied_<date>.txt`, `problems_<date>.txt` in each target folder | `logs\` (`modern`); target folders (`notebook`) |

### If it stops

| Message | Meaning and fix |
|---|---|
| `Missing folders: [...]` | a folder pair is missing on one side. Wrong drive letter: use `--drive-root`. A new, empty drive: see "Setting up a new drive". |
| `Expected one drive with a top-level PortFiles folder` | `drive_root` is `null` and no drive, or several, have `PortFiles`: set `drive_root` or use `--drive-root`. |
| `ERROR … N problem(s)` | the run finished; N files couldn't be read or copied. See the warnings and `logs\…_problems.txt`. |
| `Copy failed: … Permission denied` | the target file is read-only or open in another program. |

## Using a different drive letter

`copyindate.yml` expects the drive at `D:\`. Check the letter before each run:
if another drive at `D:\` has the same folders, `copyindate` will use it
without complaint.

**For one run,** add `--drive-root`:

```
uv run copyindate --drive-root E:\              # dry run, E: -> laptop
uv run copyindate --drive-root E:\ --to drive   # dry run, laptop -> E:
```

Check that the `Run merge+mirror` line shows the right drive and direction,
then rerun the same command with `--apply`.

**For good,** change `drive_root` in `copyindate.yml`:

| Setting | Effect |
|---|---|
| `drive_root: 'E:\'` | always use E: (keep the single quotes) |
| `drive_root: null` | find the drive with a top-level `PortFiles` folder; stop if there are none or several |

For a new, empty drive, see "Setting up a new drive".

## Large files

Files of 5 GB or more are never copied without asking. They're held back,
everything else is copied, and then the run lists them and asks:

```
1 large file(s) held back, not copied:
   252.0 GB  source: C:\Users\nlgun\PortFiles\docsearch; target: D:\PortFiles\docsearch
Copy any of these 1 file(s)? Type names or paths separated by commas …, or press Enter for none.
Copy:
```

- **Answer** with file names or paths, separated by commas: `video.mp4, Data\old.zip`.
  Upper and lower case don't matter. Put a name that contains a comma in double
  quotes. Paths pasted from Explorer's "Copy as path" work as they are.
- **If a name isn't in the list, or fits several files,** nothing is copied and
  it asks again. Give more of the path to tell two files apart.
- **Change the limit** for one run with `--large-gb 20`, or for good with
  `large_gb:` in `copyindate.yml`. 1 GB is 1024³ bytes, as in Explorer.
- **A dry run** lists the large files but doesn't ask.
- **With no one to answer** (a scheduled run), none are copied.
- Only files that are due to be copied are listed, and an uncopied one is
  listed again on the next run. Add its name to `skip_files` to stop that.
- The limit covers the folder copy, `--filecopy-all` and `--sync`, in both
  profiles. The entry-by-entry merge of the mass files isn't limited.

### Finding large files: `bigfiles`

```
uv run bigfiles                            # 5 GB or more, under the current folder
uv run bigfiles C:\Users\nlgun             # under another folder
uv run bigfiles C:\ --large-gb 20          # 20 GB or more
uv run bigfiles C:\ > log.txt              # save the list; progress stays on screen
```

It prints size, date modified and path, largest first, once the search is
finished. It only reads sizes and changes nothing.

- **Links and junctions aren't followed**, so no file is counted twice.
- **Folders it can't read** are counted at the end; `-v` names them. For all of
  `C:\`, use a terminal run as administrator to reach more of them.
- **A file still being written** can show an out-of-date size, because Windows
  may not update the folder listing until the file is closed.
- **Cloud-only OneDrive files** are listed at full size although they take no
  space on the disk.

## All commands

```
uv run copyindate                       # dry run: drive -> local; shows what would happen
uv run copyindate --apply               # do it
uv run copyindate --to drive --apply    # local -> drive
uv run copyindate --only merge -v       # mass files only, per-file detail on screen
uv run copyindate --filecopy-all --apply        # mass files copied as whole files, no entry merge
uv run copyindate --sync                # dry run of a sync: lists copies, overwrites, deletions
uv run copyindate --sync --apply        # make every target equal its source (asks first)
uv run copyindate --after 2026-11-01 --before 2026-11-30   # only source files modified in November
uv run copyindate --large-gb 20 --apply # ask only about files of 20 GB or more
uv run bigfiles C:\Users\nlgun          # list files of 5 GB or more; changes nothing
uv run copyindate --profile notebook    # the exact notebook behaviour
uv run copyindate -fs --to drive --apply   # create missing folders on the target first (new drive)
```

- Without `--apply`, every command is a dry run that changes nothing.
- Command-line options override `copyindate.yml`.
- `--filecopy-all` and `--sync` can't be combined.
- Exit code: 0 on success, 1 if any file was recorded as a problem, 2 if a sync was cancelled.

## Recipes

| To | Run |
|---|---|
| back up the laptop to the drive | `uv run copyindate --to drive --apply` |
| bring the drive's changes to the laptop (the notebook's usual run) | `uv run copyindate --apply` |
| do exactly what the notebook did | `uv run copyindate --config notebook.yml --apply` |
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
4. **Apply.** Copies first, then deletions. Large files are held back and
   asked about at the end (see "Large files").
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
- `<YYYY_MM_DD_HHMMSS>_<folder>_{copied,problems,deleted,kept_newer,large}.txt` are the
  reports of each run. `large` lists every file held back, including any you then chose to copy. The `notebook` profile writes its `copied_`/`problems_`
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
| `large_gb` | size at which a file is held back and asked about (5) |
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
| `backup` | `none` (or `legacy-move`: the notebook's rename, which loses text before the first date with the `modern` store) | `none` (or `legacy-folder`: a copy, never overwriting an earlier backup) |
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
- files of `large_gb` or more are held back and asked about;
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
| `test_large_copies.py` | the copy limit: holding back, reading the answer, every mode |
| `test_bigfiles.py` | the `bigfiles` scan and command |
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
| `large_copies.py` | `ask_large` and `select_large`: the question about held-back files |
| `bigfiles.py` | the `bigfiles` command, `find_large_files`, and the 5 GB default |
| `dir_setup.py` | `ensure_folders` for `--file-setup`, and its stand-alone command |
| `pipeline.py` | `run`: roots, direction, folder checks, the three modes, sync confirmations |
| `cli.py` | the command line and the run log |
