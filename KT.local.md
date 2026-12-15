# KT — copyindate2code

> Last updated: 2026-10-12T15:02 | Trigger: manual | Staleness: Fresh

---

## 1. Project Overview

`copyindate2code.py` is a single-module CLI that keeps a USB drive and a local machine in step. It does two backups: (1) a **merge** of date-tagged "mass" `.odt` files (every paragraph starts `<M/D/YYYY>`), where a story from the target is added only if no source story for that date is an exact or near match (cosine similarity); (2) a **one-way conditional sync** of several top-level folders, copying only stale files subject to exclude/shallow/keep folder rules, an extension skip, a cutoff date and a future-mtime guard. It replaces a Jupyter notebook export and succeeds where the abandoned `copy_old` (`sync_agent`) package failed.
Current status: **Active Development** — refactor complete and sandbox-tested on Linux; not yet run on Windows against the real USB drive.

---

## 2. Goals & Constraints

**Goals:**
- Exact functional parity with the notebook (`old_code/copyindate2code-.py`), minus its dead cells and bugs (see §5).
- Every former hard-coded value (`FROM_USB`, `WINDOWS`, `SAVE_LEGACY`, cutoff, folder lists, threshold…) is a `Settings` field settable by CLI flag or YAML config; CLI wins.
- Follow `ken-code-quality`: small single-purpose functions, loguru logging, fail loud.

**Constraints:**
- Python 3.10+ (`X | Y` hints); Windows primary (`pywin32` for drive discovery).
- Deps: `odfpy`, `python-dateutil`, `pyyaml`, `loguru`, `pywin32` (Windows).
- Must not repeat the `copy_old` failures: no changed copy rules, no swallowed errors, no docs ahead of code.

**Non-goals:** two-way sync, deletion propagation, tolerance windows on mtime, ODT formats other than the `<M/D/YYYY>` paragraph convention.

---

## 3. Prototypes & Examples

- `old_code/copyindate2code-.py` — untouched notebook export (reference for behaviour).
- `../copy_old/oldcode/` — original helpers (`similarity.py`, `proc_docs.py`, `nlgutls.py`) now inlined in the module.
- Usage: `python copyindate2code.py --from-usb`, `--no-from-usb --save-legacy`, `--usb-root E:\ --cutoff 2021-01-01 --config my.yml`. Config file `copy_config.yml` (keys = flag names with underscores; legacy `gdrive` key ignored).

---

## 4. Architecture & Key Files

```
copy/
├── copyindate2code.py   # ~420 lines, whole tool
├── old_code/            # original notebook export (reference, do not edit)
└── KT.md
```
Inside `copyindate2code.py`:
- **Settings** (frozen dataclass, one field per option, help in field metadata) → `build_parser()` generates flags from it → `resolve_settings()` merges defaults < YAML < CLI.
- **Plan**: `find_usb_root`, `build_plan` → `SyncPlan(mass_dirs, dir_pairs)`; validates all directories before any write. `from_usb` swaps source/target.
- **Part 1 (merge)**: `similarity`, `squash`, `tokenize`, `parse_stories`, `read_stories`, `write_stories`, `novel_stories`, `merge_story_dicts`, `archive_to_legacy`, `merge_mass_files`.
- **Part 2 (sync)**: `CopyRules`, `should_copy` (pure), `copy_tree`, `sync_directories` (writes `copied_*.txt` / `problems_*.txt` to each target).
- Notebook name `.odt` ignore pattern `(?i)\d{4,}|copy` skips dated files and copies.

---

## 5. Recent Decisions & Rationale

- **2026-10-12** — Added "Design notes" docstring and why-comments capturing `copy_old` lessons. Why: that attempt dropped rules, added a 30 s mtime tolerance, reversed merge direction, swallowed parse errors and wrote docs/KT ahead of the code.
- **2026-10-12** — Deliberate deviations from the notebook: (a) `--save-legacy` archives only successfully merged files (notebook also moved failed ones, losing the target); (b) `copied_*/problems_*` logs use real newlines (notebook wrote a literal `\n`); (c) dropped dead cells (duplicate "consolidated" sync, `CORRECT` one-off, stray bare `.ipynb_checkpoints` source entry); (d) all directories validated up front.
- **2026-10-12** — Inlined `similarity`/ODT parsing instead of importing from `PyLibNLG`/`nlgutls`; dropped numpy and per-story hashing (squashed string is the key). Why: standalone module, same results.
- **2026-10-12** — Config precedence defaults < YAML < CLI; booleans via `--x/--no-x`; `windows` defaults to `os.name == "nt"`.
- **2026-10-12** — Linux USB discovery searches `/run/media/*/*` for `PortFiles` (notebook's `find_dir` was undefined); `--usb-root` bypasses detection.

---

## 6. Open Questions & Blockers

1. Skip pattern `\.eml$|venv` is tested against the extension only (as in the notebook), so `venv` never matches. Keep, or skip any path containing `venv`? Owner: Ken. Added: 2026-10-12.
2. Windows run against the real USB drive not yet done; Linux detection path unverified on real hardware. Owner: Ken. Added: 2026-10-12.
3. Which of the deviations in §5 does Ken want reverted for strict parity? Owner: Ken. Added: 2026-10-12.

---

## 7. Next Steps

1. Run on Windows with a small test tree (`--log-level DEBUG`, `--save-legacy` off first) and compare against the notebook's output.
2. Add `tests/` (pytest) for `should_copy`, `novel_stories`, `parse_stories`, `copy_tree`, settings precedence; then a `TEST_GUIDE.md`.
3. Add `pyproject.toml`/requirements listing the deps above.
4. Decide open question 1; consider a `--dry-run` flag (not in the original).
5. Generate `MANIFEST.txt` per `ken-manifest-verify` once tests exist.

---

## 8. Last Updated

2026-10-12T15:02 | Trigger: manual | Staleness: Fresh — Initial KT creation after refactor of `copyindate2code.py` and review of `copy_old`.
