# KT — copy (copyindate + sync-agent)

> Last updated: 2026-12-05T08:10 | Trigger: manual | Staleness: Stale

⚠️ HIL NOTICE — 2026-12-05
The previous KT (written 2026-05-18) described `sync_agent` only, and listed a
MANIFEST.txt and verify_install.py that do not exist. Its architecture, status,
decisions and next steps were all replaced. Ken to confirm:
(a) `sync_agent` is to be retired once `copyindate` has a `modern` profile;
(b) `docs/sync_agent_handoff.md` (2026-10-03) is superseded and can be deleted.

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

Every decision sits behind a swappable component. The `notebook` profile
reproduces Run All Cells exactly, defects included, as a correctness baseline.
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
- The original PyLibNLG libraries are in `oldcode/` and copied into `tests/legacy_oracle/`.
- Usage: `docs/COPYINDATE.md`.

## 4. Architecture & Key Files

```
src/copyindate/
  interfaces.py   seams (Protocols), CopyDecision enum, RunTimes, Roots, reports, Components
  merge.py        job A core: select, copy unique, merge common, skip unchanged, backup, write
  mirror.py       job B core: os.walk + DirRules + CopyDecider + ReportWriter
  notebook.py     `notebook` plugin set: exact ports of the notebook and PyLibNLG code
  config.py       Settings (notebook defaults), REGISTRY seam->name->factory, PROFILES, YAML loader
  pipeline.py     run(): locate roots, apply direction, check folders, merge then mirror
  cli.py          argparse: --to local|drive --config --profile --drive-root --local-root --only --apply -v
copyindate.yml    standard settings (direction to_local, D:\ and C:\Users\nlgun, exclude + .git); auto-found
tests/
  legacy_oracle/  frozen notebook cells (notebook_cells.py) + similarity/proc_docs/nlgutls
  test_copyindate_notebook.py   differential tests, package vs oracle
  test_copyindate_pipeline.py   config, locator, run, CLI
  test_sync.py                  sync_agent tests (unchanged)
src/sync_agent/   earlier package (content/mirror CLI); unchanged
docs/COPYINDATE.md
```

The seams are `locator`, `selector`, `store`, `merger`, `backup`, `dir_rules`,
`decider` and `reporter`. A profile maps each seam to an implementation name;
`components:` in YAML overrides single seams. An explicit `drive_root` switches
the locator to `explicit`.

## 5. Recent Decisions & Rationale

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

## 6. Open Questions & Blockers

1. Run a characterisation check against real data: the notebook and
   `copyindate --profile notebook` on copies of the same folders. Owner: Ken. Added 2026-12-05.
2. Decisions the `modern` profile needs (from PLAN.md §11):
   - D10: keep the text before the first date, fail on it, or drop it;
   - D12: add an epsilon or not;
   - strict `%m/%d/%Y` dates or `dateutil`;
   - legacy backup on by default.
   Owner: Ken. Added 2026-12-05.
3. Tests so far have run on Linux only; they need a Windows run
   (`uv run --extra test pytest tests -q`). Owner: Ken. Added 2026-12-05.
4. Retire `sync_agent` and `docs/sync_agent_handoff.md`? Owner: Ken. Added 2026-12-05.

## 7. Next Steps

0. Build the `modern` merger first: deterministic, no D14, so repeated runs are stable.
1. Ken: run the tests on Windows, then a dry run, `uv run copyindate -v`, and compare with the notebook.
2. Build the `modern` plugin set, one seam at a time, with contract tests shared by both sets.
3. Add a `calibrate` helper for similarity thresholds once alternative measures exist.
4. Retire `sync_agent` (code, tests, docs) after `modern` covers it.

## 8. Last Updated

2026-12-05T08:10 | manual | Stale (sections 1, 2, 4, 5, 6 and 7 rewritten): the
`copyindate` package with the `notebook` profile and oracle tests was added
(95 tests pass on Linux), and the old sync_agent-only KT was replaced.
