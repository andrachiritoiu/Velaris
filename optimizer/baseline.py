"""Baselines the optimizer is benchmarked against (same problem, same rules for reporting).

- greedy: what a careful operator does by hand. Highest priority first, first route that fits,
  first allowed key source. Never breaks security policy, but packs capacity badly.
- naive: static failover that ignores key policy. Takes the first surviving route and any key
  source on offer, so a QKD-only client can silently land on PQC (counted as a policy violation).
"""

from __future__ import annotations

from collections import defaultdict

from optimizer.candidates import build_candidates
from optimizer.problem import RecoveryProblem
from optimizer.solution import Assignment, Solution


def _order(problem: RecoveryProblem):
    return sorted(problem.clients.values(), key=lambda c: (-c.priority, -c.bandwidth, c.id))


def greedy(problem: RecoveryProblem) -> Solution:
    options = defaultdict(list)
    for candidate in build_candidates(problem).candidates:
        options[candidate.client_id].append(candidate)
    sat_left = dict(problem.satellite_capacity)
    gw_left = dict(problem.gateway_capacity)
    chosen = []
    for client in _order(problem):
        for candidate in sorted(options[client.id], key=lambda c: c.rank):
            route = candidate.route
            if sat_left[route.satellite_id] >= client.bandwidth and gw_left[route.gateway_id] >= client.bandwidth:
                sat_left[route.satellite_id] -= client.bandwidth
                gw_left[route.gateway_id] -= client.bandwidth
                chosen.append(Assignment(client.id, route.id, candidate.source))
                break
    return Solution("baseline_greedy", chosen)


def naive(problem: RecoveryProblem) -> Solution:
    sat_left = dict(problem.satellite_capacity)
    gw_left = dict(problem.gateway_capacity)
    chosen = []
    for client in _order(problem):
        for route in problem.routes:
            if route.client_id != client.id or route.blocked_reason or client.bandwidth > route.capacity:
                continue
            offered = problem.sources_at(route.gateway_id)
            if not offered:
                continue
            source = client.preferred_source if client.preferred_source in offered else sorted(offered)[0]
            if sat_left[route.satellite_id] >= client.bandwidth and gw_left[route.gateway_id] >= client.bandwidth:
                sat_left[route.satellite_id] -= client.bandwidth
                gw_left[route.gateway_id] -= client.bandwidth
                chosen.append(Assignment(client.id, route.id, source))
                break
    return Solution("baseline_naive", chosen)
