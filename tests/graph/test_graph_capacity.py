from __future__ import annotations

from collections.abc import Callable

import pytest

from graph.routes import capacity_summary
from graph.views import NetworkState, RouteEvaluation

Sc = Callable[[str], tuple[NetworkState, RouteEvaluation]]
Oracle = Callable[[NetworkState, RouteEvaluation], tuple[float, list[dict[str, str]]]]

# name -> (sum sat, sum gw, maxflow)
GOLD = {
    "S0": (135, 180, 135),
    "S1": (75, 180, 75),
    "S2": (135, 140, 135),
    "S3": (135, 180, 135),
    "S4": (75, 140, 75),
}


@pytest.mark.parametrize("name", list(GOLD))
def test_capacity(scenario: Sc, name: str) -> None:
    s, _ = scenario(name)
    c = capacity_summary(s)
    assert (c.satellites_up_mbps, c.gateways_up_mbps, c.max_deliverable_mbps) == GOLD[name]
    assert c.max_deliverable_mbps == c.satellites_up_mbps  # gateways never silently cap


def test_capacity_maps_s0(scenario: Sc) -> None:
    s, _ = scenario("S0")
    c = capacity_summary(s)
    assert c.satellite_capacity == {"SAT-A": 60, "SAT-B": 45, "SAT-C": 30}
    assert c.gateway_capacity == {"GW-BUC": 40, "GW-FRA": 80, "GW-BTZ": 60}


def test_capacity_maps_exclude_unusable(scenario: Sc) -> None:
    s, _ = scenario("S4")
    c = capacity_summary(s)
    assert "SAT-A" not in c.satellite_capacity
    assert "GW-BUC" not in c.gateway_capacity


def test_s5_excluding_degraded(scenario: Sc) -> None:
    # Sigma-sat = satellites UP with at least one usable feeder gateway (lead decision).
    s, _ = scenario("S5")
    c = capacity_summary(s, exclude_degraded=True)
    assert c.satellites_up_mbps == 30
    assert c.gateways_up_mbps == 40
    assert c.max_deliverable_mbps == 30


def test_s5_including_degraded(scenario: Sc) -> None:
    s, _ = scenario("S5")
    c = capacity_summary(s, exclude_degraded=False)
    assert c.gateways_up_mbps == 180
    assert c.max_deliverable_mbps == 135


def test_feasibility_s0(scenario: Sc, oracle: Oracle) -> None:
    s, ev = scenario("S0")
    best, sols = oracle(s, ev)
    assert best == 110
    assert all(set(sol) == {"CL-MIL", "CL-GOV", "CL-EMS", "CL-CI", "CL-COM"} for sol in sols)


def test_feasibility_s4(scenario: Sc, oracle: Oracle) -> None:
    s, ev = scenario("S4")
    best, sols = oracle(s, ev)
    assert best == 75
    assert sols
    for sol in sols:
        assert set(sol) == {"CL-EMS", "CL-GOV", "CL-CI"}
        assert sol["CL-EMS"] == "R:GW-BTZ:SAT-C:T-EMS-1"
        gov_gw, ci_gw = sol["CL-GOV"].split(":")[1], sol["CL-CI"].split(":")[1]
        assert not (gov_gw == "GW-BTZ" and ci_gw == "GW-BTZ")
