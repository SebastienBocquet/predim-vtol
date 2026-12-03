"""Databases of the stored records: folders and memory (INC4-004)."""

from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path

import pytest

from predim_vtol.mdo.studies import Study
from predim_vtol.mdo.studies import StudyDefinition
from predim_vtol.mdo.studies import StudyStore
from predim_vtol.runs import RunStore
from predim_vtol.runs.database import FolderDatabase
from predim_vtol.runs.database import MemoryDatabase

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(params=["folder", "memory"])
def database(request, tmp_path):
    return (
        FolderDatabase.at(tmp_path) if request.param == "folder" else MemoryDatabase()
    )


def test_write_read_replace_delete(database):
    first = database.write(
        "run", "20261203-100000-a", {"summary.json": b"{}", "project.yaml": b"x"}
    )
    again = database.write(
        "run", "20261203-100000-a", {"summary.json": b"{}", "project.yaml": b"y"}
    )
    later = database.write(
        "run", "20261203-110000-b", {"summary.json": b"{}", "project.yaml": b"z"}
    )
    assert (first, again) == ("20261203-100000-a", "20261203-100000-a-2")
    assert database.ids("run") == [later, again, first]
    assert database.ids("study") == []
    assert database.names("run", first) == ["project.yaml", "summary.json"]
    assert database.read("run", again, "project.yaml") == b"y"
    database.replace("run", first, "summary.json", b'{"run_name": "renamed"}')
    assert database.read("run", first, "summary.json") == b'{"run_name": "renamed"}'
    with pytest.raises(KeyError):
        database.read("run", first, "result.json")
    with pytest.raises(KeyError):
        database.read("run", "no-such-run", "summary.json")
    database.delete("run", first)
    database.delete("run", first)  # nothing to delete
    assert database.ids("run") == [later, again]
    assert database.location("run", later).name == later
    assert database.describe("run")


def _studies_root(tmp_path: Path) -> Path:
    """A studies root with the fixture run and one small study."""
    root = tmp_path / "studies"
    shutil.copytree(FIXTURES / "summary_v1", root / "runs")
    study = Study(
        StudyDefinition("exploration", "été", doe="lhs", n_samples=2),
        {"name": "base"},
        [{"battery_mass_g": 500.0, "flight_time_v1": 900.0, "history": [1.0, 2.0]}],
        {"points": 1},
        {"date": "2026-12-03T10:00:00"},
    )
    StudyStore(database=FolderDatabase.at(root)).save(study)
    return root


def _files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file()
    }


def test_folder_memory_zip_folder_round_trip(tmp_path):
    root = _studies_root(tmp_path)
    files = _files(root)
    memory = MemoryDatabase.from_files(
        (f"studies/{name}", content) for name, content in files.items()
    )
    assert len(memory) == 2
    archive = zipfile.ZipFile(io.BytesIO(memory.to_zip()))
    archive.extractall(tmp_path / "back")
    assert _files(tmp_path / "back" / "predim_vtol_results") == files
    # The same runs and studies through either database.
    on_disk = RunStore(database=FolderDatabase.at(root)).collection().summaries
    in_memory = RunStore(database=memory).collection().summaries
    columns = [c for c in on_disk.columns if c != "path"]
    assert on_disk[columns].equals(in_memory[columns])
    assert StudyStore(database=memory).load(memory.ids("study")[0]).points == (
        StudyStore(database=FolderDatabase.at(root)).load(memory.ids("study")[0]).points
    )
    assert MemoryDatabase.from_zip(memory.to_zip()).ids("run") == memory.ids("run")


def test_import_by_marker_files():
    run = {"summary.json": b"{}", "project.yaml": b"name: x"}
    files = [
        *((f"runs/20261203-a/{n}", c) for n, c in run.items()),  # the runs folder alone
        *(
            (f"runs/.20261203-b.tmp/{n}", c) for n, c in run.items()
        ),  # interrupted write
        ("runs/20261203-c/summary.json", b"{}"),  # no project: not a run
        ("runs/notes.txt", b"hello"),
        ("top.json", b"{}"),
    ]
    database = MemoryDatabase.from_files(files)
    assert database.ids("run") == ["20261203-a"]
    assert database.ids("study") == []


def test_merge_keeps_the_records_present():
    mine, other = MemoryDatabase(), MemoryDatabase()
    mine.write("run", "r1", {"summary.json": b"mine"})
    other.write("run", "r1", {"summary.json": b"theirs"})
    other.write("study", "s1", {"study.yaml": b"x"})
    assert mine.merge(other) == [("study", "s1")]
    assert mine.read("run", "r1", "summary.json") == b"mine"
    assert mine.ids("study") == ["s1"]


def test_stores_on_a_memory_database(tmp_path):
    memory = MemoryDatabase.from_files(
        (f"studies/{n}", c) for n, c in _files(_studies_root(tmp_path)).items()
    )
    runs = RunStore(database=memory)
    run_id = runs.list()[0]["id"]
    runs.rename(run_id, "renamed")
    assert runs.load(run_id).name == "renamed"
    assert runs.load(run_id).id == run_id
    assert runs.describe().startswith("in memory")
    assert runs.root is None
    studies = StudyStore(database=memory)
    study_id = studies.list()[0]["id"]
    assert studies.list()[0]["points"] == 1
    studies.rename(study_id, "renamed")
    assert studies.load(study_id).name == "renamed"
    studies.delete(study_id)
    assert studies.list() == []
    assert not (tmp_path / "studies" / "runs" / "renamed").exists()
