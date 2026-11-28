"""Bind P3's CP-SAT solver to the P6 lab's actual feasibility snapshot."""

from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime, timezone
from fractions import Fraction
from math import lcm

from models.operations import Allocation, RecoveryPlan, RejectedRoute
from models.topology import KeySource, Route, Topology
from optimizer.candidates import Candidate
from optimizer.problem import ClientDemand, RecoveryProblem, RouteOption
from optimizer.solver import solve
from orchestration.adapters.lab_planning import OPTIMIZER_VERSION_PREFIX, resolve_route_sources, terminal_capacities
from orchestration.integrations import LabContext, DependencyUnavailable


_QKD = KeySource.QKD_EMULATED
_CP_SAT_LIMIT = (1 << 62) - 1
Resource = tuple[str, str]


def _resources(route: Route) -> tuple[Resource, ...]:
    return (
        ("satellite", route.satellite_id), ("gateway", route.gateway_id), ("terminal", route.terminal_id),
    )


def _scaled_capacities(topology: Topology, scale: int, total_demand: int) -> dict[Resource, int]:
    capacities = {
        **{("satellite", item.id): item.capacity_mbps for item in topology.satellites},
        **{("gateway", item.id): item.capacity_mbps for item in topology.gateways},
        **{("terminal", item): cap for item, cap in terminal_capacities(topology).items()},
    }
    # Demands are exact multiples of 1/scale, so flooring the capacity removes no feasible sum.
    return {item: min(total_demand, int(Fraction(str(capacity)) * scale)) for item, capacity in capacities.items()}


def plan_optimized_recovery(
    context: LabContext,
    eligible_sources: Mapping[str, tuple[KeySource, ...]],
    qkd_keys_by_provider: Mapping[str, int],
    qkd_provider_by_gateway: Mapping[str, str],
    *,
    retained_routes: Mapping[str, str] | None = None,
) -> RecoveryPlan:
    """Optimize using fresh provider stock and hard-fixed existing sessions.

    Among equivalent priority, stability, and key-preference outcomes, shorter
    client RTOs take precedence over the deterministic route-ID tie-break.
    """
    topology = context.topology
    retained = dict(retained_routes or {})
    clients = {client.id: client for client in topology.clients}
    rto_ranks = {rto: index for index, rto in enumerate(sorted({client.rto_seconds for client in topology.clients}))}
    route_rank_stride = len(clients) * len(topology.routes) * len(KeySource) + 1
    exact_demands = {client.id: Fraction(str(client.bandwidth_mbps)) for client in topology.clients}
    scale = lcm(*(value.denominator for value in exact_demands.values()))
    demands = {client_id: int(value * scale) for client_id, value in exact_demands.items()}
    total_demand = sum(demands.values())
    if total_demand > _CP_SAT_LIMIT:
        raise DependencyUnavailable("Exact lab capacity values exceed CP-SAT's integer range")

    capacities = _scaled_capacities(topology, scale, total_demand)
    sources, rejections = resolve_route_sources(context, eligible_sources)
    routes = {route.id: route for route in topology.routes}
    candidates: list[Candidate] = []
    fixed: list[Candidate] = []
    options: list[RouteOption] = []
    terminal_terms: dict[str, dict[Candidate, int]] = defaultdict(dict)
    key_terms: dict[str, dict[Candidate, int]] = defaultdict(dict)
    candidates_by_route: dict[str, list[Candidate]] = defaultdict(list)
    for route_index, route in enumerate(sorted(topology.routes, key=lambda item: item.id)):
        if route.id in rejections:
            continue
        retained_id = retained.get(route.client_id)
        if retained_id is not None and route.id != retained_id:
            rejections[route.id] = "ALTERNATE_NOT_SELECTED"
            continue
        demand = demands[route.client_id]
        route_limit = int(Fraction(str(route.capacity_mbps)) * scale)
        if demand > min(route_limit, *(capacities[item] for item in _resources(route))):
            rejections[route.id] = "CAPACITY_EXCEEDED"
            continue

        allowed = tuple(dict.fromkeys(clients[route.client_id].security_policy.allowed_key_sources))
        allowed_here = sources[route.id].intersection(allowed)
        provider = qkd_provider_by_gateway.get(route.gateway_id, "")
        if retained_id is None and qkd_keys_by_provider.get(provider, 0) <= 0:
            allowed_here -= {_QKD}
        if not allowed_here:
            rejections[route.id] = (
                "QKD_KEY_UNAVAILABLE" if allowed == (_QKD,) or _QKD in sources[route.id] and _QKD in allowed
                else "KEY_SOURCE_UNAVAILABLE"
            )
            continue
        if retained_id is not None and len(allowed_here) != 1:
            raise DependencyUnavailable("A retained lab route needs exactly one active source")

        option = RouteOption(
            route.id, route.client_id, route.satellite_id, route.gateway_id, route.terminal_id,
            min(route_limit, total_demand), None,
        )
        options.append(option)
        for rank, source in enumerate(allowed):
            if source not in allowed_here:
                continue
            rto_rank = rto_ranks[clients[route.client_id].rto_seconds]
            candidate = Candidate(
                route.client_id, option, source,
                rto_rank * route_rank_stride + route_index * len(KeySource) + rank,
            )
            candidates.append(candidate)
            candidates_by_route[route.id].append(candidate)
            terminal_terms[route.terminal_id][candidate] = demand
            if retained_id is not None:
                fixed.append(candidate)
            elif source is _QKD:
                key_terms[provider][candidate] = 1

    if {candidate.client_id: candidate.route.id for candidate in fixed} != retained:
        raise DependencyUnavailable("A retained session conflicts with the lab planning snapshot")

    limits = [
        (terms, capacities["terminal", terminal]) for terminal, terms in terminal_terms.items()
    ] + [
        (terms, min(len(terms), qkd_keys_by_provider[provider])) for provider, terms in key_terms.items()
    ]
    problem = RecoveryProblem(
        topology_version=topology.topology_version,
        clients={client.id: ClientDemand(
            client.id, client.priority, demands[client.id], client.rto_seconds,
            tuple(client.security_policy.allowed_key_sources),
        ) for client in topology.clients},
        routes=tuple(options),
        satellite_capacity={item.id: capacities["satellite", item.id] for item in topology.satellites},
        gateway_capacity={item.id: capacities["gateway", item.id] for item in topology.gateways},
        qkd_available={}, pqc_available=False, previous=retained,
    )
    solution = solve(
        problem, candidates=tuple(candidates), extra_limits=limits, fixed=tuple(fixed), allow_fallback=False,
    )
    if solution.solver_status not in {"OPTIMAL", "FEASIBLE"}:
        raise DependencyUnavailable("P3 did not return an executable constrained lab plan")

    selected = {assignment.client_id: assignment for assignment in solution.assignments}
    if any(client_id not in selected or selected[client_id].route_id != route_id for client_id, route_id in retained.items()):
        raise DependencyUnavailable("P3 did not preserve all retained lab sessions")
    remaining_capacity = dict(capacities)
    remaining_keys = dict(qkd_keys_by_provider)
    allocations = []
    for assignment in sorted(solution.assignments, key=lambda item: (item.client_id not in retained, item.client_id)):
        route = routes[assignment.route_id]
        for resource in _resources(route):
            remaining_capacity[resource] -= demands[route.client_id]
        if assignment.source is _QKD and assignment.client_id not in retained:
            provider = qkd_provider_by_gateway[route.gateway_id]
            remaining_keys[provider] -= 1
        allocations.append(Allocation(
            client_id=assignment.client_id, route_id=route.id, key_source=assignment.source,
            bandwidth_mbps=clients[assignment.client_id].bandwidth_mbps,
        ))

    for route in topology.routes:
        if route.id in rejections:
            continue
        chosen = selected.get(route.client_id)
        if chosen is not None:
            if chosen.route_id != route.id:
                rejections[route.id] = "ALTERNATE_NOT_SELECTED"
        elif demands[route.client_id] > min(remaining_capacity[item] for item in _resources(route)):
            rejections[route.id] = "CAPACITY_EXCEEDED"
        elif all(item.source is _QKD for item in candidates_by_route[route.id]) and remaining_keys.get(
            qkd_provider_by_gateway.get(route.gateway_id, ""), 0,
        ) == 0:
            rejections[route.id] = "QKD_KEY_UNAVAILABLE"
        else:
            rejections[route.id] = "NOT_SELECTED_BY_OPTIMIZER"

    return RecoveryPlan(
        **context.run.model_dump(), plan_id=context.operation_id,
        version=f"{OPTIMIZER_VERSION_PREFIX}{solution.solver_status.lower()}",
        allocations=allocations, created_at=datetime.now(timezone.utc),
        rejected_routes=[RejectedRoute(route_id=item, reason=reason) for item, reason in sorted(rejections.items())],
    )
