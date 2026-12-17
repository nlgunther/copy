"""copyindate command line. Routing and printing only; the work is in pipeline.run."""
import argparse
import datetime
import sys
from pathlib import Path

from loguru import logger

from .bigfiles import DEFAULT_LARGE_GB, gb_argument
from .config import find_standard_config, load_settings
from .large_copies import ask_large
from .pipeline import JOBS, run

DIRECTION_BY_OPTION = {"local": "to_local", "drive": "to_drive"}

_EPILOG = """
examples:
  copyindate                          # dry run, drive -> local, standard settings (copyindate.yml)
  copyindate --apply                  # do it
  copyindate --to drive --apply       # local -> drive
  copyindate --only merge -v          # mass files only, per-file detail
  copyindate --filecopy-all --apply   # mass files copied as whole files, no entry merge
  copyindate --sync                   # dry run: what --sync would copy, overwrite and delete
  copyindate --sync --apply           # make targets equal sources; asks before deleting
  copyindate --after 2026-11-01       # only source files modified on or after that day
  copyindate --large-gb 20 --apply    # hold back (and ask about) only files of 20 GB or more
  copyindate -fs --to drive --after 1900-01-01 --apply   # set up and fill a new drive
"""


def _date(text: str) -> datetime.date:
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a YYYY-MM-DD date: {text!r}")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="copyindate", epilog=_EPILOG,
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                description="Merge dated-line mass files and mirror folders between "
                                            "a drive (D:) and the local machine.")
    p.add_argument("--to", choices=DIRECTION_BY_OPTION,
                   help="direction: local = drive -> local (default), drive = local -> drive")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--filecopy-all", action="store_true",
                      help="copy mass files as whole files (stale-file rule) instead of merging entries")
    mode.add_argument("--sync", action="store_true",
                      help="make every target equal its source, deleting target-only files "
                           "(Recycle Bin); asks for confirmation")
    p.add_argument("-fs", "--file-setup", action="store_true",
                   help="first create the folders missing on the target side (empty folders only, "
                        "skipping those present; also in a dry run), e.g. on a new drive")
    p.add_argument("--after", type=_date, help="only source files modified on or after YYYY-MM-DD")
    p.add_argument("--before", type=_date, help="only source files modified on or before YYYY-MM-DD")
    p.add_argument("--large-gb", type=gb_argument, metavar="GB",
                   help="hold back files this size or larger, then ask which to copy "
                        f"(default: large_gb in the settings file, else {DEFAULT_LARGE_GB:g})")
    p.add_argument("--config", help="settings file (default: copyindate.yml at the project root)")
    p.add_argument("--profile", help="plug-in set: modern or notebook (default: from the settings file)")
    p.add_argument("--drive-root", help="drive root, e.g. D:\\ (overrides the settings file)")
    p.add_argument("--local-root", help="local root (overrides the settings file)")
    p.add_argument("--only", choices=JOBS, help="run one job: merge = mass files, mirror = folders")
    p.add_argument("--apply", action="store_true", help="write changes (default is a dry run)")
    p.add_argument("-v", "--verbose", action="store_true", help="per-file detail on screen")
    return p


def ask(question: str) -> bool:
    """Yes only for 'yes' or 'y'; anything else, including an empty answer, is no."""
    return input(f"{question} Type yes or no: ").strip().lower() in ("yes", "y")


def main(argv: list[str] | None = None, confirm=ask, choose_large=ask_large) -> int:
    args = _parser().parse_args(argv)
    logger.remove()
    logger.add(sys.stderr, level="DEBUG" if args.verbose else "INFO")
    config = args.config or find_standard_config()
    settings = load_settings(config, profile=args.profile, drive_root=args.drive_root,
                             local_root=args.local_root, direction=DIRECTION_BY_OPTION.get(args.to),
                             after=args.after, before=args.before, large_gb=args.large_gb)
    log_file = Path(settings.log_dir) / f"copyindate_{datetime.date.today():%Y_%m_%d}.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    log_handler = logger.add(log_file, level="DEBUG", encoding="utf-8")
    try:
        logger.info("Settings file: {}; run log: {}", config or "none (notebook defaults)", log_file)
        mode = "sync" if args.sync else "filecopy" if args.filecopy_all else "merge"
        report = run(settings, dry_run=not args.apply, jobs=(args.only,) if args.only else JOBS,
                     mode=mode, confirm=confirm, setup_target=args.file_setup,
                         choose_large=choose_large)
    finally:
        logger.remove(log_handler)  # closes the log file
    if report.cancelled:
        return 2
    if report.problem_count:
        logger.error("{} problem(s); see the warnings above and {}", report.problem_count, log_file)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
