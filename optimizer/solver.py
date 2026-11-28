"""Two-phase lexicographic CP-SAT model.

Phase 1 maximizes restored priority. Phase 2 keeps that optimum fixed and minimizes, in order of
weight: moving clients away from their previous route, using PQC for a client that prefers QKD,
and finally a deterministic tie-break so the same input always yields the same plan.
If the solver fails, the greedy plan is returned with solver_status SOLVER_FALLBACK.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Iterable, Mapping

from ortools.sat.python import cp_model

from optimizer.baseline import greedy
from optimizer.candidates import Candidate, build_candidates
from optimizer.problem import PriorityMode, RecoveryProblem
from optimizer.solution import Assignment, Solution

OK = (cp_model.OPTIMAL, cp_model.FEASIBLE)


def priority_weights(problem: RecoveryProblem) -> dict[str, int]:
    if problem.settings.priority_mode == PriorityMode.WEIGHTED:
        return {cid: c.priority for cid, c in problem.clients.items()}
    # Strict tiers: a tier's weight exceeds the total weight of every client in all lower tiers.
    tiers = sorted({c.priority for c in problem.clients.values()})
    weight, below = {}, 0
    for tier in tiers:
        weight[tier] = below + 1
        below += weight[tier] * sum(1 for c in problem.clients.values() if c.priority == tier)
    return {cid: weight[c.priority] for cid, c in problem.clients.items()}


def _solver(problem: RecoveryProblem) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = problem.settings.time_limit_s
    solver.parameters.num_workers = 1  # deterministic: repeatable demo (P8 DoD)
    solver.parameters.random_seed = problem.settings.seed
    return solver


def solve(
    problem: RecoveryProblem,
    *,
    candidates: tuple[Candidate, ...] | None = None,
    extra_limits: Iterable[tuple[Mapping[Candidate, int], int]] = (),
    fixed: tuple[Candidate, ...] = (),
    allow_fallback: bool = True,
) -> Solution:
    """Solve with optional caller-measured eligibility, shared limits, and fixed assignments."""
    started = time.perf_counter()
    limits = tuple(extra_limits)
    customized = candidates is not None or bool(limits) or bool(fixed)
    if candidates is None:
        candidates = build_candidates(problem).candidates
    if not candidates:
        if fixed:
            raise ValueError("A fixed assignment must be present in the candidate set")
        return Solution("optimizer", [], "OPTIMAL", (time.perf_counter() - started) * 1000)

    model = cp_model.CpModel()
    x = {c: model.new_bool_var(f"x_{i}") for i, c in enumerate(candidates)}
    per_client = defaultdict(list)
    per_sat = defaultdict(list)
    per_gw = defaultdict(list)
    for c, var in x.items():
        bandwidth = problem.clients[c.client_id].bandwidth
        per_client[c.client_id].append(var)
        per_sat[c.route.satellite_id].append((bandwidth, var))
        per_gw[c.route.gateway_id].append((bandwidth, var))

    for variables in per_client.values():
        model.add_at_most_one(variables)
    for sid, terms in per_sat.items():
        model.add(sum(b * v for b, v in terms) <= problem.satellite_capacity[sid])
    for gid, terms in per_gw.items():
        model.add(sum(b * v for b, v in terms) <= problem.gateway_capacity[gid])

    for terms, maximum in limits:
        model.add(sum(weight * x[candidate] for candidate, weight in terms.items()) <= maximum)
    for candidate in fixed:
        model.add(x[candidate] == 1)

    weights = priority_weights(problem)
    restored = sum(weights[c.client_id] * v for c, v in x.items())

    model.maximize(restored)
    solver = _solver(problem)
    status = solver.solve(model)
    if status not in OK:
        if customized or not allow_fallback:
            # The stock greedy strategy cannot enforce caller-supplied constraints.
            return Solution("optimizer", [], solver.status_name(status), (time.perf_counter() - started) * 1000)
        fallback = greedy(problem)
        fallback.strategy, fallback.solver_status = "optimizer", "SOLVER_FALLBACK"
        fallback.solve_ms = (time.perf_counter() - started) * 1000
        return fallback
    best = round(solver.objective_value)
    phase1 = [c for c, v in x.items() if solver.value(v)]
    phase1_status = status

    # Phase 2: same restored priority, then stability > key preference > deterministic tie-break.
    model.add(restored == best)
    max_rank = max(c.rank for c in candidates) + 1
    preference_weight = max_rank * len(candidates) + 1
    churn_weight = preference_weight * (len(candidates) + 1)
    terms = []
    for c, v in x.items():
        client = problem.clients[c.client_id]
        cost = c.rank
        if c.source != client.preferred_source:
            cost += preference_weight
        previous = problem.previous.get(c.client_id)
        if previous is not None and previous != c.route.id:
            cost += churn_weight
        terms.append(cost * v)
    model.minimize(sum(terms))
    secondary_status = solver.solve(model)
    if secondary_status in OK:
        picked, status = [c for c, v in x.items() if solver.value(v)], secondary_status
    else:  # keep the phase-1 answer rather than failing
        picked, status = phase1, phase1_status
    if customized and (phase1_status != cp_model.OPTIMAL or secondary_status != cp_model.OPTIMAL):
        status = cp_model.FEASIBLE

    assignments = [Assignment(c.client_id, c.route.id, c.source) for c in picked]
    assignments.sort(key=lambda a: a.client_id)
    return Solution(
        "optimizer", assignments, solver.status_name(status), (time.perf_counter() - started) * 1000,
    )
