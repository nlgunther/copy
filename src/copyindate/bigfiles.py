"""bigfiles: list the really large files under a folder, largest first.

Results go to stdout and progress to stderr, so `bigfiles C:\\ > log.txt` saves only
the list. Reads file sizes, never file contents; changes nothing.

Example:
    bigfiles C:\\Users\\nlgun --large-gb 10
    #    252.0 GB  2026-12-15 10:25  C:\\Users\\nlgun\\PortFiles\\docsearch
"""
import argparse
import datetime
import os
import sys
from dataclasses import dataclass, field

from loguru import logger

GB = 1024 ** 3               # as Windows Explorer counts them
DEFAULT_LARGE_GB = 5.0       # "large" for bigfiles and for copyindate's copy limit
PROGRESS_EVERY = 100_000     # files between progress messages

_EPILOG = """
examples:
  bigfiles                            # files of 5 GB or more under the current folder
  bigfiles C:\\Users\\nlgun             # ... under another folder
  bigfiles C:\\ --large-gb 20          # ... of 20 GB or more
  bigfiles C:\\ > log.txt              # save the list; progress stays on screen
"""


@dataclass(frozen=True)
class SizedFile:
    path: str
    size: int
    modified: float

    def __str__(self) -> str:
        when = datetime.datetime.fromtimestamp(self.modified)
        return f"{in_gb(self.size):>10}  {when:%Y-%m-%d %H:%M}  {self.path}"


@dataclass
class ScanResult:
    large: list[SizedFile] = field(default_factory=list)     # largest first
    files_seen: int = 0
    unreadable: list[str] = field(default_factory=list)      # files and folders that could not be read


def in_gb(size: int) -> str:
    return f"{size / GB:,.1f} GB"


def to_bytes(gigabytes: float) -> int:
    """Size in bytes; ValueError unless positive and finite.

    Example:
        to_bytes(0.5)  # -> 536870912
    """
    if not 0 < gigabytes < float("inf"):
        raise ValueError(f"size in GB must be a positive number, not {gigabytes!r}")
    return int(gigabytes * GB)


def gb_argument(text: str) -> float:
    """argparse type for a size in GB."""
    try:
        to_bytes(float(text))
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a positive number of GB: {text!r}")
    return float(text)


def find_large_files(root: str, large_bytes: int) -> ScanResult:
    """Every file of at least large_bytes under root.

    Links and junctions are not followed, so nothing is counted twice and loops cannot occur.
    """
    result = ScanResult()
    folders = [str(root)]
    while folders:
        folder = folders.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    _visit(entry, folders, result, large_bytes)
        except OSError as e:     # e.g. a protected system folder; the scan goes on
            _record_unreadable(result, folder, e)
    result.large.sort(key=lambda f: f.size, reverse=True)
    return result


def _visit(entry: os.DirEntry, folders: list[str], result: ScanResult, large_bytes: int) -> None:
    try:
        if entry.is_symlink() or _is_junction(entry):
            return
        if entry.is_dir(follow_symlinks=False):
            folders.append(entry.path)
            return
        info = entry.stat(follow_symlinks=False)
    except OSError as e:
        _record_unreadable(result, entry.path, e)
        return
    result.files_seen += 1
    if result.files_seen % PROGRESS_EVERY == 0:
        logger.info("{:,} files checked, {} large so far; now in {}", result.files_seen,
                    len(result.large), os.path.dirname(entry.path))
    if info.st_size >= large_bytes:
        result.large.append(SizedFile(entry.path, info.st_size, info.st_mtime))


def _is_junction(entry: os.DirEntry) -> bool:
    # DirEntry.is_junction is new in Python 3.12; before that, compare the Windows reparse tag.
    # Other reparse points (OneDrive folders) must still be entered.
    if hasattr(entry, "is_junction"):
        return entry.is_junction()
    mount_point = 0xA0000003     # IO_REPARSE_TAG_MOUNT_POINT
    return getattr(entry.stat(follow_symlinks=False), "st_reparse_tag", 0) == mount_point


def _record_unreadable(result: ScanResult, path: str, error: OSError) -> None:
    logger.debug("Cannot read {}: {}", path, error)
    result.unreadable.append(path)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bigfiles", epilog=_EPILOG,
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                description="List the really large files under a folder, largest first.")
    p.add_argument("root", nargs="?", default=".", help="folder to search (default: the current folder)")
    p.add_argument("--large-gb", type=gb_argument, default=DEFAULT_LARGE_GB, metavar="GB",
                   help="smallest size listed, in GB (default: %(default)g)")
    p.add_argument("-v", "--verbose", action="store_true", help="also name what could not be read")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logger.remove()
    logger.add(sys.stderr, level="DEBUG" if args.verbose else "INFO")
    # A redirected stdout uses the Windows code page, which cannot encode every file name.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        logger.error("Not a folder: {}", root)
        return 2
    logger.info("Looking for files of {:g} GB or more under {}", args.large_gb, root)
    result = find_large_files(root, to_bytes(args.large_gb))
    for large in result.large:
        print(large)
    logger.info("{} large file(s), {} in all; {:,} files checked", len(result.large),
                in_gb(sum(f.size for f in result.large)), result.files_seen)
    if result.unreadable:
        logger.warning("{} file(s) or folder(s) could not be read{}", len(result.unreadable),
                       "" if args.verbose else "; -v names them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
