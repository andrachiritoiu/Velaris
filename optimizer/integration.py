"""P1 adapter: Integrations.optimize(LabContext) -> RecoveryPlan.

Wire it in the app with:
    Integrations(optimize=make_optimize(key_status=<P5 key status callable>))
key_status is optional; when given, live QKD/PQC availability from P5 overrides the topology's
provider list, so draining QKD keys changes the plan without declaring a second incident.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

from models.operations import Allocation, RecoveryPlan, RejectedRoute
from models.topology import KeyProvider
from optimizer.baseline import greedy, naive
from optimizer.candidates import build_candidates
from optimizer.problem import SCALE, RecoveryProblem, Settings, build_problem
from optimizer.solution import Solution, explain
from optimizer.solver import solve

STRATEGIES: dict[str, Callable[[RecoveryProblem], Solution]] = {
    "optimizer": solve,
    "baseline_greedy": greedy,
    "baseline_naive": naive,
}


def to_recovery_plan(problem: RecoveryProblem, solution: Solution, run_id: str) -> RecoveryPlan:
    route_reasons, client_reasons = explain(problem, build_candidates(problem), solution)
    routes = {r.id: r for r in problem.routes}
    rejected = []
    for route_id, reason in sorted(route_reasons.items()):
        client = routes[route_id].client_id
        if client in client_reasons and not reason.startswith(("NO_", "SATELLITE_", "GATEWAY_")):
            reason = f"{reason} | client {client} not restored"
        rejected.append(RejectedRoute(route_id=route_id, reason=reason))
    allocations = [
        Allocation(
            client_id=a.client_id, route_id=a.route_id,
            bandwidth_mbps=problem.clients[a.client_id].bandwidth / SCALE, key_source=a.source,
        )
        for a in solution.assignments
    ]
    digest = hashlib.sha256(json.dumps(
        [solution.strategy, problem.topology_version, [a.key() for a in solution.assignments]],
    ).encode()).hexdigest()[:12]
    return RecoveryPlan(
        run_id=run_id, topology_version=problem.topology_version,
        plan_id=f"{solution.strategy}-{run_id[:8]}", version=digest,
        allocations=allocations, rejected_routes=rejected, created_at=datetime.now(timezone.utc),
    )


def make_optimize(
    key_status: Callable[[], Awaitable[list[KeyProvider]]] | None = None,
    *,
    strategy: str = "optimizer",
    settings: Settings = Settings(),
):
    run_strategy = STRATEGIES[strategy]

    async def optimize(context) -> RecoveryPlan:
        providers = None
        if key_status is not None:
            try:
                providers = await key_status()
            except Exception:  # live key status is optional; the topology's providers still apply
                providers = None
        previous = {a.client_id: a.route_id for a in context.plan.allocations} if context.plan else {}
        problem = build_problem(
            context.topology, [context.incident] if context.incident else [], providers,
            previous=previous, settings=settings,
        )
        return to_recovery_plan(problem, run_strategy(problem), context.run.run_id)

    return optimize
