"""Stored runs: one two-phase evaluation of a project, saved on demand (Save run).

One unique dated record per run in a :class:`.ResultDatabase` (folders
``<studies root>/runs/<id>`` by default, or the memory of a deployed GUI):
``<YYYYMMDD-HHMMSS>-<slug>`` with ``project.yaml`` (the project evaluated, as entered),
``summary.json`` (metadata, inputs and outputs), ``result.json`` (the detailed
``TwoPhaseResult``, for the curves) and ``metadata.json`` (reproducibility). A run is
written once (atomically); only its name can be changed.

Backward compatibility: the outputs are frozen, the inputs are recomputed from the
project migrated to the current format (:meth:`.Project.model_validate`), so that a
renamed project field gives one column for the old and the new runs. When a project no
longer loads, the inputs stored in ``summary.json`` are used and ``project_loadable`` is
``False``.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from dataclasses import dataclass
from dataclasses import field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Any

import yaml
from pandas import DataFrame

from predim_vtol.provenance import data_changes
from predim_vtol.provenance import data_hashes
from predim_vtol.provenance import reproducibility_metadata
from predim_vtol.provenance import slug
from predim_vtol.runs.collection import PROVENANCE_PREFIX
from predim_vtol.runs.collection import RunResults
from predim_vtol.runs.database import FolderDatabase
from predim_vtol.runs.operations import INPUT_PREFIX
from predim_vtol.runs.operations import OUTPUT_PREFIX
from predim_vtol.runs.summary import SUMMARY_VERSION
from predim_vtol.runs.summary import flatten_inputs
from predim_vtol.runs.summary import two_phase_outputs
from predim_vtol.runs.summary import upgrade_outputs

if TYPE_CHECKING:
    from pathlib import PurePath

    from predim_vtol.runs.database import ResultDatabase

LOGGER = logging.getLogger(__name__)

KIND = "run"
"""Kind of the runs in a :class:`.ResultDatabase`."""

SUMMARY_FILE = "summary.json"

_INPUTS_CACHE: dict[tuple[str, str, int, str], tuple[dict[str, Any], bool]] = {}
"""Inputs recomputed from the migrated projects, by (run, content hash of its project,
format, tool version)."""


@dataclass
class StoredRun:
    """A stored run."""

    summary: dict[str, Any]
    project_data: dict[str, Any]
    result: dict[str, Any]
    """``TwoPhaseResult.to_dict()``: plain data, read with ``.get`` (keys may be missing)."""
    metadata: dict[str, Any] = field(default_factory=dict)
    path: PurePath | None = None
    """Where the run is: its folder, or its path in the layout of a memory database."""

    @property
    def id(self) -> str:
        return self.path.name if self.path else ""

    @property
    def name(self) -> str:
        return self.summary.get("run_name", "")

    def project(self):
        """The project of the run, migrated to the current format.

        Raises:
            ValidationError: When the project no longer loads.
        """
        from predim_vtol.aircraft import Project  # noqa: PLC0415

        return Project.model_validate(self.project_data)

    def data_changes(self) -> list[str]:
        """The sources of reference data changed since the run."""
        return data_changes(self.metadata)


def _json(data: bytes) -> dict[str, Any]:
    return json.loads(data.decode("utf-8"))


def _json_bytes(content: Any) -> bytes:
    return json.dumps(content, indent=2, default=str).encode("utf-8")


def _current_inputs(
    record_id: str, project: bytes | None, summary: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    """The inputs of a run from its migrated project, else the stored ones."""
    from predim_vtol import __version__  # noqa: PLC0415
    from predim_vtol.aircraft import Project  # noqa: PLC0415
    from predim_vtol.aircraft.project import FORMAT_VERSION  # noqa: PLC0415

    digest = hashlib.sha256(project or b"").hexdigest()
    key = (record_id, digest, FORMAT_VERSION, __version__)
    if key not in _INPUTS_CACHE:
        try:
            project_data = yaml.safe_load((project or b"").decode("utf-8"))
            model = Project.model_validate(project_data)
            _INPUTS_CACHE[key] = (flatten_inputs(model.to_dict()), True)
        except Exception as error:  # ruff: ignore[blind-except]
            LOGGER.warning(
                "The project of the run %s no longer loads (%s): its stored inputs are used.",
                record_id,
                error,
            )
            _INPUTS_CACHE[key] = (dict(summary.get("inputs", {})), False)
    return _INPUTS_CACHE[key]


class RunStore:
    """Runs of a database.

    Args:
        root: The folder of the runs; ``<studies root>/runs`` by default. Not used with
            ``database``.
        database: The database of the runs.
    """

    def __init__(
        self, root: str | Path | None = None, database: ResultDatabase | None = None
    ) -> None:
        if database is None:
            if root is None:
                from predim_vtol.settings import Settings  # noqa: PLC0415

                root = Path(Settings.load().studies_root) / "runs"
            database = FolderDatabase({KIND: root})
        self.database = database

    @property
    def root(self) -> Path | None:
        """The folder of the runs, if they are in folders."""
        folders = getattr(self.database, "folders", {})
        return folders.get(KIND)

    def describe(self) -> str:
        """Where the runs are, for the GUI."""
        return self.database.describe(KIND)

    def save(
        self,
        project: Any,
        result: Any,
        name: str = "",
        project_file: str | Path | None = None,
        seconds: float = float("nan"),
    ) -> PurePath:
        """Write a new run (never overwrites).

        Args:
            project: The ``Project`` evaluated.
            result: Its ``TwoPhaseResult``.
            name: The name of the run; the project name by default.
            project_file: The file the project came from, if any.
            seconds: The duration of the evaluation.

        Returns:
            The location of the run (its folder), whose name is its identifier.
        """
        name = name.strip() or project.name
        metadata = reproducibility_metadata(project, seconds)
        base = f"{datetime.now():%Y%m%d-%H%M%S}-{slug(name, 'run')}"
        data = project.to_dict()
        summary = {
            "summary_version": SUMMARY_VERSION,
            "run_name": name,
            "date": metadata["date"],
            "project_name": project.name,
            "project_file": str(project_file) if project_file else "",
            "architecture": project.architecture,
            "format_version": data.get("format_version"),
            "tool_version": metadata["tool_version"],
            "feasible": bool(result.feasible),
            "limiting": result.limiting,
            "inputs": flatten_inputs(data),
            "outputs": two_phase_outputs(project, result),
        }
        record_id = self.database.write(
            KIND,
            base,
            {
                "project.yaml": yaml.safe_dump(
                    data, sort_keys=False, allow_unicode=True
                ).encode("utf-8"),
                SUMMARY_FILE: _json_bytes(summary),
                "result.json": _json_bytes(result.to_dict()),
                "metadata.json": _json_bytes(metadata),
            },
        )
        return self.database.location(KIND, record_id)

    def _file(self, run_id: str, name: str) -> dict[str, Any]:
        try:
            return _json(self.database.read(KIND, run_id, name))
        except KeyError:
            return {}

    def list(self) -> list[dict[str, Any]]:
        """The runs, newest first: id, name, project, architecture, date, path."""
        out = []
        for run_id in self.database.ids(KIND):
            s = self._file(run_id, SUMMARY_FILE)
            out.append({
                "id": run_id,
                "name": s.get("run_name", run_id),
                "project_name": s.get("project_name", ""),
                "architecture": s.get("architecture", ""),
                "date": s.get("date"),
                "feasible": s.get("feasible"),
                "path": str(self.database.location(KIND, run_id)),
            })
        return out

    def load(self, run_id: str) -> StoredRun:
        if run_id not in self.database.ids(KIND):
            raise KeyError(run_id)
        return StoredRun(
            self._file(run_id, SUMMARY_FILE),
            yaml.safe_load(self.database.read(KIND, run_id, "project.yaml")),
            self._file(run_id, "result.json"),
            self._file(run_id, "metadata.json"),
            self.database.location(KIND, run_id),
        )

    def rename(self, run_id: str, name: str) -> None:
        data = self._file(run_id, SUMMARY_FILE)
        data["run_name"] = name
        self.database.replace(KIND, run_id, SUMMARY_FILE, _json_bytes(data))

    def delete(self, run_id: str) -> None:
        self.database.delete(KIND, run_id)

    def rerun(self, run_id: str, backend: Any = None) -> PurePath:
        """Evaluate the project of a run again, with the current data, as a new run.

        Args:
            run_id: The run.
            backend: The PredimRC backend (quadplane); a session is opened otherwise.

        Returns:
            The location of the new run, named ``<name> (re-run)``.
        """
        from time import perf_counter  # noqa: PLC0415

        from predim_vtol.api import evaluate_two_phase  # noqa: PLC0415

        run = self.load(run_id)
        project = run.project()
        start = perf_counter()
        result = evaluate_two_phase(project, backend=backend)
        return self.save(
            project,
            result,
            f"{run.name} (re-run)",
            run.summary.get("project_file") or None,
            perf_counter() - start,
        )

    def _row(self, run_id: str, now: dict[str, str], workbooks: dict) -> dict[str, Any]:
        summary = self._file(run_id, SUMMARY_FILE)
        metadata = self._file(run_id, "metadata.json")
        try:
            project = self.database.read(KIND, run_id, "project.yaml")
        except KeyError:
            project = None
        inputs, loadable = _current_inputs(run_id, project, summary)
        outputs = upgrade_outputs(summary.get("outputs", {}))
        row = {
            "run_id": run_id,
            "run_name": summary.get("run_name", run_id),
            "date": summary.get("date") or metadata.get("date", ""),
            "project_name": summary.get("project_name", ""),
            "project_file": summary.get("project_file", ""),
            "architecture": summary.get("architecture", ""),
            "feasible": bool(summary.get("feasible", False)),
            "limiting": summary.get("limiting", ""),
            "tool_version": summary.get("tool_version") or metadata.get("tool_version"),
            "format_version": summary.get("format_version"),
            "project_loadable": loadable,
            "data_changed": ", ".join(data_changes(metadata, now, workbooks)),
            "path": str(self.database.location(KIND, run_id)),
        }
        for name, value in (metadata.get("data_hashes") or {}).items():
            row[f"{PROVENANCE_PREFIX}{name}"] = value
        if metadata.get("predimrc_workbook_hash"):
            row[f"{PROVENANCE_PREFIX}predimrc_workbook"] = metadata[
                "predimrc_workbook_hash"
            ]
        for name, value in inputs.items():
            row[f"{INPUT_PREFIX}{name}"] = value
        for name, value in outputs.items():
            row[f"{OUTPUT_PREFIX}{name}"] = math.nan if value is None else value
        return row

    def collection(self) -> RunResults:
        """All the runs, as a collection (filter it with ``filter``)."""
        now, workbooks = data_hashes(), {}
        rows = [self._row(i, now, workbooks) for i in self.database.ids(KIND)]
        summaries = DataFrame(rows)
        if summaries.empty:
            summaries = DataFrame(
                columns=[
                    "run_id",
                    "run_name",
                    "date",
                    "project_name",
                    "architecture",
                    "feasible",
                ]
            )
        return RunResults(summaries, lambda row: self.load(row["run_id"]))


def load_runs(root: str | Path | None = None, **filters: Any) -> RunResults:
    """The stored runs, filtered (see :meth:`.RunResults.filter`).

    Args:
        root: The folder of the runs; ``<studies root>/runs`` by default.
        **filters: The arguments of :meth:`.RunResults.filter`.
    """
    runs = RunStore(root).collection()
    return runs.filter(**filters) if filters else runs
