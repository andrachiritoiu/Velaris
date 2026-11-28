"""Pure: failure-domain analysis (SPOF, false redundancy)."""
from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations

from graph.builder import node_domains, validate_topology
from graph.constants import FindingType, RouteStatus, Severity
from graph.models import Finding, Route
from graph.routes import enumerate_routes
from graph.views import NetworkState


def min_hitting_sets(
    sets: Sequence[frozenset[str]], max_k: int = 3
) -> tuple[int, list[frozenset[str]]]:
    """Smallest k <= max_k with at least one hitting set; returns all of that size.

    Empty input -> (0, []). Nothing up to max_k -> (max_k + 1, []).
    """
    if not sets:
        return 0, []
    universe = sorted(frozenset().union(*sets))
    for k in range(1, max_k + 1):
        sols = [
            frozenset(c)
            for c in combinations(universe, k)
            if all(not s.isdisjoint(c) for s in sets)
        ]
        if sols:
            return k, sorted(sols, key=lambda f: tuple(sorted(f)))
    return max_k + 1, []


def _route_domains(s: NetworkState, r: Route) -> frozenset[str]:
    t = s.topology
    return (
        node_domains(t, r.gateway_id)
        | node_domains(t, r.satellite_id)
        | node_domains(t, r.terminal_id)
    )


def find_risks(s: NetworkState) -> list[Finding]:
    all_routes = enumerate_routes(s)
    issue_subjects = {i.subject for i in validate_topology(s.topology)}
    findings: list[Finding] = []

    for client in sorted(s.topology.clients, key=lambda c: c.id):
        cid = client.id
        mine = [r for r in all_routes if r.client_id == cid]
        nodes = {n for r in mine for n in (r.gateway_id, r.satellite_id, r.terminal_id)}
        active = sorted(
            (r for r in mine if r.status in (RouteStatus.UP, RouteStatus.DEGRADED)),
            key=lambda r: r.id,
        )
        route_ids = tuple(r.id for r in active)
        n = len(active)

        if nodes & issue_subjects:
            bad = ", ".join(sorted(nodes & issue_subjects))
            findings.append(Finding(
                route_id=None, finding=FindingType.DATA_GAP, severity=Severity.MEDIUM,
                client_id=cid, route_ids=route_ids, apparent_redundancy=n,
                message=f"{cid}: topology data issue on {bad}; redundancy not assessed",
            ))
            continue

        if n == 0:
            findings.append(Finding(
                route_id=None, finding=FindingType.NO_ROUTE, severity=Severity.CRITICAL,
                client_id=cid, route_ids=(), apparent_redundancy=0, effective_redundancy=0,
                message=f"{cid}: no usable route",
            ))
            continue

        k, cuts = min_hitting_sets([_route_domains(s, r) for r in active])
        if k >= 2:
            continue
        cut_domains = tuple(tuple(sorted(c)) for c in cuts)
        names = ", ".join(c[0] for c in cut_domains)
        if n == 1:
            ftype = FindingType.SINGLE_ROUTE
            msg = f"{cid}: only one usable route"
        elif any(d.startswith("NODE:") for c in cut_domains for d in c):
            ftype = FindingType.SPOF
            msg = f"{cid}: {n} routes share a single point of failure ({names})"
        else:
            ftype = FindingType.FALSE_REDUNDANCY
            msg = f"{cid}: {n} routes depend on shared domain {names}"
        findings.append(Finding(
            route_id=None, finding=ftype, severity=Severity.HIGH, client_id=cid,
            route_ids=route_ids, cut_domains=cut_domains,
            apparent_redundancy=n, effective_redundancy=k, message=msg,
        ))
    return findings
