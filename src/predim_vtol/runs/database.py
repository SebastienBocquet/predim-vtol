"""Databases of the stored records: runs and studies (INC4-004).

A record is an identifier and a few named files, written once: a run is ``project.yaml``,
``summary.json``, ``result.json`` and ``metadata.json``; a study ``study.yaml``,
``points.csv``, ``summary.json`` and ``metadata.json``. The database stores the files as
bytes and never Python objects: :class:`.RunStore` and :class:`.StudyStore` write and read
their formats, the database only keeps the files.

- :class:`FolderDatabase`: the folders on disk, ``<studies root>/runs/<id>/`` for the runs
  and ``<studies root>/<id>/`` for the studies (the layout of the versions before 0.4);
- :class:`MemoryDatabase`: the records in memory (a Streamlit session of a deployed GUI),
  imported from a folder with that layout and exported as a zip with it, so that the local
  GUI reads the exported results as they are.

The kind of a record is given by its marker file (``summary.json`` with ``project.yaml``
for a run, ``study.yaml`` for a study), not by its place: a folder of runs or a studies
root can be imported alike.
"""

from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path
from pathlib import PurePosixPath
from typing import TYPE_CHECKING
from typing import Protocol

if TYPE_CHECKING:
    from collections.abc import Iterable
    from collections.abc import Mapping
    from pathlib import PurePath

KINDS = ("run", "study")
"""The kinds of records."""

LAYOUT = {"run": "runs", "study": "."}
"""Folder of each kind relative to the studies root (on disk and in a zip)."""

MARKERS = {"run": ("summary.json", "project.yaml"), "study": ("study.yaml",)}
"""Files whose presence makes a folder a record of the kind."""


class ResultDatabase(Protocol):
    """Records of several kinds: an identifier and named files (bytes), written once."""

    def write(self, kind: str, base: str, files: Mapping[str, bytes]) -> str:
        """Write a new record, all its files at once, and return its identifier.

        The identifier is ``base``, or ``base-2``, ``base-3``... when taken. The record
        appears complete or not at all.
        """
        ...

    def ids(self, kind: str) -> list[str]:
        """The identifiers of the records of a kind, newest first (reverse name order)."""
        ...

    def names(self, kind: str, record_id: str) -> list[str]:
        """The names of the files of a record."""
        ...

    def read(self, kind: str, record_id: str, name: str) -> bytes:
        """A file of a record.

        Raises:
            KeyError: When the record or the file does not exist.
        """
        ...

    def replace(self, kind: str, record_id: str, name: str, content: bytes) -> None:
        """Rewrite one file of a record (renaming a record)."""
        ...

    def delete(self, kind: str, record_id: str) -> None:
        """Delete a record; nothing happens when it does not exist."""
        ...

    def location(self, kind: str, record_id: str) -> PurePath:
        """Where the record is: its folder on disk, or its path in the layout."""
        ...

    def describe(self, kind: str) -> str:
        """Where the records of a kind are, for the GUI."""
        ...


def _unique(base: str, taken: Iterable[str]) -> str:
    taken = set(taken)
    record_id, k = base, 2
    while record_id in taken:
        record_id, k = f"{base}-{k}", k + 1
    return record_id


class FolderDatabase:
    """Records in folders: ``<folder of the kind>/<id>/<file>``.

    Args:
        folders: The folder of each kind; a kind without folder has no record.
    """

    def __init__(self, folders: Mapping[str, str | Path]) -> None:
        self.folders = {kind: Path(folder) for kind, folder in folders.items()}

    @classmethod
    def at(cls, root: str | Path) -> FolderDatabase:
        """The database of a studies root (``LAYOUT``)."""
        return cls({kind: Path(root) / LAYOUT[kind] for kind in KINDS})

    def _folder(self, kind: str) -> Path:
        try:
            return self.folders[kind]
        except KeyError:
            msg = f"No folder for the records of kind '{kind}'."
            raise KeyError(msg) from None

    def _record(self, kind: str, record_id: str) -> Path:
        return self._folder(kind) / record_id

    def write(self, kind: str, base: str, files: Mapping[str, bytes]) -> str:
        folder = self._folder(kind)
        folder.mkdir(parents=True, exist_ok=True)
        record_id = _unique(base, (p.name for p in folder.iterdir()))
        tmp = folder / f".{record_id}.tmp"
        tmp.mkdir()
        for name, content in files.items():
            (tmp / name).write_bytes(content)
        tmp.rename(folder / record_id)
        return record_id

    def ids(self, kind: str) -> list[str]:
        folder = self.folders.get(kind)
        if folder is None or not folder.is_dir():
            return []
        return [
            record.name
            for record in sorted(folder.iterdir(), reverse=True)
            if not record.name.startswith(".")
            and all((record / m).is_file() for m in MARKERS[kind])
        ]

    def names(self, kind: str, record_id: str) -> list[str]:
        record = self._record(kind, record_id)
        if not record.is_dir():
            raise KeyError(record_id)
        return sorted(p.name for p in record.iterdir() if p.is_file())

    def read(self, kind: str, record_id: str, name: str) -> bytes:
        file = self._record(kind, record_id) / name
        if not file.is_file():
            msg = f"{record_id}/{name}"
            raise KeyError(msg)
        return file.read_bytes()

    def replace(self, kind: str, record_id: str, name: str, content: bytes) -> None:
        file = self._record(kind, record_id) / name
        if not file.parent.is_dir():
            raise KeyError(record_id)
        file.write_bytes(content)

    def delete(self, kind: str, record_id: str) -> None:
        if record_id in self.ids(kind):
            shutil.rmtree(self._record(kind, record_id))

    def location(self, kind: str, record_id: str) -> Path:
        return self._record(kind, record_id)

    def describe(self, kind: str) -> str:
        return str(self._folder(kind).resolve())


class MemoryDatabase:
    """Records in memory, imported from and exported to the folder layout (``LAYOUT``)."""

    def __init__(self) -> None:
        self._records: dict[tuple[str, str], dict[str, bytes]] = {}

    def write(self, kind: str, base: str, files: Mapping[str, bytes]) -> str:
        record_id = _unique(base, (i for k, i in self._records if k == kind))
        self._records[kind, record_id] = dict(files)
        return record_id

    def ids(self, kind: str) -> list[str]:
        return sorted((i for k, i in self._records if k == kind), reverse=True)

    def _record(self, kind: str, record_id: str) -> dict[str, bytes]:
        try:
            return self._records[kind, record_id]
        except KeyError:
            raise KeyError(record_id) from None

    def names(self, kind: str, record_id: str) -> list[str]:
        return sorted(self._record(kind, record_id))

    def read(self, kind: str, record_id: str, name: str) -> bytes:
        try:
            return self._record(kind, record_id)[name]
        except KeyError:
            msg = f"{record_id}/{name}"
            raise KeyError(msg) from None

    def replace(self, kind: str, record_id: str, name: str, content: bytes) -> None:
        self._record(kind, record_id)[name] = content

    def delete(self, kind: str, record_id: str) -> None:
        self._records.pop((kind, record_id), None)

    def location(self, kind: str, record_id: str) -> PurePosixPath:
        return PurePosixPath(LAYOUT[kind]) / record_id

    def describe(self, kind: str) -> str:  # noqa: ARG002 - same signature as a folder
        return "in memory (this session): download them to keep them"

    @classmethod
    def from_files(cls, files: Iterable[tuple[str, bytes]]) -> MemoryDatabase:
        """The records of uploaded files, by their relative paths (``a/b/<id>/<file>``).

        A folder is a record when it holds the marker files of a kind; the other files
        (and hidden folders, such as an interrupted write) are ignored.
        """
        folders: dict[PurePosixPath, dict[str, bytes]] = {}
        for path, content in files:
            parts = PurePosixPath(path.replace("\\", "/"))
            # A hidden folder below the one chosen: an interrupted write, not a record.
            if len(parts.parts) < 2 or any(p.startswith(".") for p in parts.parts[1:]):
                continue
            folders.setdefault(parts.parent, {})[parts.name] = content
        database = cls()
        for folder, record in sorted(folders.items()):
            for kind in KINDS:
                if all(m in record for m in MARKERS[kind]):
                    database._records.setdefault((kind, folder.name), record)
                    break
        return database

    @classmethod
    def from_zip(cls, data: bytes) -> MemoryDatabase:
        """The records of a zip (an export, or a zipped studies root)."""
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return cls.from_files(
                (info.filename, archive.read(info))
                for info in archive.infolist()
                if not info.is_dir()
            )

    def merge(self, other: MemoryDatabase) -> list[tuple[str, str]]:
        """Add the records of another database; a record already present is kept.

        Returns:
            The (kind, id) of the records added.
        """
        added = [key for key in other._records if key not in self._records]  # noqa: SLF001
        for key in added:
            self._records[key] = dict(other._records[key])  # noqa: SLF001
        return added

    def to_zip(self, root: str = "predim_vtol_results") -> bytes:
        """The records as a zip: ``<root>/runs/<id>/<file>`` and ``<root>/<id>/<file>``."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for (kind, record_id), record in sorted(self._records.items()):
                folder = PurePosixPath(root) / LAYOUT[kind] / record_id
                for name, content in sorted(record.items()):
                    archive.writestr(str(folder / name), content)
        return buffer.getvalue()

    def __len__(self) -> int:
        return len(self._records)
