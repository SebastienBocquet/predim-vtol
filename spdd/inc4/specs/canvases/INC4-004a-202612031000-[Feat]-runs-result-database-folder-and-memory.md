---
id: INC4-004a
title: Result databases — folder and memory
status: Implemented
branch: feat/result-database
requirements: [REQ-UI-013, REQ-MDO-009]
depends_on: [INC4-001]
owner: Sebastien Bocquet
---

# Result databases — folder and memory

## Requirements

- Runs and studies are stored in a database that may be the folders of the studies root
  (as before) or the memory of a GUI session, without changing their formats.
- The records in memory are imported from a folder with the layout of the studies root,
  and exported as a zip with that layout, which the local GUI reads as it is.
- No visible change in the local GUI; the hosted mode that uses the memory database is
  INC4-004b.

## Entities

```mermaid
classDiagram
direction TB
class ResultDatabase { <<Protocol>> +write(kind, base, files) id +ids(kind) +names(kind, id) +read(kind, id, name) +replace(kind, id, name, content) +delete(kind, id) +location(kind, id) +describe(kind) }
class FolderDatabase { +folders: kind → Path +at(root) }
class MemoryDatabase { +from_files(paths, bytes) +from_zip(data) +merge(other) +to_zip() }
class RunStore { +database }
class StudyStore { +database }
ResultDatabase <|.. FolderDatabase
ResultDatabase <|.. MemoryDatabase
RunStore --> ResultDatabase
StudyStore --> ResultDatabase
```

A record is an identifier and named files as bytes, written once (`write`); `replace`
rewrites one file (renaming only). Kinds `run` and `study`; layout `runs/<id>/` and
`<id>/` under the studies root; a folder is a record of a kind when it holds its marker
files (`summary.json` + `project.yaml`, or `study.yaml`).

## Approach

1. The stores keep their formats and serialise to bytes; the database only keeps files.
2. `FolderDatabase.write`: unique id (`base`, `base-2`...), files written in a hidden
   temporary folder renamed at the end (atomic, as before).
3. `MemoryDatabase.from_files`: files grouped by folder, the kind by the marker files, so
   a studies root, a folder of runs or a zip import alike; hidden folders ignored.
4. `location(kind, id)`: the folder on disk, or `runs/<id>` in the layout of a memory
   database; `StoredRun.id` and `Study.id` stay `path.name`.
5. The cache of the inputs recomputed from the migrated projects is keyed by the content
   hash of `project.yaml` instead of the folder and its modification time.

## Structure

New `runs/database.py`; `runs/store.py` and `mdo/studies.py` on top of it; the Runs and
Studies pages show `describe()` instead of the folder.

## Operations

- `RunStore(root=None, database=None)`, `StudyStore(root=None, database=None)`: a folder
  database of the root (default from the settings) unless a database is given.
- `save` and `rerun` return the location of the new record.

## Norms

1. Files written as bytes: LF line endings on every platform (`write_text` wrote CRLF on
   Windows); readers accept both.

## Safeguards

1. `tests/runs/test_database.py`: both databases behave the same; folder → memory → zip →
   folder gives the same bytes; the run collection is the same from either database;
   import by marker files; merge keeps the records present; stores on a memory database.
2. `tests/runs/test_store.py` and `tests/mdo/test_studies.py` pass unchanged.

## Implementation notes (2026-12-03)

- INC4-004 split in two pull requests: the database (this canvas) and the hosted mode
  (INC4-004b), which changes the GUI and the user data.
