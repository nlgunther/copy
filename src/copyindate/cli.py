"""copyindate command line. Routing and printing only; the work is in pipeline.run."""
import argparse
import sys

from loguru import logger

from .config import find_standard_config, load_settings
from .pipeline import JOBS, run

DIRECTION_BY_OPTION = {"local": "to_local", "drive": "to_drive"}

_EPILOG = """
examples:
  copyindate                          # dry run, drive -> local, standard settings (copyindate.yml)
  copyindate --apply                  # do it
  copyindate --to drive --apply       # local -> drive
  copyindate --only merge -v          # mass files only, per-file detail
  copyindate --drive-root E:\\         # another drive this once
  copyindate --config other.yml       # settings file in place of copyindate.yml
"""


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="copyindate", epilog=_EPILOG,
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                description="Merge dated-line mass files and mirror folders between "
                                            "a drive (D:) and the local machine.")
    p.add_argument("--to", choices=DIRECTION_BY_OPTION,
                   help="direction: local = drive -> local (default), drive = local -> drive")
    p.add_argument("--config", help="settings file (default: copyindate.yml at the project root)")
    p.add_argument("--profile", help="plug-in set (default: notebook)")
    p.add_argument("--drive-root", help="drive root, e.g. D:\\ (overrides the settings file)")
    p.add_argument("--local-root", help="local root (overrides the settings file)")
    p.add_argument("--only", choices=JOBS, help="run one job")
    p.add_argument("--apply", action="store_true", help="write changes (default is a dry run)")
    p.add_argument("-v", "--verbose", action="store_true", help="per-file detail")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logger.remove()
    logger.add(sys.stderr, level="DEBUG" if args.verbose else "INFO")
    config = args.config or find_standard_config()
    logger.info("Settings file: {}", config or "none (notebook defaults)")
    settings = load_settings(config, profile=args.profile, drive_root=args.drive_root,
                             local_root=args.local_root,
                             direction=DIRECTION_BY_OPTION.get(args.to))
    report = run(settings, dry_run=not args.apply, jobs=(args.only,) if args.only else JOBS)
    if report.problem_count:
        logger.error("{} problem(s); see the warnings above", report.problem_count)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
