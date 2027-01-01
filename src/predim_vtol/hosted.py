"""One session of a hosted GUI: results and user data of a visitor (INC4-004b).

A GUI deployed for several users (``$PREDIM_VTOL_HOSTED``) must not write to the disk of
the server, shared by every visitor and emptied at each restart. A
:class:`HostedSession` keeps, for one browser session:

- the runs and studies in a :class:`.MemoryDatabase`;
- the user data (motors, propellers, thrust tests, airfoils) and the user templates in
  temporary folders of its own, removed with the session, used through
  :func:`.use_session_folders` instead of ``~/.predim_vtol``.

The visitor brings them with a folder or a zip and takes them back as a zip, with the
layout of a studies root: ``runs/<id>/``, ``<id>/`` (studies), ``user_data/`` and
``templates/``. Extracted, the zip is a studies root of the local GUI; ``user_data`` and
``templates`` hold the files of ``~/.predim_vtol/data`` and ``~/.predim_vtol/templates``.
"""

from __future__ import annotations

import io
import shutil
import tempfile
import weakref
import zipfile
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from predim_vtol.runs.database import MemoryDatabase
from predim_vtol.settings import SessionFolders
from predim_vtol.settings import use_session_folders

if TYPE_CHECKING:
    from collections.abc import Iterable

USER_DATA = "user_data"
"""Folder of the user data in an import or an export."""

TEMPLATES = "templates"
"""Folder of the user templates in an import or an export."""

EXPORT_ROOT = "predim_vtol_results"
"""Top folder of an export."""


@dataclass
class ImportReport:
    """What an import brought."""

    runs: int = 0
    studies: int = 0
    user_files: list[str] = field(default_factory=list)
    templates: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        parts = [
            f"{self.runs} run(s)",
            f"{self.studies} study(ies)",
            f"{len(self.user_files)} user data file(s)",
            f"{len(self.templates)} template(s)",
        ]
        return ", ".join(parts)


def _clear_data_caches() -> None:
    from predim_vtol.data import default_database  # noqa: PLC0415
    from predim_vtol.data import default_propellers  # noqa: PLC0415
    from predim_vtol.data import default_tests  # noqa: PLC0415

    for loader in (default_database, default_propellers, default_tests):
        loader.cache_clear()


def _relative(path: str) -> PurePosixPath | None:
    """The path below the folder chosen by the visitor; None if unsafe."""
    parts = PurePosixPath(path.replace("\\", "/")).parts
    if len(parts) < 2 or any(p in ("..", "") or ":" in p for p in parts):
        return None
    return PurePosixPath(*parts[1:])


class HostedSession:
    """The results and user data of one session of a hosted GUI.

    Args:
        root: The folder of the session's files; a new temporary folder by default,
            removed when the session is garbage-collected.
    """

    def __init__(self, root: str | Path | None = None) -> None:
        if root is None:
            root = tempfile.mkdtemp(prefix="predim_vtol_session_")
            self._cleanup = weakref.finalize(self, shutil.rmtree, root, True)
        self.root = Path(root)
        self.folders = SessionFolders(self.root / USER_DATA, self.root / TEMPLATES)
        for folder in (self.folders.user_data, self.folders.templates):
            folder.mkdir(parents=True, exist_ok=True)
        self.database = MemoryDatabase()
        self.imported: set[str] = set()
        """Identifiers of the uploads already imported (a widget returns them at each
        rerun)."""

    def activate(self) -> None:
        """Use this session's folders for the user data and templates (current context)."""
        use_session_folders(self.folders)

    def import_files(self, files: Iterable[tuple[str, bytes]]) -> ImportReport:
        """Import uploaded files by their relative paths (``<folder>/...``).

        ``<folder>/user_data/...`` and ``<folder>/templates/...`` replace the files of the
        same name of the session; the other files are runs and studies, recognised by their
        marker files (records already present are kept).
        """
        report = ImportReport()
        records = []
        for path, content in files:
            relative = _relative(path)
            if relative is None:
                continue
            top = relative.parts[0]
            if top in (USER_DATA, TEMPLATES) and len(relative.parts) > 1:
                target_root = (
                    self.folders.user_data
                    if top == USER_DATA
                    else self.folders.templates
                )
                target = target_root.joinpath(*relative.parts[1:])
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
                inner = PurePosixPath(*relative.parts[1:]).as_posix()
                (report.user_files if top == USER_DATA else report.templates).append(
                    inner
                )
            else:
                records.append((path, content))
        added = self.database.merge(MemoryDatabase.from_files(records))
        report.runs = sum(kind == "run" for kind, _ in added)
        report.studies = sum(kind == "study" for kind, _ in added)
        if report.user_files:
            _clear_data_caches()
        return report

    def import_zip(self, data: bytes) -> ImportReport:
        """Import a zip: an export, or a zipped folder with the same layout."""
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return self.import_files(
                (info.filename, archive.read(info))
                for info in archive.infolist()
                if not info.is_dir()
            )

    def export_zip(self) -> bytes:
        """The runs, studies, user data and templates of the session as a zip."""
        buffer = io.BytesIO(self.database.to_zip(EXPORT_ROOT))
        with zipfile.ZipFile(buffer, "a", zipfile.ZIP_DEFLATED) as archive:
            for name, folder in (
                (USER_DATA, self.folders.user_data),
                (TEMPLATES, self.folders.templates),
            ):
                for file in sorted(folder.rglob("*")):
                    if file.is_file():
                        relative = file.relative_to(folder).as_posix()
                        archive.writestr(
                            f"{EXPORT_ROOT}/{name}/{relative}", file.read_bytes()
                        )
        return buffer.getvalue()

    def is_empty(self) -> bool:
        """Nothing to export."""
        return not len(self.database) and not any(
            f.is_file()
            for folder in (self.folders.user_data, self.folders.templates)
            for f in folder.rglob("*")
        )
