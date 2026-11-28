"""Shared fixtures for the P2 graph golden suites (spec: .claude/p2-golden.md)."""
from __future__ import annotations

import itertools
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from graph.constants import DataLabel, IncidentType, KeySource
from graph.incidents import apply_incident, initial_state
from graph.loader import load_topology
from graph.models import Incident, Topology
from graph.routes import capacity_summary, evaluate_routes
from graph.views import NetworkState, RouteEvaluation

QKD, PQC = KeySource.QKD, KeySource.PQC
BOTH = frozenset({QKD, PQC})

# name -> (incidents as (type, target), available key sources, exclude_degraded)
SCENARIO_DEFS: dict[str, tuple[tuple[tuple[IncidentType, str], ...], frozenset[KeySource], bool]] = {
    "S0": ((), BOTH, True),
    "S1": (((IncidentType.SATELLITE_LOSS, "SAT-A"),), BOTH, True),
    "S2": (((IncidentType.GATEWAY_COMPROMISED, "GW-BUC"),), BOTH, True),
    "S3": ((), frozenset({PQC}), True),
    "S4": (
        ((IncidentType.SATELLITE_LOSS, "SAT-A"), (IncidentType.GATEWAY_COMPROMISED, "GW-BUC")),
        frozenset({PQC}),
        True,
    ),
    "S5": (((IncidentType.TIMING_DEGRADED, "TS-LUX"),), BOTH, True),
}


def short_to_full(short: str) -> str:
    """'FRA-B-GOV2' -> 'R:GW-FRA:SAT-B:T-GOV-2'."""
    gw, sat, term = short.split("-")
    m = re.fullmatch(r"([A-Z]+)(\d)", term)
    assert m, short
    return f"R:GW-{gw}:SAT-{sat}:T-{m.group(1)}-{m.group(2)}"


def short_ids(*shorts: str) -> list[str]:
    return sorted(short_to_full(s) for s in shorts)


@pytest.fixture(scope="session")
def topo() -> Topology:
    return load_topology(Path("data/topology_demo.json"))


def build_state(topo: Topology, incidents: tuple[tuple[IncidentType, str], ...]) -> NetworkState:
    s = initial_state(topo)
    for n, (typ, target) in enumerate(incidents, start=1):
        s = apply_incident(
            s, Incident(id=f"INC-{n}", type=typ, target=target, label=DataLabel.SIMULATED)
        )
    return s


@pytest.fixture
def scenario(topo: Topology) -> Callable[[str], tuple[NetworkState, RouteEvaluation]]:
    def _scenario(name: str) -> tuple[NetworkState, RouteEvaluation]:
        incidents, available, excl = SCENARIO_DEFS[name]
        s = build_state(topo, incidents)
        return s, evaluate_routes(s, available, excl)

    return _scenario


@pytest.fixture
def short() -> Callable[..., list[str]]:
    return short_ids


def best_assignments(
    s: NetworkState, ev: RouteEvaluation, exclude_degraded: bool = True
) -> tuple[float, list[dict[str, str]]]:
    """Brute-force oracle: <=1 eligible route per client, satellite and gateway capacity limits.

    Returns (max total served Mbps, every assignment client_id -> route_id achieving it).
    """
    cap = capacity_summary(s, exclude_degraded)
    demand = {c.id: c.bandwidth_mbps for c in s.topology.clients}
    by_client: dict[str, list[tuple[str, str, str]]] = {c: [] for c in demand}
    for r in ev.eligible:
        by_client[r.client_id].append((r.route_id, r.satellite_id, r.gateway_id))
    clients = sorted(demand)
    best = -1.0
    out: list[dict[str, str]] = []
    options: list[list[tuple[str, str, str] | None]] = [[None, *by_client[c]] for c in clients]
    for combo in itertools.product(*options):
        sat_load: dict[str, float] = {}
        gw_load: dict[str, float] = {}
        total = 0.0
        chosen: dict[str, str] = {}
        for c, pick in zip(clients, combo):
            if pick is None:
                continue
            rid, sat, gw = pick
            sat_load[sat] = sat_load.get(sat, 0.0) + demand[c]
            gw_load[gw] = gw_load.get(gw, 0.0) + demand[c]
            total += demand[c]
            chosen[c] = rid
        if any(v > cap.satellite_capacity.get(k, 0.0) for k, v in sat_load.items()):
            continue
        if any(v > cap.gateway_capacity.get(k, 0.0) for k, v in gw_load.items()):
            continue
        if total > best:
            best, out = total, [chosen]
        elif total == best:
            out.append(chosen)
    return best, out


@pytest.fixture
def oracle() -> Callable[[NetworkState, RouteEvaluation], tuple[float, list[dict[str, str]]]]:
    return best_assignments
