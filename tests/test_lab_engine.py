import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from hashlib import sha256

import pytest
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from lab import LabEngine
from lab.engine import PLAINTEXT_CANARY
from lab.models import (
    AllocationRequest, BlockReason, Client, Component, ComponentKind, Incident, IncidentKind,
    KeySource, ReceiverOutcome, Route, RouteState, ScanOutcome, SecurityPolicy, Topology,
)
from security.encryption import PqcKeyExchange, frame_header


QKD = KeySource.QKD_EMULATED
PQC = KeySource.PQC


def make_topology(a_policy=(QKD, PQC), b_policy=(QKD, PQC), *, allow_cached_qkd=True):
    return Topology(
        "fixture-v1",
        (
            Component("sat-a", ComponentKind.SATELLITE, 100),
            Component("sat-b", ComponentKind.SATELLITE, 100),
            Component("gw-a", ComponentKind.GATEWAY, 100, ("ground-a",)),
            Component("gw-a-backup", ComponentKind.GATEWAY, 100, ("ground-a",)),
            Component("gw-b", ComponentKind.GATEWAY, 100, ("ground-b",)),
            Component("terminal-a", ComponentKind.TERMINAL, 100),
            Component("terminal-b", ComponentKind.TERMINAL, 100),
        ),
        (
            Client("a", 20, 5, 5, SecurityPolicy(a_policy, allow_cached_qkd)),
            Client("b", 25, 4, 5, SecurityPolicy(b_policy)),
        ),
        (
            Route("a-primary", "a", "sat-a", "gw-a", "terminal-a"),
            Route("a-shared", "a", "sat-b", "gw-a-backup", "terminal-a"),
            Route("a-alt", "a", "sat-b", "gw-b", "terminal-a"),
            Route("b-primary", "b", "sat-b", "gw-b", "terminal-b"),
        ),
    )


def test_plaintext_scan_then_protected_receiver_and_map():
    lab = LabEngine(make_topology(), plaintext_routes=("a-primary",), qkd_keys=1)
    assert lab.scan_plaintext("a-primary").outcome is ScanOutcome.NO_TRAFFIC
    with pytest.raises(ValueError, match="active session"):
        lab.prepare_probe("a-primary", b"arbitrary bytes")

    baseline = lab.prepare_probe("a-primary", probe_id="before")
    before = lab.deliver(baseline)
    assert before.outcome is ReceiverOutcome.PLAINTEXT_CANARY
    assert lab.scan_plaintext("a-primary").outcome is ScanOutcome.PLAINTEXT_DETECTED

    active = lab.protect("a-primary")
    frame = lab.prepare_probe("a-primary", probe_id="after")
    after = lab.deliver(frame)
    assert active.state is RouteState.UNVERIFIED
    assert active.key_source is QKD
    assert after.outcome is ReceiverOutcome.ACCEPTED
    assert after.payload_digest == sha256(PLAINTEXT_CANARY).hexdigest()
    assert after.session_id == active.session_id
    assert PLAINTEXT_CANARY not in frame.body
    assert len(frame.body) == len(PLAINTEXT_CANARY) + 16

    hops = lab.observations(after=before.index)
    assert [event.component_id for event in hops] == ["sat-a", "gw-a", "terminal-a"]
    assert {event.frame_digest for event in hops} == {hops[0].frame_digest}
    assert {event.delivery_id for event in hops} == {after.delivery_id}
    assert all(event.context == after.context and event.index < after.index for event in hops)
    assert lab.scan_plaintext("a-primary", after=before.index).outcome is ScanOutcome.NO_CANARY_OBSERVED
    assert lab.deliver(baseline).outcome is ReceiverOutcome.SESSION_MISMATCH

    snapshot = lab.crypto_map()
    route = snapshot.routes[0]
    assert route.state is RouteState.UNVERIFIED
    assert route.data_cipher == "AES-256-GCM"
    assert route.key_establishment == "QKD emulator provisioned key"
    assert route.policy_sources_in_order == (QKD, PQC)
    assert route.active_source is QKD and snapshot.qkd_keys_available == 0
    assert PLAINTEXT_CANARY.decode() not in json.dumps(asdict(snapshot))
    assert lab.events(after=after.index) == lab.events()[after.index:]


@pytest.mark.parametrize("alteration", ("wrong-key", "ciphertext", "tag", "metadata", "oversize", "sequence"))
def test_invalid_frame_is_rejected_without_consuming_replay_state(alteration):
    lab = LabEngine(make_topology(), qkd_keys=1)
    lab.protect("a-primary")
    frame = lab.prepare_probe("a-primary", b"independent synthetic challenge")
    if alteration == "wrong-key":
        aad = frame_header(frame.route_id, frame.probe_id, frame.session_id, frame.sequence)
        wrong_cipher = AESGCM(bytes(32))
        wrong_body = wrong_cipher.encrypt(frame.sequence.to_bytes(12, "big"), b"wrong key fixture", aad)
        changed = replace(frame, body=wrong_body)
    elif alteration == "ciphertext":
        changed = replace(frame, body=bytes([frame.body[0] ^ 1]) + frame.body[1:])
    elif alteration == "tag":
        changed = replace(frame, body=frame.body[:-1] + bytes([frame.body[-1] ^ 1]))
    elif alteration == "metadata":
        changed = replace(frame, probe_id="different-probe-id")
    elif alteration == "oversize":
        changed = replace(frame, body=bytes(65537 + 16))
    else:
        changed = replace(frame, sequence=-1)

    rejected = lab.deliver(changed)
    assert rejected.outcome is ReceiverOutcome.INVALID_FRAME and rejected.payload_digest is None
    assert lab.deliver(frame).outcome is ReceiverOutcome.ACCEPTED


def test_replay_concurrency_and_out_of_order_window_then_rekey():
    lab = LabEngine(make_topology(), qkd_keys=2)
    first = lab.protect("a-primary")
    one = lab.prepare_probe("a-primary")
    two = lab.prepare_probe("a-primary")
    assert (one.sequence, two.sequence) == (1, 2)
    assert one.body != two.body
    assert lab.deliver(two).outcome is ReceiverOutcome.ACCEPTED
    with ThreadPoolExecutor(max_workers=2) as pool:
        duplicate = list(pool.map(lab.deliver, (one, one)))
    assert {verdict.outcome for verdict in duplicate} == {ReceiverOutcome.ACCEPTED, ReceiverOutcome.REPLAY_REJECTED}
    assert duplicate[0].delivery_id != duplicate[1].delivery_id

    delayed = lab.prepare_probe("a-primary")
    for _ in range(64):
        latest = lab.prepare_probe("a-primary")
    assert lab.deliver(latest).outcome is ReceiverOutcome.ACCEPTED
    assert lab.deliver(delayed).outcome is ReceiverOutcome.REPLAY_REJECTED

    fresh = lab.protect("a-primary", key_source=QKD, rotate=True)
    assert fresh.key_source is QKD and fresh.session_id != first.session_id
    assert lab.deliver(two).outcome is ReceiverOutcome.SESSION_MISMATCH
    assert lab.prepare_probe("a-primary").sequence == 1
    assert lab.probe("a-primary").outcome is ReceiverOutcome.ACCEPTED


def test_satellite_loss_gateway_quarantine_and_shared_ground_domain():
    lab = LabEngine(make_topology(), qkd_keys=1)
    lab.protect("a-primary")
    frame = lab.prepare_probe("a-primary")
    plan = lab.create_plan((AllocationRequest("a-primary"),))
    incident = lab.inject(Incident(IncidentKind.SATELLITE_LOSS, "sat-a"))
    assert incident.affected_route_ids == ("a-primary",)
    assert lab.execute(plan).allocations[0].reason is BlockReason.STALE_PLAN
    assert lab.deliver(frame).outcome is ReceiverOutcome.ROUTE_UNAVAILABLE
    assert lab.protect("a-primary").reason is BlockReason.ROUTE_UNAVAILABLE

    lab.inject(Incident(IncidentKind.GATEWAY_QUARANTINE, "gw-a"))
    shared = lab.inject(Incident(IncidentKind.DOMAIN_DOWN, "ground-a"))
    assert shared.affected_route_ids == ("a-primary", "a-shared")
    lab.inject(Incident(IncidentKind.COMPONENT_RESTORED, "sat-a"))
    assert lab.protect("a-shared").reason is BlockReason.ROUTE_UNAVAILABLE
    assert lab.protect("a-primary").reason is BlockReason.ROUTE_UNAVAILABLE
    recovered = lab.protect("a-alt")
    verdict = lab.probe("a-alt")
    assert recovered.key_source is PQC and verdict.outcome is ReceiverOutcome.ACCEPTED
    assert verdict.context.incident_epoch == 4 and verdict.receiver_id == "client:a"


@pytest.mark.parametrize("allow_cached", (True, False))
def test_qkd_link_down_stock_and_policy(allow_cached):
    lab = LabEngine(make_topology(allow_cached_qkd=allow_cached), qkd_keys=2)
    original = lab.protect("a-primary")
    lab.inject(Incident(IncidentKind.QKD_LINK_DOWN))
    assert not lab.crypto_map().qkd_link_up and lab.crypto_map().qkd_keys_available == 1
    assert lab.protect("b-primary").key_source is QKD
    protected = lab.protect("a-primary")
    assert protected.key_source is (QKD if allow_cached else PQC)
    assert (protected.session_id == original.session_id) is allow_cached
    assert lab.probe("a-primary").outcome is ReceiverOutcome.ACCEPTED
    with pytest.raises(ValueError, match="link must be up"):
        lab.provision_qkd(1)


def test_qkd_expiry_retires_session_and_prunes_remaining_stock():
    now = [0.0]
    lab = LabEngine(make_topology(a_policy=(QKD,)), qkd_keys=2, qkd_key_ttl=10, clock=lambda: now[0])
    lab.protect("a-primary")
    frame = lab.prepare_probe("a-primary")
    now[0] = 10
    assert lab.crypto_map().qkd_keys_available == 0
    assert lab.deliver(frame).outcome is ReceiverOutcome.SESSION_MISMATCH
    assert lab.protect("a-primary").reason is BlockReason.QKD_KEY_UNAVAILABLE


def test_qkd_only_rekey_failure_preserves_the_current_valid_session():
    lab = LabEngine(make_topology(a_policy=(QKD,)), qkd_keys=1)
    original = lab.protect("a-primary")
    assert lab.protect("a-primary", rotate=True).reason is BlockReason.QKD_KEY_UNAVAILABLE
    outcome = lab.probe("a-primary")
    assert outcome.outcome is ReceiverOutcome.ACCEPTED and outcome.session_id == original.session_id


def test_exhaustion_blocks_strict_client_and_qkd_return_rotates_flexible_client():
    lab = LabEngine(make_topology(a_policy=(QKD,)), qkd_keys=1)
    lab.inject(Incident(IncidentKind.QKD_LINK_DOWN))
    lab.inject(Incident(IncidentKind.QKD_KEYS_EXHAUSTED))
    assert lab.protect("a-primary", key_source=PQC).reason is BlockReason.POLICY_FORBIDS_SOURCE
    assert lab.protect("a-primary").reason is BlockReason.QKD_KEY_UNAVAILABLE
    fallback = lab.protect("b-primary")
    assert fallback.key_source is PQC
    assert lab.probe("b-primary").outcome is ReceiverOutcome.ACCEPTED
    pqc_map = lab.crypto_map().routes[-1]
    assert pqc_map.key_establishment == "ML-KEM-768"
    assert "ML-DSA-65" in pqc_map.peer_authentication

    old = lab.prepare_probe("b-primary")
    lab.inject(Incident(IncidentKind.QKD_LINK_UP))
    lab.provision_qkd(1)
    migrated = lab.protect("b-primary")
    assert migrated.key_source is QKD and migrated.session_id != fallback.session_id
    assert lab.deliver(old).outcome is ReceiverOutcome.SESSION_MISMATCH
    assert lab.probe("b-primary").outcome is ReceiverOutcome.ACCEPTED


def test_pqc_pinned_identity_verification_fails_closed(monkeypatch):
    lab = LabEngine(make_topology(a_policy=(PQC,)))
    exchange = PqcKeyExchange(("satellite:sat-a", "client:a"))
    exchange._trusted["client:a"] = MLDSA65PrivateKey.generate().public_key()
    monkeypatch.setattr(lab, "_pqc", exchange)
    assert lab.protect("a-primary").reason is BlockReason.PEER_AUTHENTICATION_FAILED
    with pytest.raises(ValueError, match="active session"):
        lab.prepare_probe("a-primary")


def test_combined_fault_requires_new_delivery_for_each_recovery_claim():
    topology = make_topology(a_policy=(QKD,))
    alternate = Route("b-alt", "b", "sat-b", "gw-a-backup", "terminal-b")
    lab = LabEngine(replace(topology, routes=(*topology.routes, alternate)), qkd_keys=3)
    assert lab.protect("a-primary").key_source is QKD
    assert lab.protect("b-primary").key_source is QKD
    assert lab.probe("a-primary").outcome is ReceiverOutcome.ACCEPTED
    before = lab.probe("b-primary")
    assert before.outcome is ReceiverOutcome.ACCEPTED

    lab.inject(Incident(IncidentKind.SATELLITE_LOSS, "sat-a"))
    lab.inject(Incident(IncidentKind.GATEWAY_QUARANTINE, "gw-b"))
    lab.inject(Incident(IncidentKind.QKD_LINK_DOWN))
    exhausted = lab.inject(Incident(IncidentKind.QKD_KEYS_EXHAUSTED))
    plan = lab.create_plan((AllocationRequest("a-shared"), AllocationRequest("b-alt")))
    strict, flexible = lab.execute(plan).allocations
    assert strict.reason is BlockReason.QKD_KEY_UNAVAILABLE
    assert flexible.key_source is PQC and flexible.session_id != before.session_id
    after = lab.probe("b-alt", b"fresh recovery probe")
    assert after.outcome is ReceiverOutcome.ACCEPTED and after.context == exhausted.context
    assert after.payload_digest == sha256(b"fresh recovery probe").hexdigest()
    assert [event.component_id for event in lab.observations(after=exhausted.index)] == [
        "sat-b", "gw-a-backup", "terminal-b",
    ]


def test_peer_revocation_retires_live_session_and_prevents_fallback():
    lab = LabEngine(make_topology(a_policy=(PQC,)))
    assert lab.protect("a-primary").key_source is PQC
    frame = lab.prepare_probe("a-primary")
    lab.inject(Incident(IncidentKind.PEER_TRUST_REVOKED, "client:a"))
    assert lab.deliver(frame).outcome is ReceiverOutcome.ROUTE_UNAVAILABLE
    assert lab.protect("a-alt").reason is BlockReason.PEER_AUTHENTICATION_FAILED


def test_unavailable_pqc_fails_closed(monkeypatch):
    def unavailable(_exchange, _sender, _receiver, _context):
        raise UnsupportedAlgorithm("PQC backend unavailable")

    monkeypatch.setattr(PqcKeyExchange, "establish", unavailable)
    lab = LabEngine(make_topology(a_policy=(PQC,)))
    assert lab.protect("a-primary").reason is BlockReason.CRYPTO_UNAVAILABLE


def test_parallel_execution_competes_for_one_key_and_retries_are_idempotent():
    lab = LabEngine(make_topology(a_policy=(QKD,), b_policy=(QKD,)), qkd_keys=1)
    a = lab.create_plan((AllocationRequest("a-primary"),), execution_id="a")
    b = lab.create_plan((AllocationRequest("b-primary"),), execution_id="b")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lab.execute, (a, b, a)))
    assert results[0] == results[2]
    allocations = [result.allocations[0] for result in results[:2]]
    assert {item.state for item in allocations} == {RouteState.BLOCKED, RouteState.UNVERIFIED}
    assert next(item.reason for item in allocations if item.state is RouteState.BLOCKED) is BlockReason.QKD_KEY_UNAVAILABLE
    assert lab.crypto_map().qkd_keys_available == 0
    with pytest.raises(ValueError, match="already used"):
        lab.execute(replace(a, requests=b.requests))


def test_75_mbps_capacity_fixture_separates_policy_and_capacity_exclusions():
    clients = tuple(Client(name, demand, priority, 10, SecurityPolicy(policy)) for name, demand, priority, policy in (
        ("military", 20, 5, (QKD,)), ("government", 25, 4, (QKD, PQC)),
        ("emergency", 30, 5, (QKD, PQC)), ("critical", 20, 3, (PQC, QKD)),
        ("commercial", 15, 1, (PQC, QKD)),
    ))
    topology = Topology("demo-75", (
        Component("sat", ComponentKind.SATELLITE, 100), Component("gw", ComponentKind.GATEWAY, 75),
        Component("terminal", ComponentKind.TERMINAL, 100),
    ), clients, tuple(Route(client.id, client.id, "sat", "gw", "terminal") for client in clients))
    lab = LabEngine(topology)
    lab.inject(Incident(IncidentKind.QKD_LINK_DOWN))
    lab.inject(Incident(IncidentKind.QKD_KEYS_EXHAUSTED))
    execution = lab.execute(lab.create_plan(AllocationRequest(client.id) for client in clients))
    reasons = {item.route_id: item.reason for item in execution.allocations if item.reason is not None}
    assert reasons == {"military": BlockReason.QKD_KEY_UNAVAILABLE, "commercial": BlockReason.CAPACITY_EXCEEDED}
    for client_id in ("government", "emergency", "critical"):
        assert lab.probe(client_id).outcome is ReceiverOutcome.ACCEPTED


def test_reject_wrong_component_kind_and_duplicate_client_allocations():
    lab = LabEngine(make_topology())
    with pytest.raises(ValueError, match="Invalid component target"):
        lab.inject(Incident(IncidentKind.GATEWAY_QUARANTINE, "sat-a"))
    assert not lab.events()
    with pytest.raises(ValueError, match="one route per client"):
        lab.create_plan((AllocationRequest("a-primary"), AllocationRequest("a-alt")))
