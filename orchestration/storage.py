"""SQLite persistence for topology, run snapshots, and public lab evidence."""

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
                CREATE TABLE IF NOT EXISTS lab_evidence (
                    run_id TEXT NOT NULL REFERENCES runs(id),
                    evidence_ref TEXT NOT NULL,
                    document TEXT NOT NULL,
                    PRIMARY KEY (run_id, evidence_ref)
                );
                CREATE TABLE IF NOT EXISTS security_reports (
                    report_id TEXT PRIMARY KEY NOT NULL,
                    simulation_id TEXT NOT NULL REFERENCES runs(id),
                    digest TEXT NOT NULL,
                    document TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS security_reports_simulation
                    ON security_reports(simulation_id);
                CREATE TABLE IF NOT EXISTS crypto_benchmarks (
                    benchmark_id TEXT PRIMARY KEY NOT NULL,
                    document TEXT NOT NULL,
                    created_at TEXT NOT NULL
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

    def save_evidence(self, run_id: str, evidence_ref: str, document: dict[str, Any]) -> None:
        """Save the observer's public record. Repeating the same record is safe."""
        if not isinstance(document, dict):
            raise TypeError("Evidence must be a JSON object")
        document_json = json.dumps(document, sort_keys=True, allow_nan=False)
        with self._connection() as connection:
            try:
                inserted = connection.execute(
                    """
                    INSERT INTO lab_evidence (run_id, evidence_ref, document)
                    VALUES (?, ?, ?) ON CONFLICT(run_id, evidence_ref) DO NOTHING
                    """,
                    (run_id, evidence_ref, document_json),
                )
            except sqlite3.IntegrityError as exc:
                if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                    raise RunNotFound(run_id) from None
                raise
            if inserted.rowcount == 0:
                stored = self._evidence_row(connection, run_id, evidence_ref)
                if stored is None or stored["document"] != document_json:
                    raise StateConflict("Evidence reference already has a different document")

    def get_evidence(self, run_id: str, evidence_ref: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = self._evidence_row(connection, run_id, evidence_ref)
            return None if row is None else json.loads(row["document"])

    def save_security_report(
        self,
        report_id: str,
        simulation_id: str,
        digest: str,
        document: dict[str, Any],
        created_at: str,
    ) -> None:
        """Persist one sanitized security report, linked to its simulation run."""
        if not isinstance(document, dict):
            raise TypeError("Security report must be a JSON object")
        document_json = json.dumps(document, sort_keys=True, allow_nan=False)
        with self._connection() as connection:
            try:
                inserted = connection.execute(
                    """
                    INSERT INTO security_reports
                        (report_id, simulation_id, digest, document, created_at)
                    VALUES (?, ?, ?, ?, ?) ON CONFLICT(report_id) DO NOTHING
                    """,
                    (report_id, simulation_id, digest, document_json, created_at),
                )
            except sqlite3.IntegrityError as exc:
                if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                    raise RunNotFound(simulation_id) from None
                raise
            if inserted.rowcount == 0:
                stored = self._security_report_row(connection, report_id)
                if stored is None or stored["document"] != document_json:
                    raise StateConflict("Security report identifier already has different content")

    def get_security_report(self, report_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = self._security_report_row(connection, report_id)
            return None if row is None else json.loads(row["document"])

    def list_security_reports(self, simulation_id: str | None = None) -> list[dict[str, Any]]:
        with self._connection() as connection:
            if simulation_id is None:
                rows = connection.execute(
                    "SELECT document FROM security_reports ORDER BY rowid"
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT document FROM security_reports WHERE simulation_id = ? ORDER BY rowid",
                    (simulation_id,),
                ).fetchall()
            return [json.loads(row["document"]) for row in rows]

    @staticmethod
    def _security_report_row(connection: sqlite3.Connection, report_id: str) -> sqlite3.Row | None:
        return connection.execute(
            "SELECT report_id, simulation_id, digest, document, created_at "
            "FROM security_reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()

    def save_crypto_benchmark(
        self,
        benchmark_id: str,
        document: dict[str, Any],
        created_at: str,
    ) -> None:
        """Persist one sanitized benchmark result; it is independent of a run."""
        if not isinstance(document, dict):
            raise TypeError("Benchmark result must be a JSON object")
        document_json = json.dumps(document, sort_keys=True, allow_nan=False)
        with self._connection() as connection:
            inserted = connection.execute(
                """
                INSERT INTO crypto_benchmarks (benchmark_id, document, created_at)
                VALUES (?, ?, ?) ON CONFLICT(benchmark_id) DO NOTHING
                """,
                (benchmark_id, document_json, created_at),
            )
            if inserted.rowcount == 0:
                row = connection.execute(
                    "SELECT document FROM crypto_benchmarks WHERE benchmark_id = ?",
                    (benchmark_id,),
                ).fetchone()
                if row is None or row["document"] != document_json:
                    raise StateConflict("Benchmark identifier already has different content")

    def get_crypto_benchmark(self, benchmark_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT document FROM crypto_benchmarks WHERE benchmark_id = ?",
                (benchmark_id,),
            ).fetchone()
            return None if row is None else json.loads(row["document"])

    def list_crypto_benchmarks(self, limit: int | None = None) -> list[dict[str, Any]]:
        with self._connection() as connection:
            if limit is None:
                rows = connection.execute(
                    "SELECT document FROM crypto_benchmarks ORDER BY rowid DESC"
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT document FROM crypto_benchmarks ORDER BY rowid DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [json.loads(row["document"]) for row in rows]

    @staticmethod
    def _evidence_row(connection: sqlite3.Connection, run_id: str, evidence_ref: str) -> sqlite3.Row | None:
        return connection.execute(
            "SELECT document FROM lab_evidence WHERE run_id = ? AND evidence_ref = ?",
            (run_id, evidence_ref),
        ).fetchone()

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
