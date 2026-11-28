"""Solution type, metrics and explanations shared by every strategy."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from models.topology import KeySource
from optimizer.candidates import LABEL, CandidateSet
from optimizer.problem import RecoveryProblem, SCALE


@dataclass(frozen=True)
class Assignment:
    client_id: str
    route_id: str
    source: KeySource

    def key(self) -> tuple[str, str, str]:
        return (self.client_id, self.route_id, self.source.value)


@dataclass
class Solution:
    strategy: str
    assignments: list[Assignment]
    solver_status: str = "HEURISTIC"
    solve_ms: float = 0.0
    notes: list[str] = field(default_factory=list)

    def by_client(self) -> dict[str, Assignment]:
        return {a.client_id: a for a in self.assignments}


@dataclass(frozen=True)
class Metrics:
    strategy: str
    clients_restored: int
    clients_total: int
    restored_priority: int
    restored_mbps: float
    demanded_mbps: float
    policy_violations: int
    solver_status: str
    solve_ms: float

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def usage(problem: RecoveryProblem, solution: Solution) -> tuple[dict[str, int], dict[str, int]]:
    routes = {r.id: r for r in problem.routes}
    sats: dict[str, int] = defaultdict(int)
    gws: dict[str, int] = defaultdict(int)
    for a in solution.assignments:
        route = routes[a.route_id]
        bandwidth = problem.clients[a.client_id].bandwidth
        sats[route.satellite_id] += bandwidth
        gws[route.gateway_id] += bandwidth
    return dict(sats), dict(gws)


def violations(problem: RecoveryProblem, solution: Solution) -> list[str]:
    """Checks every hard rule; the optimizer and greedy must always return an empty list."""
    routes = {r.id: r for r in problem.routes}
    out = []
    seen = set()
    for a in solution.assignments:
        client = problem.clients[a.client_id]
        route = routes[a.route_id]
        if a.client_id in seen:
            out.append(f"{a.client_id}: more than one route")
        seen.add(a.client_id)
        if route.client_id != a.client_id:
            out.append(f"{a.client_id}: route {route.id} belongs to {route.client_id}")
        if route.blocked_reason:
            out.append(f"{a.client_id}: uses blocked route ({route.blocked_reason})")
        if a.source not in client.allowed_sources:
            out.append(f"{a.client_id}: key source {LABEL[a.source]} not allowed by policy")
        if a.source not in problem.sources_at(route.gateway_id):
            out.append(f"{a.client_id}: {LABEL[a.source]} keys unavailable at {route.gateway_id}")
        if client.bandwidth > route.capacity:
            out.append(f"{a.client_id}: exceeds route capacity on {route.id}")
    sats, gws = usage(problem, solution)
    for sid, used in sats.items():
        if used > problem.satellite_capacity.get(sid, 0):
            out.append(f"{sid}: capacity exceeded")
    for gid, used in gws.items():
        if used > problem.gateway_capacity.get(gid, 0):
            out.append(f"{gid}: capacity exceeded")
    return out


def metrics(problem: RecoveryProblem, solution: Solution) -> Metrics:
    restored = [problem.clients[a.client_id] for a in solution.assignments]
    policy = sum(1 for a in solution.assignments if a.source not in problem.clients[a.client_id].allowed_sources)
    return Metrics(
        strategy=solution.strategy,
        clients_restored=len(restored),
        clients_total=len(problem.clients),
        restored_priority=sum(c.priority for c in restored),
        restored_mbps=sum(c.bandwidth for c in restored) / SCALE,
        demanded_mbps=sum(c.bandwidth for c in problem.clients.values()) / SCALE,
        policy_violations=policy,
        solver_status=solution.solver_status,
        solve_ms=round(solution.solve_ms, 2),
    )


def explain(problem: RecoveryProblem, candidates: CandidateSet, solution: Solution) -> tuple[dict[str, str], dict[str, str]]:
    """Returns (route_id -> reason for every route not used, client_id -> reason for every client not restored)."""
    chosen = solution.by_client()
    sats, gws = usage(problem, solution)
    left_sat = {s: cap - sats.get(s, 0) for s, cap in problem.satellite_capacity.items()}
    left_gw = {g: cap - gws.get(g, 0) for g, cap in problem.gateway_capacity.items()}
    usable_routes = {c.route.id for c in candidates.candidates}

    route_reasons = {}
    for route in problem.routes:
        if any(a.route_id == route.id for a in solution.assignments):
            continue
        if route.id in candidates.route_reasons:
            route_reasons[route.id] = candidates.route_reasons[route.id]
        elif route.client_id in chosen:
            route_reasons[route.id] = f"NOT_SELECTED: {route.client_id} restored via {chosen[route.client_id].route_id}"
        else:
            bandwidth = problem.clients[route.client_id].bandwidth
            short = [
                f"{rid} has {left / SCALE:g} Mbps left"
                for rid, left in ((route.satellite_id, left_sat.get(route.satellite_id, 0)),
                                  (route.gateway_id, left_gw.get(route.gateway_id, 0)))
                if left < bandwidth
            ]
            route_reasons[route.id] = (
                f"CAPACITY_TAKEN_BY_HIGHER_PRIORITY: {'; '.join(short)}" if short
                else "NOT_SELECTED: capacity reserved for a better overall allocation"
            )

    client_reasons = {}
    for client in problem.clients.values():
        if client.id in chosen:
            continue
        own = [r for r in problem.routes if r.client_id == client.id]
        if not own:
            client_reasons[client.id] = "NO_ROUTE: no route in the topology"
        elif not any(r.id in usable_routes for r in own):
            distinct = sorted({candidates.route_reasons[r.id].split(":")[0] for r in own})
            first = candidates.route_reasons[own[0].id]
            client_reasons[client.id] = f"NO_ELIGIBLE_ROUTE ({', '.join(distinct)}): {first}"
        else:
            client_reasons[client.id] = (
                f"DISPLACED_BY_HIGHER_PRIORITY: {route_reasons[next(r.id for r in own if r.id in usable_routes)]}"
            )
    return route_reasons, client_reasons
