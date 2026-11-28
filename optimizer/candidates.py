"""Pre-filter: every (client, route, key source) option that is allowed, plus a reason for each route that is not."""

from __future__ import annotations

from dataclasses import dataclass

from models.topology import KeySource
from optimizer.problem import RecoveryProblem, RouteOption

LABEL = {KeySource.QKD_EMULATED: "QKD", KeySource.PQC: "PQC"}


@dataclass(frozen=True)
class Candidate:
    client_id: str
    route: RouteOption
    source: KeySource
    rank: int  # deterministic tie-break: lower is preferred


@dataclass(frozen=True)
class CandidateSet:
    candidates: tuple[Candidate, ...]
    route_reasons: dict[str, str]  # route_id -> why it can never be used


def _labels(sources) -> str:
    return "/".join(LABEL.get(s, str(s)) for s in sources) or "none"


def build_candidates(problem: RecoveryProblem) -> CandidateSet:
    candidates = []
    reasons = {}
    for index, route in enumerate(problem.routes):
        client = problem.clients.get(route.client_id)
        if client is None:
            reasons[route.id] = f"UNKNOWN_CLIENT: {route.client_id}"
            continue
        if route.blocked_reason:
            reasons[route.id] = route.blocked_reason
            continue
        if client.bandwidth > route.capacity:
            reasons[route.id] = f"ROUTE_CAPACITY: {route.capacity / 10:g} Mbps < {client.bandwidth / 10:g} Mbps demand"
            continue
        available = problem.sources_at(route.gateway_id)
        usable = [s for s in client.allowed_sources if s in available]
        if not usable:
            reasons[route.id] = (
                f"NO_ALLOWED_KEY_SOURCE: {client.id} allows {_labels(client.allowed_sources)}, "
                f"{route.gateway_id} offers {_labels(sorted(available))}"
            )
            continue
        for preference, source in enumerate(usable):
            candidates.append(Candidate(client.id, route, source, rank=index * 4 + preference))
    return CandidateSet(tuple(candidates), reasons)
