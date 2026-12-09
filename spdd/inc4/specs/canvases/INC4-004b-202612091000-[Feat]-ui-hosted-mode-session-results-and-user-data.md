---
id: INC4-004b
title: Hosted mode — results and user data in the session, import and export
status: Implemented
branch: feat/hosted-mode
requirements: [REQ-NFR-009]
depends_on: [INC4-004a]
owner: Sebastien Bocquet
---

# Hosted mode

## Requirements

- A GUI deployed for several users (`PREDIM_VTOL_HOSTED=1`) writes nothing on the server;
  each browser session has its runs, studies, user data and templates of its own.
- The visitor opens a results folder or a zip and downloads everything as a zip, which the
  installed GUI reads as a studies folder; the user data hashes are the same on disk and in
  a session, so the link between tests and computations survives the trip.
- PredimRC (Excel), the settings and the project files written on the server are not
  available.

## Entities

| Element | Role |
|---|---|
| `settings.hosted()` | `$PREDIM_VTOL_HOSTED` in `1`, `true`, `yes`, `on` |
| `SessionFolders`, `use_session_folders`, `session_folders` | a `ContextVar` redirecting `user_data_dir()` and `templates_folder()` to the session's folders |
| `hosted.HostedSession` | temporary folder (`user_data/`, `templates/`, removed with the session), `MemoryDatabase`; `activate`, `import_files`, `import_zip`, `export_zip`, `is_empty` |
| `ui/storage.py` | `session`, `activate`, `run_store`, `study_store`, `where`, `hosted_sidebar` |
| caches `default_database`, `default_propellers`, `default_tests` | keyed by the user data folder (`cache_clear` kept) |

## Approach

1. The user data stays in files (temporary folder of the session) rather than in memory:
   the loaders, the importers and the data hashes work on folders unchanged, and the hash
   of the user data is the same as on disk by construction.
2. `storage.activate()` right after `st.set_page_config`, at every run of the script:
   Streamlit runs each session in its own thread, so the `ContextVar` set there holds for
   the run.
3. Import: `<folder>/user_data/...` and `<folder>/templates/...` go to the session's
   folders (paths with `..` or a drive ignored); the rest goes to
   `MemoryDatabase.from_files`; then a rerun refreshes the lists read before the sidebar.
4. Export: `MemoryDatabase.to_zip` plus `user_data/` and `templates/`.
5. Hidden in hosted mode: the settings expander, the PredimRC folder, *Save project file*
   (*Download YAML* stays); PredimRC reported unavailable, so the simple model is used.

## Structure

New `hosted.py` and `ui/storage.py`; `settings.py`, `data/user.py`, the three data
caches, `aero/__init__.predimrc_unavailable`, `ui/app.py`, `ui/runs_page.py`,
`ui/studies_page.py` (no module-level `default_database()` any more).

## Operations

Locally nothing changes: `storage.session()` is None, the stores use the studies root and
the user data `~/.predim_vtol`.

## Norms

1. README: deployment section (environment variable, Streamlit Community Cloud secret).

## Safeguards

`tests/test_hosted.py`: two sessions with their own user data and templates; import with
`..` paths ignored and export round trip with user data; same user data hash on disk and
in a session; PredimRC unavailable; two `AppTest` sessions in hosted mode do not share
their runs and write nothing under the studies root nor the tool folder.

## Implementation notes (2026-12-09)

- `studies_page.py` read `default_database()` once at import: in hosted mode every session
  would have seen the motors of the first one. Read at use now.
- The session folder is removed by a `weakref.finalize` when Streamlit drops the session
  state; a server stopped abruptly leaves it in the temporary folder.
- A worker thread started by the evaluation would not see the session folders (a new
  thread starts with an empty context); none is started in hosted mode (no Excel thread).
