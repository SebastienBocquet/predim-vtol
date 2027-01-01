"""User data folder: the session one (hosted mode), else ``$PREDIM_VTOL_USER_DATA``, else
``~/.predim_vtol/data``."""

from __future__ import annotations

import os
from pathlib import Path

from predim_vtol.settings import home_dir
from predim_vtol.settings import session_folders


def user_data_dir() -> Path:
    """Folder of the user data files merged with the shipped ones (may not exist)."""
    session = session_folders()
    if session is not None:
        return session.user_data
    return Path(os.environ.get("PREDIM_VTOL_USER_DATA", home_dir() / "data"))
