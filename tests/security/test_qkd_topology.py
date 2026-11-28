"""QKD topology adapter: links, client mapping, fail-closed parsing (EMULATED QKD)."""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path
from typing import Any

import pytest

from security.policies import SecurityPolicy
from security.qkd_topology import (
    QKD_SATELLITE_ID,
    build_manager_from_topology,
    client_qkd_link,
    clients_from_topology,
    load_topology,
    qkd_links_from_topology,
)


def _link(i: str, a: str, b: str, t: str) -> dict[str, str]:
    return {"id": i, "from": a, "to": b, "type": t}


TOPO: dict[str, Any] = {
    "version": 1,
    "gateways": [
        {"id": "GW-B", "qkd_link_id": "QKD-GW-B"},
        {"id": "GW-A", "qkd_link_id": "QKD-GW-A"},
        {"id": "GW-X"},  # no QKD
    ],
    "clients": [
        {"id": "C1", "name": "One", "priority": 5, "bandwidth_mbps": 10,
         "security_policy": {"allowed_key_sources": ["QKD"]}},
        {"id": "C2", "name": "Two", "priority": 2, "bandwidth_mbps": 5,
         "security_policy": {"allowed_key_sources": ["PQC", "QKD"]}},
    ],
    "terminals": [
        {"id": "T-2", "client_id": "C1"},
        {"id": "T-1", "client_id": "C1"},
        {"id": "T-3", "client_id": "C2"},
        {"id": "T-4", "client_id": "C3"},
    ],
    "links": [
        _link("f1", "GW-X", "S1", "FEEDER"),
        _link("f2", "GW-B", "S1", "FEEDER"),
        _link("f3", "GW-A", "S1", "FEEDER"),
        _link("f4", "GW-X", "S2", "FEEDER"),
        _link("u1", "S1", "T-1", "USER_BEAM"),
        _link("u2", "S2", "T-3", "USER_BEAM"),
        _link("u3", "S1", "T-2", "USER_BEAM"),
    ],
}


def test_links_sorted_with_endpoints_and_stable_seeds() -> None:
    links = qkd_links_from_topology(TOPO)
    assert [c.link_id for c in links] == ["QKD-GW-A", "QKD-GW-B"]
    assert [c.endpoint_a for c in links] == ["GW-A", "GW-B"]
    assert {c.endpoint_b for c in links} == {QKD_SATELLITE_ID} == {"QKD-SAT-LEO1"}
    expect = int.from_bytes(hashlib.sha256(b"QKD-GW-A").digest()[:4], "big")
    assert links[0].seed == expect
    assert [c.seed for c in qkd_links_from_topology(TOPO)] == [c.seed for c in links]
    assert links[0].seed != links[1].seed


def test_client_link_mapping() -> None:
    # C1: first terminal T-1 -> S1 -> feeders GW-A, GW-B, GW-X -> GW-A has a link.
    assert client_qkd_link(TOPO, "C1") == "QKD-GW-A"
    # C2: T-3 -> S2 -> only GW-X (no QKD link) -> no path.
    assert client_qkd_link(TOPO, "C2") is None
    # C3 has a terminal without a beam; unknown client has no terminal.
    assert client_qkd_link(TOPO, "C3") is None
    assert client_qkd_link(TOPO, "nobody") is None


def test_clients_from_topology_and_fail_closed() -> None:
    topo = copy.deepcopy(TOPO)
    topo["clients"] = topo["clients"][:1]
    (c,) = clients_from_topology(topo)
    assert (c.client_id, c.name, c.bandwidth_mbps, c.priority) == ("C1", "One", 10, 5)
    assert c.policy is SecurityPolicy.QKD_ONLY and c.link_id == "QKD-GW-A"
    with pytest.raises(ValueError):  # C2 has no QKD path
        clients_from_topology(TOPO)
    bad = copy.deepcopy(topo)
    bad["clients"][0]["security_policy"]["allowed_key_sources"] = ["QKD", "FOO"]
    with pytest.raises(ValueError):
        clients_from_topology(bad)
    bad["clients"][0]["security_policy"]["allowed_key_sources"] = []
    with pytest.raises(ValueError):
        clients_from_topology(bad)


def test_duplicate_link_id_and_missing_gateway_id() -> None:
    dup = copy.deepcopy(TOPO)
    dup["gateways"][1]["qkd_link_id"] = "QKD-GW-B"
    with pytest.raises(ValueError):
        qkd_links_from_topology(dup)
    noid = {"gateways": [{"qkd_link_id": "QKD-GW-Z"}]}
    with pytest.raises(ValueError):
        qkd_links_from_topology(noid)


def test_build_manager_registers_links_and_warms_up() -> None:
    km = build_manager_from_topology(TOPO)
    for lid in ("QKD-GW-A", "QKD-GW-B"):
        assert km.pool_stats(lid).available > 0
    cold = build_manager_from_topology(TOPO, warmup_rounds=0)
    assert cold.pool_stats("QKD-GW-A").available == 0


REAL = Path(__file__).resolve().parents[2] / "data" / "topology_demo.json"


def test_real_topology_demo_file() -> None:
    if not REAL.exists():
        pytest.skip("data/topology_demo.json not present")
    topo = load_topology(REAL)
    assert [c.link_id for c in qkd_links_from_topology(topo)] == [
        "QKD-GW-BTZ", "QKD-GW-BUC", "QKD-GW-FRA"]
    got = {c.client_id: (c.link_id, c.policy) for c in clients_from_topology(topo)}
    assert got == {
        "CL-MIL": ("QKD-GW-FRA", SecurityPolicy.QKD_ONLY),
        "CL-GOV": ("QKD-GW-FRA", SecurityPolicy.QKD_PREFERRED),
        "CL-EMS": ("QKD-GW-BTZ", SecurityPolicy.QKD_PREFERRED),
        "CL-CI": ("QKD-GW-BTZ", SecurityPolicy.PQC_ALLOWED),
        "CL-COM": ("QKD-GW-FRA", SecurityPolicy.PQC_ALLOWED),
    }
