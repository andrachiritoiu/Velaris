"""Arithmetic and integrity checks for data/topology_demo.json (golden: Topology section)."""

import json
from pathlib import Path

from graph.constants import LinkType, Encryption
from graph.models import Topology

TOPOLOGY_PATH = Path(__file__).resolve().parents[2] / "data" / "topology_demo.json"


def _load() -> Topology:
    with TOPOLOGY_PATH.open(encoding="utf-8") as fh:
        return Topology.model_validate(json.load(fh))


def test_bandwidth_totals() -> None:
    topo = _load()
    assert sum(c.bandwidth_mbps for c in topo.clients) == 110
    assert sum(s.capacity_mbps for s in topo.satellites) == 135
    assert sum(g.capacity_mbps for g in topo.gateways) == 180


def test_node_counts() -> None:
    topo = _load()
    assert len(topo.satellites) == 3
    assert len(topo.gateways) == 3
    assert len(topo.terminals) == 8
    assert len(topo.clients) == 5
    assert len(topo.satellites) + len(topo.gateways) + len(topo.terminals) + len(topo.clients) == 19


def test_link_counts_by_type() -> None:
    topo = _load()
    assert len(topo.links) == 21
    by_type = {t: sum(1 for link in topo.links if link.type == t) for t in LinkType}
    assert by_type[LinkType.FEEDER] == 5
    assert by_type[LinkType.USER_BEAM] == 8
    assert by_type[LinkType.ACCESS] == 8


def test_only_buc_feeder_to_satc_is_unencrypted() -> None:
    topo = _load()
    unencrypted = [link for link in topo.links if link.encryption == Encryption.NONE]
    assert len(unencrypted) == 1
    assert (unencrypted[0].source, unencrypted[0].target) == ("GW-BUC", "SAT-C")


def test_link_endpoints_exist() -> None:
    topo = _load()
    node_ids = (
        {s.id for s in topo.satellites}
        | {g.id for g in topo.gateways}
        | {t.id for t in topo.terminals}
        | {c.id for c in topo.clients}
    )
    for link in topo.links:
        assert link.source in node_ids, link.id
        assert link.target in node_ids, link.id


def test_gateway_timing_site_domain_is_declared_by_gateway() -> None:
    topo = _load()
    sites = {ts.id: ts for ts in topo.timing_sites}
    for gw in topo.gateways:
        assert gw.timing_site_id is not None, gw.id
        assert gw.timing_site_id in sites, gw.id
        site = sites[gw.timing_site_id]
        assert site.failure_domain in gw.failure_domains, gw.id
