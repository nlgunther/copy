"""Settings, the component registry, and profiles (named plugin sets).

A profile names one registered implementation per seam. A YAML file can pick
a profile, override single components, and change any setting:

    profile: notebook
    direction: to_local
    components: {backup: legacy-folder}
    cutoff: 2020-01-01

Adding an implementation means one registry entry; no other code changes.
"""
import dataclasses
import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import yaml

from . import notebook
from .interfaces import Components, Roots, RunTimes

DIRECTIONS = ("to_local", "to_drive")
# Standard settings file: copyindate.yml at the project root (beside pyproject.toml),
# else in the current folder. Its values override the notebook defaults below.
STANDARD_CONFIG_NAME = "copyindate.yml"


@dataclass(frozen=True)
class Settings:
    """Everything a run needs besides the components. Defaults are the notebook's."""
    profile: str = "notebook"
    direction: str = "to_local"                     # drive -> local; notebook FROM_USB = True
    drive_root: str | None = None                   # None: search drive letters for drive_marker
    drive_marker: str = "PortFiles"
    local_root: str = str(Path.home())              # notebook: parent of runjupyter, i.e. C:\Users\nlgun
    mass_subpath: str = "PortFiles/NLGFiles/NLGMassFiles"
    mirror_dirs: tuple[str, ...] = ("PortFiles", "Downloads", ".ipynb_checkpoints")
    exclude: tuple[str, ...] = ("System Volume Information", "RECYCLE.BIN", "Recycled", "Thumbs.db",
                                "NLGMassFiles", "PWPWeb", "PWPWebdup", "DjangoWebApps")
    shallow: tuple[str, ...] = ("Downloads", "Holidays", ".ipynb_checkpoints", "NLGMassFiles")
    keep: tuple[str, ...] = ("Kindle",)
    cutoff: datetime.datetime | None = datetime.datetime(2020, 1, 1)
    threshold: float = 0.95
    skip_unchanged: bool = True                     # notebook: False (rewrites every merged file)
    components: dict[str, str] = field(default_factory=dict)  # seam -> implementation name

    def __post_init__(self):
        if self.direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {DIRECTIONS}, not {self.direction!r}")
        if self.profile not in PROFILES:
            raise ValueError(f"unknown profile {self.profile!r}; known: {sorted(PROFILES)}")
        unknown = set(self.components) - set(REGISTRY)
        if unknown:
            raise ValueError(f"unknown component seams {sorted(unknown)}; known: {sorted(REGISTRY)}")


Factory = Callable[[Settings, RunTimes], object]

# seam -> implementation name -> factory(settings, times)
REGISTRY: dict[str, dict[str, Factory]] = {
    "locator": {
        "first-drive": lambda s, t: notebook.FirstDriveLocator(s.local_root, s.drive_marker),
        "explicit": lambda s, t: _ExplicitLocator(s),
    },
    "selector": {"notebook": lambda s, t: notebook.NotebookSelector()},
    "store": {"notebook-odt": lambda s, t: notebook.NotebookOdtStore()},
    "merger": {"notebook": lambda s, t: notebook.NotebookMerger(s.threshold)},
    "backup": {
        "none": lambda s, t: notebook.NoBackup(),
        "legacy-folder": lambda s, t: notebook.LegacyFolderBackup(),
    },
    "dir_rules": {"notebook": lambda s, t: notebook.NotebookDirRules(s.exclude, s.shallow, s.keep)},
    "decider": {"notebook": lambda s, t: notebook.NotebookCopyDecider(t.now, s.cutoff)},
    "reporter": {"notebook": lambda s, t: notebook.NotebookReportWriter()},
}

PROFILES: dict[str, dict[str, str]] = {
    "notebook": {"locator": "first-drive", "selector": "notebook", "store": "notebook-odt",
                 "merger": "notebook", "backup": "none", "dir_rules": "notebook",
                 "decider": "notebook", "reporter": "notebook"},
}


class _ExplicitLocator:
    """Roots taken from settings.drive_root and settings.local_root, no drive search."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def locate(self):
        return Roots(drive=self.settings.drive_root, local=self.settings.local_root)


def build_components(settings: Settings, times: RunTimes) -> Components:
    """Profile choices, overridden by settings.components; drive_root implies the explicit locator.

    Example:
        build_components(Settings(components={"backup": "legacy-folder"}), RunTimes.capture()).backup
        # -> <LegacyFolderBackup>
    """
    choices = {**PROFILES[settings.profile], **settings.components}
    if settings.drive_root and "locator" not in settings.components:
        choices["locator"] = "explicit"
    parts = {}
    for seam, name in choices.items():
        if name not in REGISTRY[seam]:
            raise ValueError(f"unknown {seam} {name!r}; known: {sorted(REGISTRY[seam])}")
        parts[seam] = REGISTRY[seam][name](settings, times)
    return Components(**parts)


def find_standard_config() -> Path | None:
    """copyindate.yml beside pyproject.toml (editable install), else in the current folder."""
    candidates = [Path(__file__).resolve().parents[2] / STANDARD_CONFIG_NAME, Path.cwd() / STANDARD_CONFIG_NAME]
    return next((p for p in candidates if p.is_file()), None)


def load_settings(path: str | None = None, **overrides) -> Settings:
    """Settings from an optional YAML file, then keyword overrides (None values ignored)."""
    values = {}
    if path:
        values = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    values.update({k: v for k, v in overrides.items() if v is not None})
    known = {f.name for f in dataclasses.fields(Settings)}
    unknown = set(values) - known
    if unknown:
        raise ValueError(f"unknown settings {sorted(unknown)}; known: {sorted(known)}")
    for name in ("mirror_dirs", "exclude", "shallow", "keep"):
        if name in values:
            values[name] = tuple(values[name])
    if isinstance(values.get("cutoff"), datetime.date) and not isinstance(values["cutoff"], datetime.datetime):
        values["cutoff"] = datetime.datetime.combine(values["cutoff"], datetime.time())
    return Settings(**values)
