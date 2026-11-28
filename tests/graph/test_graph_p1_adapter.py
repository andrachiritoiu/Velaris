"""P1 contract adapter: round trip, P1 overrides, QKD providers, risks, hook."""
from __future__ import annotations

import asyncio
import copy
from pathlib import Path
from typing import Any

import pytest

from graph.constants import KeySource
from graph.incidents import initial_state
from graph.models import Topology
from graph.p1_adapter import (
    eligibility_for_p1, graph_risks_hook, incident_to_internal, risks_for_p1, state_from_p1,
    to_p1_topology,
)
from graph.routes import evaluate_routes

BOTH = frozenset(KeySource)


@pytest.fixture
def p1(topo: Topology) -> dict[str, Any]:
    return to_p1_topology(topo)


def _status(p1: dict[str, Any], kind: str, nid: str, status: str) -> dict[str, Any]:
    out = copy.deepcopy(p1)
    for x in out[kind]:
        if x["id"] == nid:
            x["status"] = status
    return out


def _ids(el: dict[str, Any]) -> list[str]:
    return sorted(e["route_id"] for e in el["eligible"])


def test_p1_shape(p1: dict[str, Any]) -> None:
    assert len(p1["routes"]) == 13
    assert [x["id"] for x in p1["security_policies"]] == ["POL-PQC-QKD", "POL-QKD-ONLY", "POL-QKD-PQC"]
    assert all(r["security_status"] == "UNVERIFIED" and r["key_source"] is None for r in p1["routes"])
    assert all(not d.startswith("NODE:") for r in p1["routes"] for d in r["failure_domains"])
    kp = {k["id"]: k["source"] for k in p1["key_providers"]}
    assert kp == {"QKD-GW-BTZ": "qkd_emulated", "QKD-GW-BUC": "qkd_emulated",
                  "QKD-GW-FRA": "qkd_emulated", "PQC-ML-KEM-768": "pqc"}
    assert {r["encryption"] for r in p1["routes"]} == {"plaintext", "unknown"}


def test_round_trip_s0(topo: Topology, p1: dict[str, Any]) -> None:
    state, route_map = state_from_p1(p1, topo)
    assert len(route_map) == 13
    assert all(k == v for k, v in route_map.items())
    assert evaluate_routes(state, BOTH) == evaluate_routes(initial_state(topo), BOTH)


def test_p1_marks_satellite_unavailable_is_s1(
    topo: Topology, p1: dict[str, Any], scenario: Any
) -> None:
    el = eligibility_for_p1(_status(p1, "satellites", "SAT-A", "unavailable"), topo)
    _, ev = scenario("S1")
    assert _ids(el) == sorted(e.route_id for e in ev.eligible)


def test_p1_gateway_quarantined_is_s2(topo: Topology, p1: dict[str, Any], scenario: Any) -> None:
    el = eligibility_for_p1(_status(p1, "gateways", "GW-BUC", "quarantined"), topo)
    _, ev = scenario("S2")
    assert _ids(el) == sorted(e.route_id for e in ev.eligible)
    assert any(r["reasons"] == ["NODE_QUARANTINED"] for r in el["rejected"])


def test_incidents_equal_status_overrides(topo: Topology, p1: dict[str, Any]) -> None:
    incs = [{"id": "I1", "type": "satellite_loss", "target_id": "SAT-A"},
            {"id": "I2", "type": "gateway_quarantined", "target_id": "GW-BUC"}]
    a = eligibility_for_p1(p1, topo, incidents=incs)
    b = eligibility_for_p1(
        _status(_status(p1, "satellites", "SAT-A", "unavailable"), "gateways", "GW-BUC", "quarantined"),
        topo)
    assert _ids(a) == _ids(b)
    assert incident_to_internal({"id": "I3", "type": "qkd_unavailable", "target_id": "X"}) is None


def test_qkd_provider_unavailable_is_per_link(topo: Topology, p1: dict[str, Any]) -> None:
    base = eligibility_for_p1(p1, topo)
    kp = [{"id": "QKD-GW-BUC", "source": "qkd_emulated", "status": "unavailable"},
          {"id": "PQC-ML-KEM-768", "source": "pqc", "status": "unavailable"}]
    el = eligibility_for_p1(p1, topo, key_providers=kp)
    assert el["unavailable_qkd_links"] == ["QKD-GW-BUC"]
    lost = set(_ids(base)) - set(_ids(el))
    assert lost and all(":GW-BUC:" in r for r in lost)
    assert all("KEY_SOURCE_UNAVAILABLE" in r["reasons"] for r in el["rejected"] if r["route_id"] in lost)
    via_incident = eligibility_for_p1(
        p1, topo, incidents=[{"id": "I", "type": "qkd_unavailable", "target_id": "QKD-GW-BUC"}])
    assert _ids(via_incident) == _ids(el)


def test_risks_golden_s0(topo: Topology, p1: dict[str, Any]) -> None:
    risks = {r["client_id"]: r for r in risks_for_p1(p1, topo, None)}
    gov = risks["CL-GOV"]
    assert gov["finding"] == "FALSE_REDUNDANCY" and gov["severity"] == "high"
    assert gov["route_ids"] == [
        "R:GW-BTZ:SAT-B:T-GOV-2", "R:GW-FRA:SAT-A:T-GOV-1", "R:GW-FRA:SAT-B:T-GOV-2"]
    assert risks["CL-CI"]["finding"] == "SPOF"
    assert risks["CL-COM"]["finding"] == "SINGLE_ROUTE"
    assert set(risks) == {"CL-CI", "CL-COM", "CL-GOV"}


def test_route_ids_are_mapped_to_p1_ids(topo: Topology, p1: dict[str, Any]) -> None:
    renamed = copy.deepcopy(p1)
    for r in renamed["routes"]:
        r["id"] = "CAND-" + r["id"][2:]
    _, route_map = state_from_p1(renamed, topo)
    assert route_map["R:GW-FRA:SAT-A:T-GOV-1"] == "CAND-GW-FRA:SAT-A:T-GOV-1"
    gov = next(r for r in risks_for_p1(renamed, topo, None) if r["client_id"] == "CL-GOV")
    assert all(i.startswith("CAND-") for i in gov["route_ids"])


def test_zero_route_client_is_reported(topo: Topology, p1: dict[str, Any]) -> None:
    p = copy.deepcopy(p1)
    p["routes"] = [r for r in p["routes"] if r["client_id"] != "CL-COM"]
    risks = {r["client_id"]: r for r in risks_for_p1(p, topo, None)}
    assert risks["CL-COM"]["finding"] == "NO_ROUTE"
    assert risks["CL-COM"]["route_ids"] == [] and risks["CL-COM"]["severity"] == "critical"


def test_unknown_p1_node_raises(topo: Topology, p1: dict[str, Any]) -> None:
    p = copy.deepcopy(p1)
    p["satellites"].append({"id": "SAT-X", "name": "x", "status": "available",
                            "failure_domains": [], "capacity_mbps": 10.0})
    with pytest.raises(ValueError, match="SAT-X"):
        state_from_p1(p, topo)


def test_unknown_p1_route_raises(topo: Topology, p1: dict[str, Any]) -> None:
    p = copy.deepcopy(p1)
    p["routes"][0] = {**p["routes"][0], "id": "R-BAD", "gateway_id": "GW-BUC",
                      "satellite_id": "SAT-A", "terminal_id": "T-GOV-1"}
    with pytest.raises(ValueError, match="R-BAD"):
        state_from_p1(p, topo)


def test_p1_overrides_capacity_and_policy(topo: Topology, p1: dict[str, Any]) -> None:
    p = copy.deepcopy(p1)
    p["satellites"][0]["capacity_mbps"] = 7.0
    p["clients"][0]["priority"] = 2
    state, _ = state_from_p1(p, topo)
    assert next(s for s in state.topology.satellites if s.id == p["satellites"][0]["id"]).capacity_mbps == 7.0
    assert next(c for c in state.topology.clients if c.id == p["clients"][0]["id"]).priority == 2


def test_validates_against_p1_models(p1: dict[str, Any]) -> None:
    mt = pytest.importorskip("models.topology")
    mt.Topology.model_validate(p1)
    mt.Topology.model_validate_json(Path("data/topology_demo.p1.json").read_text(encoding="utf-8"))


def test_hook_returns_topology_risk_models(p1: dict[str, Any]) -> None:
    mt = pytest.importorskip("models.topology")
    mo = pytest.importorskip("models.operations")
    hook = graph_risks_hook(galileo_dir=None)
    async def call() -> list[Any]:
        return await hook(mt.Topology.model_validate(p1))

    out = asyncio.run(call())
    assert all(isinstance(r, mo.TopologyRisk) for r in out)
    assert {r.client_id: r.finding for r in out}["CL-GOV"] == "FALSE_REDUNDANCY"
