"""P8 acceptance of the integrated P6 lab scenario (observer evidence, synthetic lab).

Uses the lab's default PQC backend. The P4 liboqs handshake variant is run with
`python -m lab.demo --p4` (see reports/evidence/README.md).
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
pytest.importorskip("cryptography")

from lab.demo import run_demo  # noqa: E402


@pytest.fixture(scope="module")
def run():
    return json.loads(json.dumps(run_demo()))


def _stage(run, name):
    return next(stage for stage in run["stages"] if stage["id"] == name)


def _probe(run, stage, label):
    return next(probe for probe in _stage(run, stage)["probes"] if probe["label"] == label)


def _allocation(run, stage, route_id):
    allocations = _stage(run, stage)["execution"]["allocations"]
    return next(item for item in allocations if item["route_id"] == route_id)


def test_plaintext_is_visible_before_and_not_after(run):
    assert _stage(run, "before")["scan"]["outcome"] == "PLAINTEXT_DETECTED"
    assert _stage(run, "protected")["scan"]["outcome"] == "NO_CANARY_OBSERVED"
    protected = _probe(run, "protected", "protected_canary")
    assert protected["outcome"] == "ACCEPTED" and protected["payload_matches"] is True


def test_altered_and_replayed_frames_are_rejected(run):
    assert _probe(run, "protected", "altered_frame")["outcome"] == "INVALID_FRAME"
    assert _probe(run, "protected", "duplicate_frame")["outcome"] == "REPLAY_REJECTED"


def test_quarantined_path_delivers_nothing(run):
    assert _probe(run, "incident", "primary_unavailable")["outcome"] == "ROUTE_UNAVAILABLE"


def test_flexible_client_recovers_with_pqc_and_verified_delivery(run):
    assert _allocation(run, "recovered", "emergency-backup")["key_source"] == "PQC"
    probe = _probe(run, "recovered", "pqc_recovery")
    assert probe["outcome"] == "ACCEPTED" and probe["payload_matches"] is True
    assert [d["client_id"] for d in run["recovered_deliveries"]] == ["emergency"]


def test_qkd_only_client_stays_blocked(run):
    allocation = _allocation(run, "recovered", "command-backup")
    assert allocation["state"] == "BLOCKED"
    assert allocation["key_source"] is None
    assert allocation["reason"] == "QKD_KEY_UNAVAILABLE"


def test_output_names_no_secret_fields(run):
    text = json.dumps(run).lower()
    for word in ("private_key", "shared_secret", "traffic_key", "key_bytes"):
        assert word not in text
