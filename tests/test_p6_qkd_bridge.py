from dataclasses import replace
from hashlib import sha256

import pytest

from lab import LabEngine
from lab.engine import QkdExchangeUnavailable
from lab.models import (
    AllocationRequest, BlockReason, Client, Component, ComponentKind, Incident, IncidentKind,
    KeySource, ReceiverOutcome, Route, SecurityPolicy, Topology,
)
from security.p6_qkd import P5LabQkd


QKD = KeySource.QKD_EMULATED
PQC = KeySource.PQC


def make_topology() -> Topology:
    return Topology(
        "p5-p6-bridge-tests",
        (
            Component("satellite", ComponentKind.SATELLITE, 3.0),
            Component("gateway-a", ComponentKind.GATEWAY, 3.0),
            Component("gateway-b", ComponentKind.GATEWAY, 3.0),
            Component("terminal", ComponentKind.TERMINAL, 3.0),
        ),
        (
            Client("client-a", 0.1, 3, 2.0, SecurityPolicy((QKD,))),
            Client("client-b", 0.2, 3, 2.0, SecurityPolicy((QKD,))),
            Client("client-c", 0.3, 3, 2.0, SecurityPolicy((PQC,))),
        ),
        (
            Route("route-a", "client-a", "satellite", "gateway-a", "terminal", 0.1, ("route-a-only",)),
            Route("route-b", "client-b", "satellite", "gateway-b", "terminal", 0.2),
            Route("route-c", "client-c", "satellite", "gateway-a", "terminal", 0.3),
        ),
    )


def make_bridge(clock) -> P5LabQkd:
    return P5LabQkd({"gateway-a": "provider-a", "gateway-b": "provider-b"}, ("provider-a", "provider-b"), clock=clock)


def test_p5_consumes_one_managed_key_pair_per_new_traffic_session():
    clock = lambda: 100.0
    bridge = make_bridge(clock)
    engine = LabEngine(make_topology(), qkd_exchange=bridge, clock=clock)
    initial_stock = bridge.available_keys("provider-a")
    assert initial_stock > 0
    assert engine.protect("route-a").key_source is QKD

    challenge = b"Synthetic P5-QKD session probe"
    receipt = engine.probe("route-a", challenge)
    assert receipt.outcome is ReceiverOutcome.ACCEPTED
    assert receipt.payload_digest == sha256(challenge).hexdigest()
    assert not any(hop.plaintext_canary_seen for hop in engine.observations())
    assert bridge.available_keys("provider-a") == initial_stock - 1
    assert engine.protect("route-a").session_id == receipt.session_id
    assert bridge.available_keys("provider-a") == initial_stock - 1
    assert engine.crypto_map().qkd_keys_available is None


def test_p5_provider_outage_retires_only_its_qkd_sessions_and_invalidates_old_plans():
    clock = lambda: 100.0
    bridge = make_bridge(clock)
    engine = LabEngine(make_topology(), qkd_exchange=bridge, clock=clock)
    assert engine.protect("route-a").key_source is QKD
    assert engine.protect("route-b").key_source is QKD
    assert engine.protect("route-c").key_source is PQC
    frame_a = engine.prepare_probe("route-a")
    frame_b = engine.prepare_probe("route-b")
    frame_c = engine.prepare_probe("route-c")
    old_plan = engine.create_plan((AllocationRequest("route-a"),))
    stock_b = bridge.available_keys("provider-b")

    bridge.disable("provider-a")
    event = engine.retire_qkd_routes(("route-a", "route-c", "route-a"), "provider-a")

    assert event.context.incident_epoch == 1
    assert event.incident == Incident(IncidentKind.QKD_LINK_DOWN, "provider-a")
    assert event.affected_route_ids == ("route-a", "route-c")
    assert not bridge.online("provider-a") and bridge.available_keys("provider-a") == 0
    assert bridge.online("provider-b") and bridge.available_keys("provider-b") == stock_b
    assert engine.execute(old_plan).allocations[0].reason is BlockReason.STALE_PLAN
    assert engine.protect("route-a").reason is BlockReason.QKD_KEY_UNAVAILABLE
    assert engine.deliver(frame_a).outcome is ReceiverOutcome.SESSION_MISMATCH
    assert engine.deliver(frame_b).outcome is ReceiverOutcome.ACCEPTED
    assert engine.deliver(frame_c).outcome is ReceiverOutcome.ACCEPTED


def test_p5_expiry_tracks_injected_monotonic_clock():
    current_time = [100.0]
    clock = lambda: current_time[0]
    bridge = make_bridge(clock)
    engine = LabEngine(make_topology(), qkd_exchange=bridge, clock=clock)
    assert engine.protect("route-a").key_source is QKD
    delayed = engine.prepare_probe("route-a")

    current_time[0] += 3600.0
    assert bridge.online("provider-a")
    assert bridge.available_keys("provider-a") == 0
    assert engine.deliver(delayed).outcome is ReceiverOutcome.SESSION_MISMATCH
    assert engine.protect("route-a").reason is BlockReason.QKD_KEY_UNAVAILABLE


def test_bridge_establishment_race_returns_a_typed_block_reason():
    class ExhaustedProvider:
        def is_available(self, _route: Route) -> bool:
            return True

        def establish(self, _route: Route, _context: bytes):
            raise QkdExchangeUnavailable("The key expired after the availability check")

    engine = LabEngine(make_topology(), qkd_exchange=ExhaustedProvider())
    result = engine.protect("route-a")
    assert result.reason is BlockReason.QKD_KEY_UNAVAILABLE
    assert result.session_id is None


def test_route_capacity_and_fractional_shared_capacity_both_apply():
    topology = make_topology()
    satellite, *other_components = topology.components
    route_a, route_b, route_c = topology.routes
    constrained = replace(
        topology, components=(replace(satellite, capacity_mbps=0.3), *other_components),
        routes=(replace(route_a, capacity_mbps=0.09), route_b, route_c),
    )
    assert LabEngine(constrained, qkd_keys=1).protect("route-a").reason is BlockReason.CAPACITY_EXCEEDED

    engine = LabEngine(replace(constrained, routes=topology.routes), qkd_keys=2)
    assert engine.protect("route-a").key_source is QKD
    assert engine.protect("route-b").key_source is QKD
    assert engine.protect("route-c").reason is BlockReason.CAPACITY_EXCEEDED


def test_route_domain_and_empty_policy_are_enforced_independently():
    topology = make_topology()
    a, b, c = topology.clients
    engine = LabEngine(replace(topology, clients=(a, b, replace(c, policy=SecurityPolicy(())))), qkd_keys=2)
    assert engine.protect("route-a").key_source is QKD
    assert engine.protect("route-b").key_source is QKD
    assert engine.protect("route-c").reason is BlockReason.POLICY_FORBIDS_SOURCE

    outage = engine.inject(Incident(IncidentKind.DOMAIN_DOWN, "route-a-only"))
    assert outage.affected_route_ids == ("route-a",)
    assert engine.protect("route-a").reason is BlockReason.ROUTE_UNAVAILABLE
    assert engine.probe("route-b").outcome is ReceiverOutcome.ACCEPTED


@pytest.mark.parametrize("capacity", (float("inf"), float("nan"), -0.1))
def test_route_capacity_must_be_finite_and_nonnegative(capacity):
    topology = make_topology()
    a, *others = topology.routes
    with pytest.raises(ValueError, match="Invalid route constraints"):
        LabEngine(replace(topology, routes=(replace(a, capacity_mbps=capacity), *others)))
