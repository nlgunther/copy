"""The large files a run held back: match the person's answer to them, and ask.

Example:
    select_large(held, r'video.mp4, "C:\\Data\\big, old.zip"')
    # -> Selection(chosen=[LargeFile(...), LargeFile(...)], unmatched=[], ambiguous=[])
"""
import re
from dataclasses import dataclass, field
from pathlib import PureWindowsPath
from typing import Callable

from loguru import logger

from .interfaces import LargeFile


@dataclass
class Selection:
    chosen: list[LargeFile] = field(default_factory=list)
    unmatched: list[str] = field(default_factory=list)    # names fitting no held file
    ambiguous: list[str] = field(default_factory=list)    # names fitting several

    @property
    def is_clear(self) -> bool:
        return not (self.unmatched or self.ambiguous)


def split_answer(answer: str) -> list[str]:
    """Names separated by commas or semicolons; double quotes protect a name containing either.

    Example:
        split_answer('a.zip, "b, c.zip"')  # -> ['a.zip', 'b, c.zip']
    """
    names = [quoted or plain.strip() for quoted, plain in re.findall(r'"([^"]+)"|([^",;]+)', answer)]
    return [name for name in names if name]


def select_large(held: list[LargeFile], answer: str) -> Selection:
    """Match each name to a held file by the end of its source path, ignoring case.

    So 'big.zip', 'Data\\big.zip' and the full path all find C:\\Data\\big.zip.
    """
    selection = Selection()
    for name in split_answer(answer):
        wanted = _parts(name)
        matches = [f for f in held if wanted and _parts(f.source)[-len(wanted):] == wanted]
        if not matches:
            selection.unmatched.append(name)
        elif len(matches) > 1:
            selection.ambiguous.append(name)
        elif matches[0] not in selection.chosen:
            selection.chosen.append(matches[0])
    return selection


def _parts(path: str) -> tuple[str, ...]:
    # PureWindowsPath accepts / and \ alike, on any system.
    return tuple(part.lower() for part in PureWindowsPath(path).parts)


def ask_large(held: list[LargeFile], read: Callable[[str], str] = input) -> list[LargeFile]:
    """Ask which held files to copy, until every name given fits exactly one; Enter means none."""
    # Logged (stderr) rather than put in the prompt, so it shows even when stdout is redirected.
    logger.warning("Copy any of these {} file(s)? Type names or paths separated by commas "
                   "(quotes around a name containing a comma), or press Enter for none.", len(held))
    while True:
        try:
            selection = select_large(held, read("Copy: "))
        except EOFError:     # no one to ask, e.g. a scheduled run
            logger.warning("No answer available; none of the large files will be copied")
            return []
        if selection.is_clear:
            return selection.chosen
        for name in selection.unmatched:
            logger.warning("Not in the list: {}", name)
        for name in selection.ambiguous:
            logger.warning("Several files fit {}; give more of the path", name)
        logger.warning("Nothing copied yet. Type the whole list again, or press Enter for none.")
