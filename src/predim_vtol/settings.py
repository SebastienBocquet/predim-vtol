"""User settings kept outside the project files (INC2-005, INC2-008).

File ``settings.yaml`` of the tool folder (``$PREDIM_VTOL_HOME``, else ``~/.predim_vtol``)
or ``$PREDIM_VTOL_SETTINGS``; environment
variables override it: ``$PREDIMRC_PROFILES`` (PredimRC folder), ``$PREDIM_VTOL_STUDIES``
(studies root), ``$PREDIM_VTOL_USER_DATA`` (user data folder), ``$PREDIM_VTOL_TEMPLATES`` (user
templates folder), ``$PREDIMRC_CACHE`` (cache folder of the PredimRC evaluations).

Hosted mode (``$PREDIM_VTOL_HOSTED``, a GUI deployed for several users): each session has
folders of its own for the user data and the user templates, set by
:func:`use_session_folders` at the start of each run of the GUI script; the settings file
is not used.
"""

from __future__ import annotations

import os
import shutil
from contextvars import ContextVar
from dataclasses import asdict
from dataclasses import dataclass
from pathlib import Path

import yaml

LEGACY_HOME = ".predimrc_wrapper"
"""Folder of the tool before its renaming to predim-vtol (0.x)."""

LEGACY_SKIPPED = ("*.h5",)
"""Not copied from the legacy folder: the PredimRC cache, which a former version still
running may be writing; it is rebuilt."""


HOSTED_VARIABLE = "PREDIM_VTOL_HOSTED"
"""Environment variable turning the hosted mode on (``1``, ``true``, ``yes``, ``on``)."""


def hosted() -> bool:
    """The GUI is deployed for several users: results and user data stay in each session."""
    return os.environ.get(HOSTED_VARIABLE, "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


@dataclass(frozen=True)
class SessionFolders:
    """The folders of one session of a hosted GUI."""

    user_data: Path
    templates: Path


_SESSION_FOLDERS: ContextVar[SessionFolders | None] = ContextVar(
    "predim_vtol_session_folders", default=None
)


def use_session_folders(folders: SessionFolders | None) -> None:
    """Use the folders of a session in the current context (thread), or none."""
    _SESSION_FOLDERS.set(folders)


def session_folders() -> SessionFolders | None:
    """The folders of the session of the current context, if any."""
    return _SESSION_FOLDERS.get()


def home_dir() -> Path:
    """The tool folder: ``$PREDIM_VTOL_HOME``, else ``~/.predim_vtol``.

    When ``~/.predim_vtol`` does not exist yet, the folder of the former name
    ``~/.predimrc_wrapper`` is copied to it (settings, user data, templates), so that they
    are kept. The legacy folder is left as is: a former version may still be installed and
    running.
    """
    if "PREDIM_VTOL_HOME" in os.environ:
        return Path(os.environ["PREDIM_VTOL_HOME"])
    home = Path.home() / ".predim_vtol"
    legacy = Path.home() / LEGACY_HOME
    if not home.exists() and legacy.is_dir():
        try:
            shutil.copytree(
                legacy, home, ignore=shutil.ignore_patterns(*LEGACY_SKIPPED)
            )
        except OSError:  # A file being written: use the new folder from scratch.
            shutil.rmtree(home, ignore_errors=True)
    return home


def settings_path() -> Path:
    return Path(os.environ.get("PREDIM_VTOL_SETTINGS", home_dir() / "settings.yaml"))


@dataclass
class Settings:
    """Folders used by the tool."""

    predimrc_folder: str = "profiles"
    """Folder of the PredimRC workbooks ``PredimRC_<profile>.xls``."""
    studies_root: str = "."
    """Root folder of the stored studies (default: current working directory)."""
    templates_folder: str = ""
    """Folder of the user templates (default ``~/.predim_vtol/templates``)."""
    predimrc_cache: str = ""
    """Cache folder of the PredimRC evaluations (default ``~/.predim_vtol/predimrc_cache``)."""

    @classmethod
    def load(cls) -> Settings:
        path = settings_path()
        data = (
            yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
        )
        known = {k: v for k, v in (data or {}).items() if k in cls.__dataclass_fields__}
        settings = cls(**known)
        if "PREDIMRC_PROFILES" in os.environ:
            settings.predimrc_folder = os.environ["PREDIMRC_PROFILES"]
        if "PREDIM_VTOL_STUDIES" in os.environ:
            settings.studies_root = os.environ["PREDIM_VTOL_STUDIES"]
        if "PREDIM_VTOL_TEMPLATES" in os.environ:
            settings.templates_folder = os.environ["PREDIM_VTOL_TEMPLATES"]
        if "PREDIMRC_CACHE" in os.environ:
            settings.predimrc_cache = os.environ["PREDIMRC_CACHE"]
        return settings

    def save(self) -> Path:
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(asdict(self), sort_keys=False), encoding="utf-8")
        return path


def predimrc_folder() -> Path:
    """The PredimRC folder of the settings."""
    return Path(Settings.load().predimrc_folder)


def templates_folder() -> Path:
    """Folder of the user templates: the session one (hosted mode), else the settings one."""
    session = session_folders()
    if session is not None:
        return session.templates
    folder = Settings.load().templates_folder
    return Path(folder) if folder else home_dir() / "templates"
