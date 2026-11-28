from dataclasses import replace
from hashlib import sha256
import json

import pytest

from lab import LabEngine
from lab.engine import PLAINTEXT_CANARY
from lab.models import (
    Client, Component, ComponentKind, KeySource, ReceiverOutcome, Route, RunContext,
    SecurityPolicy, Topology,
)
from validation.observer import observe_delivery


ROUTE = Route("demo-route", "demo-client", "demo-satellite", "demo-gateway", "demo-terminal")
CHALLENGE = b"synthetic observer test challenge"


@pytest.fixture
def lab():
    components = tuple(Component(node, kind, 20) for node, kind in zip(ROUTE.path, ComponentKind, strict=True))
    client = Client(ROUTE.client_id, 10, 4, 2.0, SecurityPolicy((KeySource.QKD_EMULATED,)))
    return LabEngine(
        Topology("observer-v1", components, (client,), (ROUTE,)),
        plaintext_routes=(ROUTE.id,), qkd_keys=1, run_id="observer-lab", clock=lambda: 5.0,
    )


def test_observer_serializes_correlated_before_and_after_evidence(lab):
    baseline = lab.probe(ROUTE.id, probe_id="before")
    before = observe_delivery(
        baseline, lab.observations(), expected_path=ROUTE.path, expected_receiver_id=ROUTE.peers[1],
        expected_payload_digest=sha256(PLAINTEXT_CANARY).hexdigest(), expected_session_id=None,
        expected_outcome=ReceiverOutcome.PLAINTEXT_CANARY, require_protected=False,
    )
    allocation = lab.protect(ROUTE.id)
    delivery = lab.probe(ROUTE.id, CHALLENGE, probe_id="after")
    after = observe_delivery(
        delivery, iter(lab.observations()), expected_path=ROUTE.path,
        expected_receiver_id=ROUTE.peers[1], expected_payload_digest=sha256(CHALLENGE).hexdigest(),
        expected_session_id=allocation.session_id, expected_context=RunContext("observer-lab", "observer-v1", 0),
        expected_route_id=ROUTE.id, expected_probe_id="after",
    )

    assert before.passed and after.passed
    serialized = json.dumps(after.as_dict(), allow_nan=False)
    evidence = json.loads(serialized)
    assert evidence["evidence_ref"] == after.evidence_ref != before.evidence_ref
    assert evidence["receiver_verdict"]["outcome"] == "ACCEPTED"
    assert all(hop["delivery_id"] == delivery.delivery_id for hop in evidence["hop_observations"])
    assert [hop["component_id"] for hop in evidence["hop_observations"]] == list(ROUTE.path)
    assert CHALLENGE.decode() not in serialized
    assert PLAINTEXT_CANARY.decode() not in json.dumps(before.as_dict())


@pytest.mark.parametrize("mutation,problem", [
    ({"delivery_id": "other-delivery"}, "path_mismatch"),
    ({"context": RunContext("other-run", "observer-v1", 1)}, "hop_metadata_mismatch"),
    ({"route_id": "other-route"}, "hop_metadata_mismatch"),
    ({"probe_id": "other-probe"}, "hop_metadata_mismatch"),
    ({"session_id": "other-session"}, "hop_metadata_mismatch"),
    ({"sequence": 2}, "hop_metadata_mismatch"),
    ({"component_id": "other-gateway"}, "path_mismatch"),
    ({"frame_digest": "0" * 64}, "wire_observation_mismatch"),
    ({"frame_size": 1}, "wire_observation_mismatch"),
    ({"index": 99}, "event_order_invalid"),
    ({"timestamp": 6.0}, "event_order_invalid"),
    ({"timestamp": float("nan")}, "event_order_invalid"),
    ({"plaintext_canary_seen": True}, "protected_transport_unverified"),
])
def test_observer_refuses_inconsistent_hop_evidence(lab, mutation, problem):
    allocation = lab.protect(ROUTE.id)
    verdict = lab.probe(ROUTE.id, CHALLENGE)
    first, *rest = lab.observations()
    observed = observe_delivery(
        verdict, (replace(first, **mutation), *rest), expected_path=ROUTE.path,
        expected_receiver_id=ROUTE.peers[1], expected_payload_digest=sha256(CHALLENGE).hexdigest(),
        expected_session_id=allocation.session_id,
    )
    assert not observed.passed
    assert problem in observed.problems
    json.dumps(observed.as_dict(), allow_nan=False)


def test_observer_verifies_receiver_rejections_without_accepting_them_as_deliveries(lab):
    allocation = lab.protect(ROUTE.id)
    original = lab.prepare_probe(ROUTE.id, CHALLENGE)
    accepted = lab.deliver(original)
    altered = replace(original, body=original.body[:-1] + bytes([original.body[-1] ^ 1]))
    invalid = lab.deliver(altered)
    replayed = lab.deliver(original)

    for verdict, expected in (
        (invalid, ReceiverOutcome.INVALID_FRAME), (replayed, ReceiverOutcome.REPLAY_REJECTED),
    ):
        evidence = observe_delivery(
            verdict, lab.observations(), expected_path=ROUTE.path, expected_receiver_id=ROUTE.peers[1],
            expected_payload_digest=None, expected_session_id=allocation.session_id, expected_outcome=expected,
        )
        assert evidence.passed
        assert evidence.as_dict()["receiver_verdict"]["payload_digest"] is None

    refusal = observe_delivery(
        accepted, lab.observations(), expected_path=ROUTE.path, expected_receiver_id=ROUTE.peers[1],
        expected_payload_digest=None, expected_session_id=allocation.session_id,
        expected_outcome=ReceiverOutcome.REPLAY_REJECTED,
    )
    assert refusal.problems == ("outcome_mismatch", "unexpected_payload_digest")


def test_observer_checks_receiver_against_independently_supplied_expectations(lab):
    lab.protect(ROUTE.id)
    verdict = lab.probe(ROUTE.id, CHALLENGE)
    evidence = observe_delivery(
        verdict, lab.observations(), expected_path=ROUTE.path,
        expected_receiver_id="someone-else", expected_payload_digest=sha256(b"other challenge").hexdigest(),
        expected_session_id="other-session", expected_context=RunContext("another-lab", "observer-v2", 1),
        expected_route_id="other-route", expected_probe_id="other-probe",
    )
    assert evidence.problems == (
        "run_context_mismatch", "route_mismatch", "probe_mismatch", "receiver_mismatch",
        "session_mismatch", "payload_digest_mismatch",
    )
