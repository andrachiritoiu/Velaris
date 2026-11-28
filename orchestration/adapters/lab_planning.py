"""Topology, a deterministic recovery baseline, and report projection for P6."""

from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache
import json
from math import isfinite
from pathlib import Path

from graph.constants import FindingType, NODE_DOMAIN_PREFIX, RouteStatus
from graph.dependencies import min_hitting_sets
from graph.loader import load_topology
from graph.models import Topology as GraphTopology
from graph.p1_adapter import DEFAULT_SIDECAR_PATH, eligibility_for_p1, risks_for_p1, state_from_p1
from graph.routes import enumerate_routes
from graph.views import NetworkState
from models.operations import (
    Allocation, IncidentType, RecoveryPlan, RejectedRoute, Report, Restoration, RunStatus,
    TestVerdict, TopologyRisk,
)
from models.topology import (
    Client, Domain, EncryptionType, Gateway, KeyProvider, KeySource, ResourceStatus, Route,
    Satellite, SecurityPolicy, Terminal, Topology,
)
from orchestration.integrations import LabContext
from space.pipeline import DEFAULT_GALILEO_DIR


_DOWN = {ResourceStatus.UNAVAILABLE, ResourceStatus.QUARANTINED}
_BASELINE_VERSION = "baseline-v1"
OPTIMIZER_VERSION_PREFIX = "p3-cp-sat-v1:"
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_GALILEO_DIR = _PROJECT_ROOT / DEFAULT_GALILEO_DIR


@lru_cache(maxsize=1)
def _load_p2_sidecar() -> GraphTopology | None:
    path = _PROJECT_ROOT / DEFAULT_SIDECAR_PATH
    return load_topology(path) if path.is_file() else None


def _matching_graph(topology: Topology) -> tuple[GraphTopology, NetworkState, dict[str, str]] | None:
    sidecar = _load_p2_sidecar()
    if sidecar is None:
        return None
    try:
        state, route_map = state_from_p1(topology, sidecar)
    except ValueError:
        # P1 can accept fictional topologies beyond the supplied P2 fixture.
        return None
    imported_owners = {route.id: route.client_id for route in topology.routes}
    mapped_owners = {
        route_map[route.id]: route.client_id for route in enumerate_routes(state) if route.id in route_map
    }
    if mapped_owners != imported_owners:
        return None
    return sidecar, state, route_map


def demo_topology() -> Topology:
    """Provide a two-client fixture with separate primary and backup paths."""
    available = ResourceStatus.AVAILABLE
    qkd = KeySource.QKD_EMULATED
    pqc = KeySource.PQC
    flexible = SecurityPolicy(
        id="qkd-preferred", encryption_required=True, authentication_required=True,
        allowed_key_sources=[qkd, pqc],
    )
    strict = SecurityPolicy(
        id="qkd-only", encryption_required=True, authentication_required=True,
        allowed_key_sources=[qkd],
    )
    satellites = [
        Satellite(id=f"sat-{lane}", name=f"{lane.title()} satellite", status=available, capacity_mbps=60)
        for lane in ("primary", "backup")
    ]
    gateways = [
        Gateway(id=f"gw-{lane}", name=f"{lane.title()} gateway", status=available,
                capacity_mbps=60, failure_domains=[f"ground-{lane}"])
        for lane in ("primary", "backup")
    ]
    clients = [
        Client(id="emergency", priority=5, bandwidth_mbps=30, rto_seconds=2, security_policy=flexible),
        Client(id="command", priority=5, bandwidth_mbps=20, rto_seconds=2, security_policy=strict),
    ]
    terminals = [
        Terminal(id="terminal-emergency-primary", name="Emergency primary terminal", status=available),
        Terminal(id="terminal-emergency-backup", name="Emergency backup terminal", status=available),
        Terminal(id="terminal-command", name="Command terminal", status=available),
    ]
    routes = [
        Route(
            id=f"{client.id}-{lane}", satellite_id=f"sat-{lane}", gateway_id=f"gw-{lane}",
            terminal_id=f"terminal-{client.id}-{lane}" if client.id == "emergency" else "terminal-command",
            client_id=client.id, capacity_mbps=60, status=available,
            encryption=EncryptionType.PLAINTEXT if lane == "primary" else EncryptionType.UNKNOWN,
            failure_domains=[f"ground-{lane}"],
        )
        for client in clients for lane in ("primary", "backup")
    ]
    return Topology(
        topology_version="p6-integrated-demo-v1", satellites=satellites, gateways=gateways,
        terminals=terminals, clients=clients, routes=routes,
        failure_domains=[Domain(id=f"ground-{lane}", status=available) for lane in ("primary", "backup")],
        key_providers=[
            KeyProvider(id="qkd:gw-primary", source=qkd, status=available),
            KeyProvider(id="pqc:lab", source=pqc, status=available),
        ],
        security_policies=[flexible, strict],
    )


def _physical_paths(topology: Topology) -> dict[str, frozenset[str]]:
    """Map usable imported route IDs to explicit and inferred failure domains."""
    satellites = {item.id: item for item in topology.satellites}
    gateways = {item.id: item for item in topology.gateways}
    terminals = {item.id: item for item in topology.terminals}
    down_domains = {item.id for item in topology.failure_domains if item.status in _DOWN}
    paths = {}
    for route in topology.routes:
        nodes = (satellites[route.satellite_id], gateways[route.gateway_id], terminals[route.terminal_id])
        domains = set(route.failure_domains).union(*(node.failure_domains for node in nodes))
        if route.status in _DOWN or any(node.status in _DOWN for node in nodes) or domains & down_domains:
            continue
        paths[route.id] = frozenset(
            {f"domain:{domain}" for domain in domains}
            | {f"{kind}:{node.id}" for kind, node in zip(("satellite", "gateway", "terminal"), nodes, strict=True)}
        )
    return paths


async def graph_risks(topology: Topology) -> list[TopologyRisk]:
    """Apply the P2 shared-cut check to P1's explicit imported routes."""
    paths = _physical_paths(topology)
    matched = _matching_graph(topology)
    if matched is not None:
        sidecar, state, route_map = matched
        active_routes = [route for route in enumerate_routes(state) if route.status in (RouteStatus.UP, RouteStatus.DEGRADED)]
        mapped_paths = {
            route_map[route.id]: frozenset(
                {f"satellite:{route.satellite_id}", f"gateway:{route.gateway_id}", f"terminal:{route.terminal_id}"}
                | {f"domain:{domain}" for domain in route.failure_domains if not domain.startswith(NODE_DOMAIN_PREFIX)}
            )
            for route in active_routes if route.id in route_map
        }
        # Only use native risk results if they cover exactly the imported active paths.
        if len(mapped_paths) == len(active_routes) and mapped_paths == paths:
            return [TopologyRisk.model_validate(row) for row in risks_for_p1(topology, sidecar, _GALILEO_DIR)]

    risks = []
    for client in sorted(topology.clients, key=lambda item: item.id):
        routes = sorted(route.id for route in topology.routes if route.client_id == client.id and route.id in paths)
        if not routes:
            risks.append(TopologyRisk(client_id=client.id, route_ids=[], finding=FindingType.NO_ROUTE.value, severity="critical",
                                      message="No physically usable imported route."))
        elif len(routes) == 1:
            risks.append(TopologyRisk(client_id=client.id, route_ids=routes, finding=FindingType.SINGLE_ROUTE.value, severity="high",
                                      message="Only one physically usable imported route."))
        else:
            cut_size, cuts = min_hitting_sets([paths[route] for route in routes], max_k=1)
            if cut_size == 1:
                dependencies = sorted(next(iter(cut)) for cut in cuts)
                finding = FindingType.FALSE_REDUNDANCY if all(
                    item.startswith("domain:") for item in dependencies
                ) else FindingType.SPOF
                risks.append(TopologyRisk(
                    client_id=client.id, route_ids=routes, finding=finding.value, severity="high",
                    message=f"All imported routes share {', '.join(dependencies)}.",
                ))
    return risks


def terminal_capacities(topology: Topology) -> dict[str, float]:
    """Match the lab engine's derived capacity for a shared terminal."""
    capacities = {item.id: 0.0 for item in topology.terminals}
    for route in topology.routes:
        capacities[route.terminal_id] = max(capacities[route.terminal_id], route.capacity_mbps)
    return capacities


def resolve_route_sources(
    context: LabContext, eligible_sources: Mapping[str, tuple[KeySource, ...]],
) -> tuple[dict[str, frozenset[KeySource]], dict[str, str]]:
    """Apply P2 path and timing restrictions to P6's measured route sources."""
    topology = context.topology
    paths = _physical_paths(topology)
    incident = context.incident
    graph_sources = graph_rejections = None
    matched = _matching_graph(topology)
    if matched is not None:
        sidecar, _, _ = matched
        evaluation = eligibility_for_p1(
            topology, sidecar, incidents=(incident,) if incident else (), galileo_dir=_GALILEO_DIR,
        )
        graph_sources = {row["route_id"]: frozenset(map(KeySource, row["key_sources"])) for row in evaluation["eligible"]}
        graph_rejections = {row["route_id"]: ", ".join(row["reasons"]) for row in evaluation["rejected"]}

    available = {}
    rejected = {}
    for route in topology.routes:
        incident_blocks_route = incident is not None and (
            (incident.type == IncidentType.SATELLITE_LOSS and route.satellite_id == incident.target_id)
            or (incident.type == IncidentType.GATEWAY_QUARANTINED and route.gateway_id == incident.target_id)
        )
        if route.id not in paths or incident_blocks_route:
            rejected[route.id] = "ROUTE_UNAVAILABLE"
        elif graph_rejections is not None and route.id in graph_rejections:
            rejected[route.id] = graph_rejections[route.id]
        else:
            sources = frozenset(eligible_sources.get(route.id, ()))
            available[route.id] = sources if graph_sources is None else sources & graph_sources.get(route.id, frozenset())
    return available, rejected


def plan_recovery(
    context: LabContext,
    eligible_sources: Mapping[str, tuple[KeySource, ...]],
    qkd_budgets: Mapping[str, int],
    *,
    preferred_routes: Mapping[str, str] | None = None,
    retained_routes: Mapping[str, str] | None = None,
) -> RecoveryPlan:
    """Reserve retained routes, then allocate full demands by priority and RTO."""
    topology = context.topology
    satellite_left = {item.id: Decimal(str(item.capacity_mbps)) for item in topology.satellites}
    gateway_left = {item.id: Decimal(str(item.capacity_mbps)) for item in topology.gateways}
    terminal_left = {key: Decimal(str(capacity)) for key, capacity in terminal_capacities(topology).items()}
    route_capacity = {route.id: Decimal(str(route.capacity_mbps)) for route in topology.routes}
    keys_left = dict(qkd_budgets)
    allocations = []
    rejections = {}
    retained = retained_routes or {}
    route_sources, physical_rejections = resolve_route_sources(context, eligible_sources)
    routes_by_client: dict[str, list[Route]] = {client.id: [] for client in topology.clients}
    for route in topology.routes:
        routes_by_client[route.client_id].append(route)
    clients = sorted(topology.clients, key=lambda item: (
        item.id not in retained, -item.priority, item.rto_seconds, item.id,
    ))
    for client in clients:
        demand = Decimal(str(client.bandwidth_mbps))
        allowed = client.security_policy.allowed_key_sources
        retained_id = retained.get(client.id)
        candidates = []
        for route in routes_by_client[client.id]:
            if retained_id is not None and route.id != retained_id:
                rejections[route.id] = "ALTERNATE_NOT_SELECTED"
                continue
            if route.id in physical_rejections:
                rejections[route.id] = physical_rejections[route.id]
                continue
            if demand > min(route_capacity[route.id], satellite_left[route.satellite_id],
                            gateway_left[route.gateway_id], terminal_left[route.terminal_id]):
                rejections[route.id] = "CAPACITY_EXCEEDED"
                continue
            available = route_sources[route.id]
            source = next((item for item in allowed if item in available and (
                item != KeySource.QKD_EMULATED or keys_left.get(route.gateway_id, 0) > 0
            )), None)
            if source is None:
                qkd_unavailable = allowed == [KeySource.QKD_EMULATED] or (
                    KeySource.QKD_EMULATED in allowed and KeySource.QKD_EMULATED in available
                )
                rejections[route.id] = "QKD_KEY_UNAVAILABLE" if qkd_unavailable else "KEY_SOURCE_UNAVAILABLE"
                continue
            candidates.append((allowed.index(source), route.id, route, source))

        if not candidates:
            continue
        preferred_id = preferred_routes.get(client.id) if preferred_routes is not None else None
        _, _, route, source = min(candidates, key=lambda item: (item[1] != preferred_id, *item[:2]))
        satellite_left[route.satellite_id] -= demand
        gateway_left[route.gateway_id] -= demand
        terminal_left[route.terminal_id] -= demand
        if source == KeySource.QKD_EMULATED:
            keys_left[route.gateway_id] -= 1
        allocations.append(Allocation(client_id=client.id, route_id=route.id,
                                      bandwidth_mbps=client.bandwidth_mbps, key_source=source))
        rejections.update({candidate_id: "ALTERNATE_NOT_SELECTED" for _, candidate_id, _, _ in candidates
                           if candidate_id != route.id})

    return RecoveryPlan(
        **context.run.model_dump(), plan_id=context.operation_id, version=_BASELINE_VERSION,
        allocations=allocations, created_at=datetime.now(timezone.utc),
        rejected_routes=[RejectedRoute(route_id=key, reason=value) for key, value in sorted(rejections.items())],
    )


def _client_notes(context: LabContext, passed_tests: set[str], confirmed: Mapping[str, float]) -> list[str]:
    """Explain every client without a restoration time, so a blank value is not read as success."""
    plan = context.plan
    if plan is None:
        return []
    owners = {route.id: route.client_id for route in context.topology.routes}
    notes = []
    for client in sorted(context.topology.clients, key=lambda item: item.id):
        if client.id in confirmed:
            continue
        planned = [item.route_id for item in plan.allocations if item.client_id == client.id]
        verified = [route_id for route_id in planned if f"recovery:{route_id}" in passed_tests]
        if verified:
            note = f"delivery verified after the incident on {', '.join(verified)}; no restoration time recorded."
        elif planned:
            note = "no verified delivery after the incident; treat as not restored."
        else:
            reasons = "; ".join(
                f"{item.route_id} {item.reason}" for item in plan.rejected_routes if owners.get(item.route_id) == client.id
            )
            note = "not restored; the recovery plan assigns it no route."
            if reasons:
                note += f" Rejected routes: {reasons}."
        notes.append(f"Client {client.id}: {note}")
    return notes


def make_report(context: LabContext, restore_times: Mapping[str, float]) -> Report:
    """Project persisted observations and evidence-backed recovery durations."""
    results = list(context.results)
    successful_recovery_tests = {
        result.test_name for result in results
        if (result.verdict == TestVerdict.PASS and result.evidence_ref
            and result.expected is True and result.observed is True)
    }
    plan, receipt = context.plan, context.receipt
    confirmed = {}
    if (plan is not None and receipt is not None and receipt.status == RunStatus.COMPLETED
            and (receipt.plan_id, receipt.plan_version) == (plan.plan_id, plan.version)):
        for allocation in plan.allocations:
            duration = restore_times.get(allocation.client_id)
            if (f"recovery:{allocation.route_id}" in successful_recovery_tests
                    and duration is not None and isfinite(duration) and duration >= 0):
                confirmed[allocation.client_id] = duration
    restorations = []
    for client in sorted(context.topology.clients, key=lambda item: item.id):
        duration = confirmed.get(client.id)
        restorations.append(Restoration(
            client_id=client.id, rto_seconds=client.rto_seconds, observed_restore_seconds=duration,
            sla_met=duration <= client.rto_seconds if duration is not None else None,
        ))
    reporting_notes = json.loads((_PROJECT_ROOT / "reports/disclaimers.json").read_text(encoding="utf-8"))
    strategy = (
        "Recovery uses the P3 CP-SAT optimizer with live P6 constraints."
        if plan is not None and plan.version.startswith(OPTIMIZER_VERSION_PREFIX)
        else "Recovery uses the deterministic priority baseline."
    )
    limitations = [
        *reporting_notes["disclaimers"],
        strategy,
        "Durations measure in-process fictional lab probes. QKD key material is emulated.",
        "Cost estimates require the separate P8 pricing model.",
        "A restoration time runs from the incident to the first verified delivery after it, "
        "so in the step-by-step workflow it includes operator waiting time.",
        *_client_notes(context, successful_recovery_tests, confirmed),
    ]
    if _matching_graph(context.topology) is None:
        limitations.append("Galileo timing assessment requires a matching P2 sidecar.")
    return Report(
        **context.run.model_dump(), generated_at=datetime.now(timezone.utc), results=results,
        restorations=restorations, estimated_cost=None,
        evidence_refs=list(dict.fromkeys(result.evidence_ref for result in results if result.evidence_ref)),
        limitations=limitations,
    )
