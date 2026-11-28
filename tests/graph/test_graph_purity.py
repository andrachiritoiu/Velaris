from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

import pytest

from graph.builder import build_graph, node_domains, validate_topology
from graph.constants import DataLabel, IncidentType, KeySource, TimingStatus
from graph.dependencies import find_risks, min_hitting_sets
from graph.incidents import apply_incident, apply_timing_assessment, initial_state
from graph.models import Incident, Topology
from graph.routes import capacity_summary, enumerate_routes, evaluate_routes
from graph.views import NetworkState, RouteEvaluation, TimingAssessment

BOTH = frozenset({KeySource.QKD, KeySource.PQC})
INC = Incident(id="I1", type=IncidentType.SATELLITE_LOSS, target="SAT-A", label=DataLabel.SIMULATED)
TA = TimingAssessment(timing_site_id="TS-LUX", status=TimingStatus.DEGRADED, usable_svs=2,
                      reason="test", label=DataLabel.SIMULATED)

Sc = Callable[[str], tuple[NetworkState, RouteEvaluation]]
Fn = Callable[[Topology, NetworkState], Any]

CASES: list[tuple[str, Fn]] = [
    ("validate", lambda t, s: validate_topology(t)),
    ("build_graph", lambda t, s: sorted(build_graph(t).edges)),
    ("node_domains", lambda t, s: node_domains(t, "GW-FRA")),
    ("initial_state", lambda t, s: initial_state(t)),
    ("apply_incident", lambda t, s: apply_incident(s, INC)),
    ("apply_timing", lambda t, s: apply_timing_assessment(s, [TA])),
    ("enumerate", lambda t, s: enumerate_routes(s)),
    ("evaluate", lambda t, s: evaluate_routes(s, BOTH)),
    ("evaluate_incl", lambda t, s: evaluate_routes(s, BOTH, exclude_degraded=False)),
    ("capacity", lambda t, s: capacity_summary(s)),
    ("find_risks", lambda t, s: find_risks(s)),
]


@pytest.mark.parametrize("name,fn", CASES, ids=[n for n, _ in CASES])
def test_inputs_not_mutated_and_repeatable(topo: Topology, scenario: Sc, name: str, fn: Fn) -> None:
    s, _ = scenario("S1")
    t_before, s_before = copy.deepcopy(topo), copy.deepcopy(s)
    first = fn(topo, s)
    second = fn(topo, s)
    assert topo == t_before and topo.model_dump() == t_before.model_dump()
    assert s == s_before and s.model_dump() == s_before.model_dump()
    assert first == second


def test_hitting_sets_pure() -> None:
    sets = [frozenset({"a", "x"}), frozenset({"b", "x"})]
    before = copy.deepcopy(sets)
    assert min_hitting_sets(sets) == min_hitting_sets(sets)
    assert sets == before


def test_apply_returns_new_object(topo: Topology) -> None:
    s = initial_state(topo)
    assert apply_incident(s, INC) is not s
    assert initial_state(topo) == initial_state(topo)
