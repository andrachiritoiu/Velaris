"""Pure: topology validation and NetworkX graph construction."""
from __future__ import annotations

from collections import Counter

import networkx as nx

from graph.constants import NODE_DOMAIN_PREFIX, NodeKind
from graph.models import Topology
from graph.views import DataIssue


def _nodes(t: Topology) -> list[tuple[str, NodeKind, float | None, tuple[str, ...]]]:
    out: list[tuple[str, NodeKind, float | None, tuple[str, ...]]] = []
    out += [(x.id, NodeKind.SATELLITE, x.capacity_mbps, x.failure_domains) for x in t.satellites]
    out += [(x.id, NodeKind.GATEWAY, x.capacity_mbps, x.failure_domains) for x in t.gateways]
    out += [(x.id, NodeKind.TERMINAL, None, x.failure_domains) for x in t.terminals]
    out += [(x.id, NodeKind.CLIENT, x.bandwidth_mbps, ()) for x in t.clients]
    return out


def validate_topology(t: Topology) -> list[DataIssue]:
    issues: list[DataIssue] = []
    ids = [n[0] for n in _nodes(t)]
    for nid, cnt in sorted(Counter(ids).items()):
        if cnt > 1:
            issues.append(DataIssue(code="DUPLICATE_ID", subject=nid,
                                    message=f"node id {nid} used {cnt} times"))
    for lid, cnt in sorted(Counter(link.id for link in t.links).items()):
        if cnt > 1:
            issues.append(DataIssue(code="DUPLICATE_ID", subject=lid,
                                    message=f"link id {lid} used {cnt} times"))
    known = set(ids)
    for link in t.links:
        for end in (link.source, link.target):
            if end not in known:
                issues.append(DataIssue(
                    code="DANGLING_REF", subject=link.id,
                    message=f"link {link.id} references unknown node {end}"))
    clients = {c.id for c in t.clients}
    for term in t.terminals:
        if term.client_id not in clients:
            issues.append(DataIssue(
                code="DANGLING_REF", subject=term.id,
                message=f"terminal {term.id} references unknown client {term.client_id}"))
    sites = {s.id for s in t.timing_sites}
    for gw in t.gateways:
        if gw.timing_site_id is not None and gw.timing_site_id not in sites:
            issues.append(DataIssue(
                code="DANGLING_REF", subject=gw.id,
                message=f"gateway {gw.id} references unknown timing site {gw.timing_site_id}"))
        if not gw.failure_domains:
            issues.append(DataIssue(
                code="MISSING_FAILURE_DOMAINS", subject=gw.id,
                message=f"gateway {gw.id} declares no failure domains"))
    domains = {d.id for d in t.failure_domains}
    for nid, _k, _c, fds in _nodes(t):
        for fd in fds:
            if fd not in domains:
                issues.append(DataIssue(
                    code="UNKNOWN_DOMAIN", subject=nid,
                    message=f"{nid} declares unknown failure domain {fd}"))
    for site in t.timing_sites:
        if site.failure_domain not in domains:
            issues.append(DataIssue(
                code="UNKNOWN_DOMAIN", subject=site.id,
                message=f"timing site {site.id} declares unknown failure domain "
                        f"{site.failure_domain}"))
    return issues


def build_graph(t: Topology) -> nx.DiGraph:
    g: nx.DiGraph = nx.DiGraph()
    for nid, kind, cap, fds in _nodes(t):
        g.add_node(nid, kind=kind, capacity_mbps=cap, failure_domains=tuple(fds))
    for link in t.links:
        g.add_edge(link.source, link.target, id=link.id, type=link.type,
                   encryption=link.encryption)
    return g


def node_domains(t: Topology, node_id: str) -> frozenset[str]:
    declared: tuple[str, ...] = ()
    for nid, _k, _c, fds in _nodes(t):
        if nid == node_id:
            declared = fds
            break
    return frozenset(declared) | {f"{NODE_DOMAIN_PREFIX}{node_id}"}
