# KT — copy (copyindate + sync-agent)

> Last updated: 2026-12-16T13:00 | Trigger: manual | Staleness: Fresh

⚠️ HIL NOTICE — 2026-12-05
Still open from the morning: confirm retiring `sync_agent` and `docs/sync_agent_handoff.md`.

---

## 1. Project Overview

Replaces the Jupyter notebook
`runjupyter\copyindate091926_newmachine_one_run_path.ipynb` with an installable
command, `copyindate`. It does two jobs:

1. Merge dated-line `.odt` "mass files" (`<m/d/yyyy>text` paragraphs) between a
   drive (D:) and the local machine (C:\Users\nlgun). A source line wins over a near-identical
   target line; lines new to the target are kept.
2. One-way conditional mirror of folders, copying only stale files, with
   exclude, shallow, keep and cutoff rules.

Every decision sits behind a swappable component and every rule is a setting in
`copyindate.yml`. Profile `modern` (default) applies Ken's rules with the
notebook's defects fixed; profile `notebook` reproduces Run All Cells exactly,
defects included, as a correctness baseline. Modes: entry merge (default),
`--filecopy-all`, `--sync` (Recycle Bin, confirmations); `--after`/`--before`.
The older `sync_agent` package (same repo) is the earlier attempt and is kept
for now.

Current status: Active Development

## 2. Goals & Constraints

**Goals:**
- `uv run copyindate --apply` gives the same results as Run All Cells (the `notebook` profile).
- The oracle tests prove that equivalence against the frozen notebook code.
- A `modern` profile fixes defects D1–D14, one component at a time.
- Dry-run by default; non-zero exit code when any problem is recorded.

**Constraints:**
- Python 3.10+, `src/` layout, loguru logging.
- Windows-primary. The drive search tries the letters A–Z, so pywin32 is not needed.
- The package never imports the oracle; numpy is only needed by the tests.

**Non-goals:**
- Two-way sync. Propagating deletions in the mirror.
- Fixing defects inside the `notebook` profile.

## 3. Prototypes & Examples

- Notebook (authoritative): `C:\Users\nlgun\runjupyter\copyindate091926_newmachine_one_run_path.ipynb`.
  The nbconvert export is the `.py` beside it.
- Defect study and the earlier plan: `runjupyter\DEFECTS_STUDY.md` (D1–D13), `runjupyter\PLAN.md` (rev 2).
- The original PyLibNLG libraries are frozen in `tests/legacy_oracle/`; the `oldcode/` originals were
  deleted 2026-12-15 and remain in git history. `old_code/copyindate2code.py` is the notebook export;
  the root `copyindate2code.py` is an earlier standalone script (October).
- Usage: `docs/COPYINDATE.md`.

## 4. Architecture & Key Files

```
src/copyindate/
  interfaces.py   seams (Protocols), CopyDecision enum, RunTimes, Roots, reports, Components
  merge.py        job A core: select, copy unique, merge common, skip unchanged, backup, write
  mirror.py       job B core: os.walk + DirRules + CopyDecider + ReportWriter
  notebook.py     `notebook` plugin set: exact ports of the notebook and PyLibNLG code
  modern.py       `modern` plugin set: EntryMatcher/ModernMerger, ModernOdtStore, ExactDirRules,
                  ModernCopyDecider, LogDirReportWriter, StrictDriveLocator, LegacyCopyBackup
  sync.py         --sync: plan_sync (read-only) / apply_sync; recycle() via send2trash
  dir_setup.py    ensure_folders: create missing target folders (--file-setup / -fs); also python -m
  config.py       Settings (notebook defaults), REGISTRY seam->name->factory, PROFILES, YAML loader
  pipeline.py     run(): locate roots, apply direction, check folders; modes merge|filecopy|sync
  cli.py          argparse: --to --filecopy-all --sync --after --before --config --profile
                  --drive-root --local-root --only --apply -v; run log in log_dir
copyindate.yml    standard settings (direction to_local, D:\ and C:\Users\nlgun, exclude + .git); auto-found
tests/
  legacy_oracle/  frozen notebook cells (notebook_cells.py) + similarity/proc_docs/nlgutls
  test_copyindate_notebook.py   differential tests, package vs oracle
  test_copyindate_pipeline.py   config, locator, run, CLI
  test_copyindate_behaviour.py / test_copyindate_modern_behaviour.py   14-case spec per profile
  test_copyindate_modern.py     modern components;  test_copyindate_modes.py   sync, filecopy, dates
  test_dir_setup.py             folder setup and -fs on a new drive
  test_sync.py                  sync_agent tests (unchanged)
src/sync_agent/   earlier package (content/mirror CLI); unchanged
docs/COPYINDATE.md
```

The seams are `locator`, `selector`, `store`, `merger`, `backup`, `dir_rules`,
`decider` and `reporter`. A profile maps each seam to an implementation name;
`components:` in YAML overrides single seams. An explicit `drive_root` switches
the locator to `explicit`.

## 5. Recent Decisions & Rationale

- **2026-12-15 (review):** `backup: legacy-folder` now copies the target to `legacy\` instead of
  moving it. The move made the `modern` store lose the text before the first date, because it
  reads that text from the target while writing. A second backup on the same day gets the time
  in its name instead of being skipped. The notebook's exact rename is `legacy-move`. Failed
  copies of source-only mass files and failed writes are now recorded as problems. pytest moved
  to the `test` extra; `setup.cfg` (stale `packages = sync_agent`) removed. Ken accepts the
  preamble loss from the 2026-12-07 apply, since the legacy copies hold the originals.
- **2026-12-11:** docs/COPYINDATE.md opens with "The routine update": the notebook's job, step by step (direction, dry run, reading the output, apply, check, round trip), plus a notebook-to-copyindate settings map. Also added `notebook.yml` for the notebook's exact behaviour (Ken).
- **2026-12-05:** `--file-setup` (`-fs`) and `dir_setup.py`, for setting up new
  drives (Ken). They create only missing target folders, never the root or
  source folders, and do it even in a dry run, since they're empty folders.
  The README now points to copyindate.
- **2026-12-05 (Ken, modern rules):**
  - Two entries are the same if at most 1 significant word differs (with at
    least 3 shared; the 3 was Claude's addition) OR their similarity is ≥ 0.95.
    A long-text anomaly is logged when only the 0.95 rule matched.
  - A differing number- or password-like word keeps both entries. So does a
    shared word moving more than 1 place, since order can change meaning.
  - The newer file wins a near-duplicate.
  - Kept-both cases are logged, masked.
  - Dates are tested on files, not entries.
  - `--sync` covers all pairs: target equal to source, newer target files need
    confirmation, deletions go to the Recycle Bin, excluded folders are
    untouched.
  - `--filecopy-all` applies the name filter.
  - `modern` is the default profile.
- **2026-12-05:** First real run, D: -> C:, done. The second run hit
  "Permission denied" on read-only git pack files and rewrote one mass file
  again. The cause is D11+D14: with a new hash seed per process, a
  near-duplicate added by one run is dropped by the next. Response: the
  standard `copyindate.yml` (direction, both roots, `.git` excluded); `--to
  local|drive`, default local, replaces `--reverse`; "usb" renamed "drive"
  throughout; failed mirror copies are logged as warnings.
- **2026-12-05:** A target mass file with nothing to add is left alone. The
  `skip_unchanged` setting defaults to true (Ken). "Nothing to add" is a per-date
  multiset comparison after the writer's clean-up. `skip_unchanged: false`
  restores the notebook's rewrite-everything behaviour for exact comparisons.
- **2026-12-05:** New package `copyindate` in this repo rather than reworking
  `sync_agent` (Ken chose option b). Its plugin design lets a defect-for-defect
  `notebook` profile coexist with a fixed one.
- **2026-12-05:** Built the core and the `notebook` profile first. This defers
  the D10, D12 and D13 decisions to the `modern` profile.

<details><summary>Older decisions (archived 2026-12-16)</summary>

- **2026-12-05:** Found D14. The notebook's `np.apply_along_axis` takes its
  dtype from the first score, and `similarity` returns the int 0 when nothing
  is shared, so every score is truncated and near-duplicates are added. The
  `notebook` merger reproduces it; the random differential test caught it.
- **2026-12-05:** Notebook `.odt` filter is `(?i)\d{3}\d+|copy` (4+ digits);
  `sync_agent` used `\d+`. `copyindate` follows the notebook.
- **2026-12-05:** Dry-run by default; `--apply` writes.
- **2026-12-05:** Differences from the notebook that don't change results:
  - read errors keep their cause;
  - a failed write is reported instead of stopping the run;
  - target folders are created only when a file is copied (same as the notebook).

</details>

## 6. Open Questions & Blockers

1. Run a characterisation check against real data: the notebook and
   `copyindate --profile notebook` on copies of the same folders. Owner: Ken. Added 2026-12-05.
2. ~~Decisions the `modern` profile needs (from PLAN.md §11):
   - D10: keep the text before the first date, fail on it, or drop it;
   - D12: add an epsilon or not;
   - strict `%m/%d/%Y` dates or `dateutil`;
   - legacy backup on by default.~~
   Resolved: D10 keep, D12 epsilon, strict dates; legacy backup is on in `copyindate.yml`. Owner: Ken. Added 2026-12-05.
3. ~~Tests so far have run on Linux only; they need a Windows run
   (`uv run --extra test pytest tests -q`).~~ Passed on Windows 2026-12-07. Owner: Ken. Added 2026-12-05.
4. Retire `sync_agent` and `docs/sync_agent_handoff.md`? Owner: Ken. Added 2026-12-05.

## 7. Next Steps

0. Offered, not yet decided by Ken: a `DRY RUN` banner at the start and end of every dry run, and
   masking only the digit/symbol part of a log word (`1)Wells` -> `***Wells`).
1. Try `--sync` as a dry run first; recycle() and the removable-drive check have not run on Windows yet.
2. Watch the false-positive rate of the sensitive-word guard (dates, amounts in entries) and tune `match:`.
3. Add a `calibrate` helper for similarity thresholds once alternative measures exist.
4. Retire `sync_agent` (code, tests, docs) after `modern` covers it.

## 8. Last Updated

2026-12-15T12:55 | manual | Fresh: review fixes (copying legacy backup, failed copies reported),
pyproject tidied, setup.cfg removed, sections 3-7 brought up to date; 177 tests pass on Linux.
2026-12-16T13:00 | manual (\ukt) | Fresh: review fixes committed (fe7c5bf); section 5 trimmed to 8
entries, 4 oldest archived. HIL notice on sync_agent retirement still open.
2026-12-05T12:35 | manual | Fresh: added --file-setup/-fs and dir_setup.py; 175 tests pass on Linux.
2026-12-05T12:15 | manual | Fresh: added the `modern` profile (default), `--sync`, `--filecopy-all`,
`--after`/`--before`, the run log, all rules in copyindate.yml; 165 tests pass on Linux.


2026-12-05T08:10 | manual | Stale (sections 1, 2, 4, 5, 6 and 7 rewritten): the
`copyindate` package with the `notebook` profile and oracle tests was added
(95 tests pass on Linux), and the old sync_agent-only KT was replaced.
