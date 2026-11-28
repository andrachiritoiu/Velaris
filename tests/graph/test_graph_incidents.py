from __future__ import annotations

from collections.abc import Callable

import pytest

from graph.constants import DataLabel, IncidentType, KeySource, NodeStatus
from graph.incidents import apply_incident, initial_state
from graph.models import Incident, Topology
from graph.routes import evaluate_routes
from graph.views import NetworkState, RouteEvaluation

BOTH = frozenset({KeySource.QKD, KeySource.PQC})


def inc(n: int, typ: IncidentType, target: str) -> Incident:
    return Incident(id=f"INC-{n}", type=typ, target=target, label=DataLabel.SIMULATED)


def test_initial_state(topo: Topology) -> None:
    s = initial_state(topo)
    assert s.version == topo.version == 1
    assert s.events == ()
    assert s.lost_domains == frozenset()
    assert len(s.node_status) == 3 + 3 + 8 + 5
    assert set(s.node_status.values()) == {NodeStatus.UP}


@pytest.mark.parametrize("typ,target,node,status", [
    (IncidentType.SATELLITE_LOSS, "SAT-A", "SAT-A", NodeStatus.DOWN),
    (IncidentType.GATEWAY_COMPROMISED, "GW-BUC", "GW-BUC", NodeStatus.QUARANTINED),
    (IncidentType.TIMING_DEGRADED, "TS-LUX", "GW-FRA", NodeStatus.DEGRADED),
    (IncidentType.TIMING_DEGRADED, "TS-LUX", "GW-BTZ", NodeStatus.DEGRADED),
    (IncidentType.TIMING_DEGRADED, "TS-LUX", "GW-BUC", NodeStatus.UP),
])
def test_incident_effect(topo: Topology, typ: IncidentType, target: str, node: str,
                         status: NodeStatus) -> None:
    s0 = initial_state(topo)
    s1 = apply_incident(s0, inc(1, typ, target))
    assert s1.node_status[node] == status
    assert s0.node_status[node] == NodeStatus.UP  # input untouched


def test_domain_loss(topo: Topology) -> None:
    s = apply_incident(initial_state(topo), inc(1, IncidentType.FAILURE_DOMAIN_LOSS, "FD-POWER-DE"))
    assert "FD-POWER-DE" in s.lost_domains


def test_version_and_events(topo: Topology) -> None:
    s0 = initial_state(topo)
    i1 = inc(1, IncidentType.SATELLITE_LOSS, "SAT-A")
    i2 = inc(2, IncidentType.GATEWAY_COMPROMISED, "GW-BUC")
    s1 = apply_incident(s0, i1)
    s2 = apply_incident(s1, i2)
    assert (s0.version, s1.version, s2.version) == (1, 2, 3)
    assert s1.events == (i1,)
    assert s2.events == (i1, i2)
    assert s0.events == ()


def test_s1_s2_commute(topo: Topology) -> None:
    i1 = inc(1, IncidentType.SATELLITE_LOSS, "SAT-A")
    i2 = inc(2, IncidentType.GATEWAY_COMPROMISED, "GW-BUC")
    a = apply_incident(apply_incident(initial_state(topo), i1), i2)
    b = apply_incident(apply_incident(initial_state(topo), i2), i1)
    assert a.node_status == b.node_status
    assert a.lost_domains == b.lost_domains
    assert a.version == b.version
    assert evaluate_routes(a, BOTH) == evaluate_routes(b, BOTH)


def test_node_restored(scenario: Callable[[str], tuple[NetworkState, RouteEvaluation]]) -> None:
    s1, ev1 = scenario("S1")
    assert len(ev1.eligible) == 10
    s = apply_incident(s1, inc(9, IncidentType.NODE_RESTORED, "SAT-A"))
    assert s.node_status["SAT-A"] == NodeStatus.UP
    assert s.version == s1.version + 1
    ev = evaluate_routes(s, BOTH)
    assert len(ev.eligible) == 13
    assert "SAT-A" in {e.satellite_id for e in ev.eligible}
