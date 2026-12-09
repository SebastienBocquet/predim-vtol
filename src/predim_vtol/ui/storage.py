"""Where the GUI keeps runs, studies and user data: the disk, or the session (hosted mode).

Locally, runs and studies go to the folders of the studies root and the user data to
``~/.predim_vtol``. With ``$PREDIM_VTOL_HOSTED`` (a GUI deployed for several users), they
stay in the :class:`.HostedSession` of the browser session: the visitor opens a results
folder or a zip and downloads everything as a zip (INC4-004b).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

from predim_vtol.hosted import HostedSession
from predim_vtol.mdo.studies import StudyStore
from predim_vtol.runs import RunStore
from predim_vtol.settings import Settings
from predim_vtol.settings import hosted

if TYPE_CHECKING:
    from pathlib import PurePath

SESSION_KEY = "hosted.session"
MESSAGE_KEY = "hosted.message"


def session() -> HostedSession | None:
    """The hosted session of this browser session (hosted mode), else None."""
    if not hosted():
        return None
    if SESSION_KEY not in st.session_state:
        st.session_state[SESSION_KEY] = HostedSession()
    return st.session_state[SESSION_KEY]


def activate() -> None:
    """Use the session's user data and templates in this run (hosted mode); call first."""
    current = session()
    if current is not None:
        current.activate()


def run_store() -> RunStore:
    """The stored runs: the session's, else those of the studies root."""
    current = session()
    return RunStore(database=current.database) if current else RunStore()


def study_store() -> StudyStore:
    """The stored studies: the session's, else those of the studies root."""
    current = session()
    if current is not None:
        return StudyStore(database=current.database)
    return StudyStore(Settings.load().studies_root)


def where(path: PurePath | str) -> str:
    """Where a file was saved, for a message."""
    if hosted():
        return "this session (download your data from the sidebar to keep it)"
    return f"`{path}`"


def hosted_sidebar() -> None:
    """Import and export of the session's results and data (hosted mode)."""
    current = session()
    if current is None:
        return
    st.warning(
        "Deployed version: your runs, studies, motors, propellers, tests and templates stay "
        "in this browser tab only. Download them before leaving; open them again next time."
    )
    with st.expander("Your results and data", expanded=current.is_empty()):
        if message := st.session_state.pop(MESSAGE_KEY, None):
            st.success(message)
        folder = st.file_uploader(
            "Open a results folder",
            accept_multiple_files="directory",
            key="hosted.folder",
            help="A folder downloaded before (extracted zip), or a studies folder of the "
            "local application: runs/, studies, and optionally user_data/ (the files of "
            "~/.predim_vtol/data) and templates/ (~/.predim_vtol/templates).",
        )
        archive = st.file_uploader(
            "Or a zip", type=["zip"], key="hosted.zip", help="A zip downloaded before."
        )
        report = None
        new = [f for f in folder or [] if f.file_id not in current.imported]
        if new:
            report = current.import_files((f.name, f.getvalue()) for f in new)
            current.imported.update(f.file_id for f in new)
        if archive is not None and archive.file_id not in current.imported:
            report = current.import_zip(archive.getvalue())
            current.imported.add(archive.file_id)
        if report is not None:
            # Rerun: the template list, the motors and the runs read above are refreshed.
            st.session_state[MESSAGE_KEY] = f"Opened: {report}."
            st.rerun()
        st.download_button(
            "Download everything (zip)",
            current.export_zip(),
            file_name="predim_vtol_results.zip",
            mime="application/zip",
            on_click="ignore",
            disabled=current.is_empty(),
            key="hosted.download",
            help="Runs, studies, user data and templates of this session. Extracted, it is "
            "a studies folder of the local application.",
        )
