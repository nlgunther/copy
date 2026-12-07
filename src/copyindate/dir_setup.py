"""Create the folder layout copyindate needs under a root, skipping folders already there.

The Python equivalent of
    mkdir D:\\PortFiles\\NLGFiles\\NLGMassFiles D:\\Downloads D:\\.ipynb_checkpoints
for setting up a new drive. Only empty folders are created; nothing is ever
overwritten or deleted.

Used by `copyindate --file-setup` (-fs), which runs it on the target side
before copying. It can also be run on its own:

    uv run python -m copyindate.dir_setup D:\\            # folders from copyindate.yml
    uv run python -m copyindate.dir_setup D:\\ --dry-run  # only list what is missing
"""
import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

from loguru import logger


@dataclass
class FolderSetup:
    """What ensure_folders found and did, as absolute paths."""
    created: list[str] = field(default_factory=list)
    present: list[str] = field(default_factory=list)


def ensure_folders(root: str | Path, subpaths: list[str], dry_run: bool = False) -> FolderSetup:
    """Create each root/subpath that is missing, with any missing parents.

    The root itself must already exist: a missing root usually means the drive
    is not plugged in or the letter is wrong, and creating it would hide that.
    A file where a folder should be is an error, never replaced.

    Example:
        ensure_folders("D:\\\\", ["PortFiles/NLGFiles/NLGMassFiles", "Downloads"])
        # -> FolderSetup(created=['D:\\\\PortFiles\\\\NLGFiles\\\\NLGMassFiles', 'D:\\\\Downloads'], present=[])
    """
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"Root folder {root} does not exist; is the drive connected?")
    setup = FolderSetup()
    for subpath in subpaths:
        folder = root / subpath
        if folder.is_dir():
            setup.present.append(str(folder))
            continue
        blocking = next((p for p in [folder, *folder.parents] if p.exists() and not p.is_dir()), None)
        if blocking:
            raise NotADirectoryError(f"{blocking} is a file, so folder {folder} cannot be created")
        if not dry_run:
            folder.mkdir(parents=True)
        setup.created.append(str(folder))
        logger.info("{} {}", "Would create" if dry_run else "Created", folder)
    if setup.present:
        logger.debug("Already present: {}", setup.present)
    return setup


def main(argv: list[str] | None = None) -> int:
    from .config import find_standard_config, load_settings   # here, so ensure_folders has no config dependency
    parser = argparse.ArgumentParser(prog="python -m copyindate.dir_setup",
                                     description="Create the copyindate folder layout under ROOT.")
    parser.add_argument("root", help=r"the root to set up, e.g. D:\ ")
    parser.add_argument("--config", help="settings file (default: copyindate.yml)")
    parser.add_argument("--dry-run", action="store_true", help="only list the folders that are missing")
    args = parser.parse_args(argv)
    settings = load_settings(args.config or find_standard_config())
    setup = ensure_folders(args.root, [settings.mass_subpath, *settings.mirror_dirs], args.dry_run)
    print(f"{len(setup.created)} {'to create' if args.dry_run else 'created'}, {len(setup.present)} already present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
