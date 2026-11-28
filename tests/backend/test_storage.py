from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
from threading import Barrier
import unittest

from orchestration.storage import RunNotFound, StateConflict, StateStore


class StateStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(temp) / "state" / "backend.sqlite3"
        self.store = StateStore(self.path)
        self.topology = {"satellites": [{"id": "sat-1"}]}

    def create_run(self, run_id: str = "run-1", version: str = "v1"):
        return self.store.create_run(run_id, version, self.topology, {"stage": "imported"})

    def test_import_and_update_survive_reopening(self):
        initial = self.create_run()
        self.assertEqual(initial.revision, 1)
        second = self.store.update_run(initial.run_id, initial.revision, {"stage": "detected"})

        reopened = StateStore(self.path)
        self.assertEqual(reopened.get_topology("v1"), self.topology)
        self.assertEqual(reopened.get_run("run-1"), second)
        self.assertEqual(second.revision, 2)

    def test_two_runs_can_reference_same_topology(self):
        self.create_run()
        second = self.create_run("run-2")
        self.assertEqual(second.topology_version, "v1")
        self.assertEqual(self.store.get_topology("v1"), self.topology)

    def test_existing_topology_version_cannot_change(self):
        self.create_run()
        with self.assertRaises(StateConflict):
            self.store.create_run("run-2", "v1", {"satellites": []}, {"stage": "imported"})
        self.assertEqual(self.store.get_topology("v1"), self.topology)
        self.assertIsNone(self.store.get_run("run-2"))

    def test_duplicate_run_rolls_back_new_topology(self):
        initial = self.create_run()
        with self.assertRaises(StateConflict):
            self.create_run(version="v2")
        self.assertIsNone(self.store.get_topology("v2"))
        self.assertEqual(self.store.get_run(initial.run_id), initial)

    def test_missing_and_stale_updates_are_distinct(self):
        with self.assertRaises(RunNotFound):
            self.store.update_run("missing", 1, {})
        initial = self.create_run()
        with self.assertRaises(StateConflict):
            self.store.update_run(initial.run_id, 0, {})
        self.assertEqual(self.store.get_run(initial.run_id), initial)

    def test_concurrent_writers_do_not_lose_an_update(self):
        initial = self.create_run()
        ready = Barrier(2)

        def update(stage):
            store = StateStore(self.path)
            ready.wait(timeout=5)
            try:
                return store.update_run(initial.run_id, initial.revision, {"stage": stage})
            except StateConflict:
                return None

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(update, ("detected", "unavailable")))
        winner, = [state for state in outcomes if state is not None]
        self.assertEqual(self.store.get_run(initial.run_id), winner)
        self.assertEqual(winner.revision, 2)

    def test_nonfinite_json_is_rejected_before_writing(self):
        with self.assertRaises(ValueError):
            self.store.create_run("run-1", "v1", self.topology, {"rto_seconds": float("nan")})
        self.assertIsNone(self.store.get_topology("v1"))
        self.assertIsNone(self.store.get_run("run-1"))
