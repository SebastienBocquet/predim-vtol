"""Stored studies: explorations and optimisations (INC2-008, REQ-MDO-009).

One unique dated record per study in a :class:`.ResultDatabase` (folders of a root chosen
in the GUI, default the current working directory, or the memory of a deployed GUI):
``<YYYYMMDD-HHMMSS>-<kind>-<slug>`` with ``study.yaml``
(definition, name, base project), ``points.csv`` (one row per evaluated point),
``summary.json`` and ``metadata.json`` (reproducibility). A study is written once
(atomically); only its name can be changed.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict
from dataclasses import dataclass
from dataclasses import field
from datetime import datetime
from typing import TYPE_CHECKING
from typing import Any

import yaml

from predim_vtol.provenance import data_changes
from predim_vtol.provenance import reproducibility_metadata
from predim_vtol.provenance import slug
from predim_vtol.runs.database import FolderDatabase

if TYPE_CHECKING:
    from pathlib import Path
    from pathlib import PurePath

    from predim_vtol.runs.database import ResultDatabase

__all__ = ["Study", "StudyDefinition", "StudyStore", "reproducibility_metadata"]

STUDY_FILE = "study.yaml"
KIND = "study"
"""Kind of the studies in a :class:`.ResultDatabase`."""


@dataclass
class StudyDefinition:
    """What was run."""

    kind: str
    """``exploration`` or ``optimisation``."""
    name: str
    mode: str = "two_phase"
    variables: list[dict[str, Any]] = field(default_factory=list)
    """Continuous variables: name, path, lower, upper."""
    choices: dict[str, list] = field(default_factory=dict)
    """Categorical choices by project path."""
    objective: str | None = None
    constraints: list[str] = field(default_factory=list)
    algorithm: str | None = None
    max_iter: int | None = None
    doe: str | None = None
    """``lhs`` or ``full_factorial`` (exploration)."""
    n_samples: int | None = None
    seed: int = 0
    max_sd_rel: float | None = None


@dataclass
class Study:
    """A stored study."""

    definition: StudyDefinition
    base_project: dict[str, Any]
    points: list[dict[str, Any]]
    summary: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    path: PurePath | None = None
    """Where the study is: its folder, or its path in the layout of a memory database."""

    @property
    def id(self) -> str:
        return self.path.name if self.path else ""

    @property
    def name(self) -> str:
        return self.definition.name


def _points_csv(points: list[dict[str, Any]]) -> bytes:
    columns = list(dict.fromkeys(k for p in points for k in p))
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    for p in points:
        writer.writerow({
            k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in p.items()
        })
    return stream.getvalue().encode("utf-8")


def _parse(value: str) -> Any:
    if value == "":
        return None
    for cast in (int, float):
        try:
            return cast(value)
        except ValueError:
            pass
    if value in ("True", "False"):
        return value == "True"
    if value[:1] in "[{":
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            pass
    return value


def _read_points(data: bytes) -> list[dict[str, Any]]:
    stream = io.StringIO(data.decode("utf-8"), newline="")
    return [{k: _parse(v) for k, v in row.items()} for row in csv.DictReader(stream)]


def _json_bytes(content: Any) -> bytes:
    return json.dumps(content, indent=2, default=str).encode("utf-8")


def _yaml_bytes(content: Any) -> bytes:
    return yaml.safe_dump(content, sort_keys=False, allow_unicode=True).encode("utf-8")


class StudyStore:
    """Studies of a database.

    Args:
        root: The folder of the studies; the studies root of the settings by default.
            Not used with ``database``.
        database: The database of the studies.
    """

    def __init__(
        self, root: str | Path | None = None, database: ResultDatabase | None = None
    ) -> None:
        if database is None:
            if root is None:
                from predim_vtol.settings import Settings  # noqa: PLC0415

                root = Settings.load().studies_root
            database = FolderDatabase({KIND: root})
        self.database = database

    @property
    def root(self) -> Path | None:
        """The folder of the studies, if they are in folders."""
        return getattr(self.database, "folders", {}).get(KIND)

    def describe(self) -> str:
        """Where the studies are, for the GUI."""
        return self.database.describe(KIND)

    def save(self, study: Study) -> PurePath:
        """Write a new study (never overwrites); sets and returns its location."""
        base = (
            f"{datetime.now():%Y%m%d-%H%M%S}-{study.definition.kind}-{slug(study.name)}"
        )
        record_id = self.database.write(
            KIND,
            base,
            {
                STUDY_FILE: _yaml_bytes({
                    "definition": asdict(study.definition),
                    "base_project": study.base_project,
                }),
                "points.csv": _points_csv(study.points),
                "summary.json": _json_bytes(study.summary),
                "metadata.json": _json_bytes(study.metadata),
            },
        )
        study.path = self.database.location(KIND, record_id)
        return study.path

    def _read(self, study_id: str, name: str) -> bytes:
        return self.database.read(KIND, study_id, name)

    def list(self) -> list[dict[str, Any]]:
        """The studies, newest first: id, name, kind, date, points, path."""
        out = []
        for study_id in self.database.ids(KIND):
            data = yaml.safe_load(self._read(study_id, STUDY_FILE))
            meta = json.loads(self._read(study_id, "metadata.json"))
            lines = self._read(study_id, "points.csv").decode("utf-8").splitlines()
            out.append({
                "id": study_id,
                "name": data["definition"]["name"],
                "kind": data["definition"]["kind"],
                "mode": data["definition"].get("mode"),
                "date": meta.get("date"),
                "points": max(0, len(lines) - 1),
                "path": str(self.database.location(KIND, study_id)),
            })
        return out

    def load(self, study_id: str) -> Study:
        data = yaml.safe_load(self._read(study_id, STUDY_FILE))
        return Study(
            StudyDefinition(**data["definition"]),
            data["base_project"],
            _read_points(self._read(study_id, "points.csv")),
            json.loads(self._read(study_id, "summary.json")),
            json.loads(self._read(study_id, "metadata.json")),
            self.database.location(KIND, study_id),
        )

    def rename(self, study_id: str, name: str) -> None:
        data = yaml.safe_load(self._read(study_id, STUDY_FILE))
        data["definition"]["name"] = name
        self.database.replace(KIND, study_id, STUDY_FILE, _yaml_bytes(data))

    def delete(self, study_id: str) -> None:
        self.database.delete(KIND, study_id)

    @staticmethod
    def data_changed(study: Study) -> bool:
        """Reference data changed since the study (see :func:`.data_changes`)."""
        return bool(data_changes(study.metadata))
