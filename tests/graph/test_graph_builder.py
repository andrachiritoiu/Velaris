from __future__ import annotations

import pytest

from graph.builder import build_graph, node_domains, validate_topology
from graph.constants import NODE_DOMAIN_PREFIX, NodeKind
from graph.models import Link, Topology


def test_counts_and_kinds(topo: Topology) -> None:
    g = build_graph(topo)
    assert g.number_of_nodes() == 19
    assert g.number_of_edges() == 21
    kinds = [d["kind"] for _, d in g.nodes(data=True)]
    assert kinds.count(NodeKind.SATELLITE) == 3
    assert kinds.count(NodeKind.GATEWAY) == 3
    assert kinds.count(NodeKind.TERMINAL) == 8
    assert kinds.count(NodeKind.CLIENT) == 5


@pytest.mark.parametrize("node,cap", [("SAT-A", 60), ("SAT-B", 45), ("SAT-C", 30),
                                      ("GW-BUC", 40), ("GW-FRA", 80), ("GW-BTZ", 60)])
def test_capacity_attr(topo: Topology, node: str, cap: float) -> None:
    assert build_graph(topo).nodes[node]["capacity_mbps"] == cap


def test_edges_follow_links(topo: Topology) -> None:
    g = build_graph(topo)
    assert g.has_edge("GW-FRA", "SAT-A")
    assert not g.has_edge("SAT-A", "GW-FRA")
    assert g.has_edge("SAT-C", "T-MIL-2")
    assert g.has_edge("T-MIL-2", "CL-MIL")


def test_failure_domains_attr(topo: Topology) -> None:
    g = build_graph(topo)
    assert set(g.nodes["GW-FRA"]["failure_domains"]) == {"FD-POWER-DE", "FD-TIMING-SITE-LUX"}


@pytest.mark.parametrize("node,expected", [
    ("GW-BUC", {"FD-POWER-RO", "FD-TIMING-SITE-BUC", "NODE:GW-BUC"}),
    ("GW-FRA", {"FD-POWER-DE", "FD-TIMING-SITE-LUX", "NODE:GW-FRA"}),
    ("GW-BTZ", {"FD-POWER-LU", "FD-TIMING-SITE-LUX", "NODE:GW-BTZ"}),
    ("SAT-A", {"NODE:SAT-A"}),
    ("T-CI-1", {"NODE:T-CI-1"}),
])
def test_node_domains(topo: Topology, node: str, expected: set[str]) -> None:
    got = node_domains(topo, node)
    assert isinstance(got, frozenset)
    assert got == expected
    assert f"{NODE_DOMAIN_PREFIX}{node}" in got


def test_validate_clean(topo: Topology) -> None:
    assert validate_topology(topo) == []


def test_validate_gateway_without_domains(topo: Topology) -> None:
    gws = tuple(
        g.model_copy(update={"failure_domains": ()}) if g.id == "GW-FRA" else g for g in topo.gateways
    )
    issues = validate_topology(topo.model_copy(update={"gateways": gws}))
    assert issues
    assert any(i.subject == "GW-FRA" for i in issues)


def test_validate_dangling_link(topo: Topology) -> None:
    bad = Link.model_validate(
        {"id": "L:GW-FRA:SAT-X", "from": "GW-FRA", "to": "SAT-X", "type": "FEEDER"}
    )
    issues = validate_topology(topo.model_copy(update={"links": (*topo.links, bad)}))
    assert issues
    assert any("SAT-X" in i.subject or "SAT-X" in i.message for i in issues)


def test_validate_does_not_mutate(topo: Topology) -> None:
    before = topo.model_dump()
    validate_topology(topo)
    assert topo.model_dump() == before
