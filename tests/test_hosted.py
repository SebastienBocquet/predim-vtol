"""Hosted mode: results and user data in each session (INC4-004b)."""

from __future__ import annotations

import io
import zipfile
from typing import TYPE_CHECKING

import pytest
import yaml

from predim_vtol.aero import predimrc_unavailable
from predim_vtol.data import add_user_motor
from predim_vtol.data import default_database
from predim_vtol.data import user_data_dir
from predim_vtol.hosted import HostedSession
from predim_vtol.provenance import data_hashes
from predim_vtol.runs import RunStore
from predim_vtol.settings import templates_folder
from predim_vtol.settings import use_session_folders
from tests.conftest import ROOT
from tests.data.test_database import CUSTOM

if TYPE_CHECKING:
    from pathlib import Path

APP = ROOT / "src" / "predim_vtol" / "ui" / "app.py"
FIXTURE_RUNS = ROOT / "tests" / "runs" / "fixtures" / "summary_v1"


@pytest.fixture(autouse=True)
def _no_session_left():
    """A test leaves no session folders in the context of the next ones."""
    yield
    use_session_folders(None)
    default_database.cache_clear()


def _upload(folder: Path, top: str = "results") -> list[tuple[str, bytes]]:
    """Files of a folder as a directory upload names them: ``<top>/<relative path>``."""
    return [
        (f"{top}/{p.relative_to(folder).as_posix()}", p.read_bytes())
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    ]


def test_sessions_have_their_own_user_data_and_templates():
    a, b = HostedSession(), HostedSession()
    a.activate()
    assert user_data_dir() == a.folders.user_data
    assert templates_folder() == a.folders.templates
    add_user_motor(CUSTOM)
    assert CUSTOM["id"] in default_database().ids()
    b.activate()
    assert user_data_dir() == b.folders.user_data
    assert CUSTOM["id"] not in default_database().ids()
    use_session_folders(None)
    assert user_data_dir() not in (a.folders.user_data, b.folders.user_data)


def test_import_export_round_trip(tmp_path):
    local = tmp_path / "studies"
    (local / "runs").mkdir(parents=True)
    for run in FIXTURE_RUNS.iterdir():
        (local / "runs" / run.name).mkdir()
        for f in run.iterdir():
            (local / "runs" / run.name / f.name).write_bytes(f.read_bytes())
    (local / "user_data").mkdir()
    (local / "user_data" / "motors.yaml").write_text(
        yaml.safe_dump([CUSTOM]), encoding="utf-8"
    )
    (local / "templates").mkdir()
    (local / "templates" / "mine.yaml").write_text("name: mine\n", encoding="utf-8")
    session = HostedSession()
    files = [
        *_upload(local),
        ("results/../escape.yaml", b"x"),
        ("results/user_data/../../escape.yaml", b"x"),
    ]
    report = session.import_files(files)
    assert (report.runs, report.studies) == (1, 0)
    assert report.user_files == ["motors.yaml"]
    assert report.templates == ["mine.yaml"]
    assert not list(session.root.parent.glob("escape.yaml"))
    assert not (session.root / "escape.yaml").exists()
    session.activate()
    assert CUSTOM["id"] in default_database().ids()
    run_id = RunStore(database=session.database).list()[0]["id"]
    # The export, opened again by another session, gives the same records and files.
    again = HostedSession()
    report = again.import_zip(session.export_zip())
    assert (report.runs, report.user_files, report.templates) == (
        1,
        ["motors.yaml"],
        ["mine.yaml"],
    )
    assert RunStore(database=again.database).list()[0]["id"] == run_id
    # Extracted, the export is a studies root of the local application.
    zipfile.ZipFile(io.BytesIO(session.export_zip())).extractall(tmp_path / "back")
    back = tmp_path / "back" / "predim_vtol_results"
    assert RunStore(back / "runs").list()[0]["id"] == run_id
    assert (back / "user_data" / "motors.yaml").read_bytes() == (
        local / "user_data" / "motors.yaml"
    ).read_bytes()


def test_user_data_hash_is_the_same_on_disk_and_in_a_session(tmp_path, monkeypatch):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "motors.yaml").write_text(yaml.safe_dump([CUSTOM]), encoding="utf-8")
    monkeypatch.setenv("PREDIM_VTOL_USER_DATA", str(folder))
    on_disk = data_hashes()["user_data"]
    session = HostedSession()
    session.import_files([
        ("x/user_data/motors.yaml", (folder / "motors.yaml").read_bytes())
    ])
    session.activate()
    assert data_hashes()["user_data"] == on_disk


def test_predimrc_is_not_available_when_hosted(monkeypatch):
    monkeypatch.setenv("PREDIM_VTOL_HOSTED", "1")
    assert "deployed" in predimrc_unavailable("SD7003", ROOT / "profiles")


def test_two_hosted_sessions_do_not_share_runs_nor_write_to_disk(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    pytest.importorskip("plotly")
    from streamlit.testing.v1 import AppTest  # noqa: PLC0415

    studies, home = tmp_path / "studies", tmp_path / "home"
    studies.mkdir()
    home.mkdir()
    monkeypatch.setenv("PREDIM_VTOL_HOSTED", "1")
    monkeypatch.setenv("PREDIM_VTOL_STUDIES", str(studies))
    monkeypatch.setenv("PREDIM_VTOL_HOME", str(home))
    first = AppTest.from_file(str(APP), default_timeout=300).run()
    first.selectbox(key="configuration").set_value("tricopter").run()
    next(b for b in first.button if b.label == "Run").click().run()
    next(b for b in first.button if b.label == "Save run").click().run()
    assert not first.exception, first.exception
    assert not any(b.label == "Save project file" for b in first.button)
    first.radio(key="page").set_value("Runs").run()
    assert any("1 / 1 runs" in m.value for m in first.markdown)
    second = AppTest.from_file(str(APP), default_timeout=300).run()
    second.radio(key="page").set_value("Runs").run()
    assert not second.exception, second.exception
    assert not any("1 / 1 runs" in m.value for m in second.markdown)
    assert list(studies.iterdir()) == []
    assert list(home.iterdir()) == []
