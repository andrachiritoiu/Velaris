"""SQLite persistence for validated topology and run snapshots."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
from typing import Any


class StateConflict(Exception):
    """An identifier or revision conflicts with persisted state."""


class RunNotFound(Exception):
    """No persisted run has the requested identifier."""


@dataclass(frozen=True)
class RunSnapshot:
    run_id: str
    topology_version: str
    revision: int
    state: dict[str, Any]


class StateStore:
    """Store serialized snapshots independently of the HTTP contracts."""

    def __init__(self, path: Path) -> None:
        self.path = path.resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS topologies (
                    version TEXT PRIMARY KEY NOT NULL,
                    document TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY NOT NULL,
                    topology_version TEXT NOT NULL REFERENCES topologies(version),
                    revision INTEGER NOT NULL CHECK (revision >= 1),
                    state TEXT NOT NULL
                );
                """
            )

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection

    def create_run(
        self,
        run_id: str,
        topology_version: str,
        topology: dict[str, Any],
        state: dict[str, Any],
    ) -> RunSnapshot:
        """Persist the topology and initial state as one transaction."""
        topology_json = json.dumps(topology, sort_keys=True, allow_nan=False)
        state_json = json.dumps(state, allow_nan=False)
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO topologies VALUES (?, ?) ON CONFLICT(version) DO NOTHING",
                (topology_version, topology_json),
            )
            stored = connection.execute(
                "SELECT document FROM topologies WHERE version = ?", (topology_version,)
            ).fetchone()
            if stored["document"] != topology_json:
                raise StateConflict("Topology version already has a different document")

            inserted = connection.execute(
                """
                INSERT INTO runs (id, topology_version, revision, state)
                VALUES (?, ?, 1, ?) ON CONFLICT(id) DO NOTHING
                """,
                (run_id, topology_version, state_json),
            )
            if inserted.rowcount == 0:
                raise StateConflict("Run identifier already exists")
            return RunSnapshot(run_id, topology_version, 1, json.loads(state_json))

    def get_topology(self, version: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT document FROM topologies WHERE version = ?", (version,)
            ).fetchone()
            return None if row is None else json.loads(row["document"])

    def get_latest_topology(self) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT topologies.document
                FROM runs JOIN topologies ON topologies.version = runs.topology_version
                ORDER BY runs.rowid DESC LIMIT 1
                """
            ).fetchone()
            return None if row is None else json.loads(row["document"])

    def get_run(self, run_id: str) -> RunSnapshot | None:
        with self._connection() as connection:
            row = self._run_row(connection, run_id)
            return None if row is None else self._snapshot(row)

    def list_runs(self) -> list[RunSnapshot]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT id, topology_version, revision, state FROM runs ORDER BY rowid"
            )
            return [self._snapshot(row) for row in rows]

    def update_run(
        self, run_id: str, expected_revision: int, state: dict[str, Any]
    ) -> RunSnapshot:
        """Replace a run snapshot only if its revision still matches."""
        state_json = json.dumps(state, allow_nan=False)
        with self._connection() as connection:
            updated = connection.execute(
                """
                UPDATE runs SET revision = revision + 1, state = ?
                WHERE id = ? AND revision = ?
                """,
                (state_json, run_id, expected_revision),
            )
            row = self._run_row(connection, run_id)
            if row is None:
                raise RunNotFound(run_id)
            if updated.rowcount == 0:
                raise StateConflict("Run revision changed")
            return self._snapshot(row)

    @staticmethod
    def _run_row(connection: sqlite3.Connection, run_id: str) -> sqlite3.Row | None:
        return connection.execute(
            "SELECT id, topology_version, revision, state FROM runs WHERE id = ?", (run_id,)
        ).fetchone()

    @staticmethod
    def _snapshot(row: sqlite3.Row) -> RunSnapshot:
        return RunSnapshot(
            run_id=row["id"],
            topology_version=row["topology_version"],
            revision=row["revision"],
            state=json.loads(row["state"]),
        )
