"""Turn a P1 Topology plus incidents and key-provider state into a pure recovery problem.

The optimizer never receives key material: only provider ids and availability (plan §11).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from models.operations import Incident, IncidentType
from models.topology import KeyProvider, KeySource, ResourceStatus, Topology

SCALE = 10  # CP-SAT is integer-only: bandwidth is handled in tenths of a Mbps.
DOWN = {ResourceStatus.UNAVAILABLE, ResourceStatus.QUARANTINED}


class PriorityMode(StrEnum):
    STRICT = "strict"  # one client of priority p outranks any number of lower-priority clients
    WEIGHTED = "weighted"  # maximize the plain sum of restored priorities


@dataclass(frozen=True)
class ClientDemand:
    id: str
    priority: int
    bandwidth: int  # scaled
    rto_seconds: float
    allowed_sources: tuple[KeySource, ...]  # in preference order

    @property
    def preferred_source(self) -> KeySource | None:
        return self.allowed_sources[0] if self.allowed_sources else None


@dataclass(frozen=True)
class RouteOption:
    id: str
    client_id: str
    satellite_id: str
    gateway_id: str
    terminal_id: str
    capacity: int  # scaled
    blocked_reason: str | None  # set when infrastructure makes the route unusable


@dataclass(frozen=True)
class Settings:
    priority_mode: PriorityMode = PriorityMode.STRICT
    time_limit_s: float = 5.0
    seed: int = 7


@dataclass(frozen=True)
class RecoveryProblem:
    topology_version: str
    clients: dict[str, ClientDemand]
    routes: tuple[RouteOption, ...]
    satellite_capacity: dict[str, int]  # surviving satellites only
    gateway_capacity: dict[str, int]  # surviving gateways only
    qkd_available: dict[str, bool]  # gateway_id -> QKD keys deliverable at that gateway
    pqc_available: bool
    previous: dict[str, str] = field(default_factory=dict)  # client_id -> route_id of the last plan
    settings: Settings = Settings()

    def sources_at(self, gateway_id: str) -> set[KeySource]:
        sources = set()
        if self.qkd_available.get(gateway_id, False):
            sources.add(KeySource.QKD_EMULATED)
        if self.pqc_available:
            sources.add(KeySource.PQC)
        return sources


def scaled(mbps: float) -> int:
    return int(round(mbps * SCALE))


def _qkd_provider_for(gateway_id: str, providers: dict[str, KeyProvider]) -> KeyProvider | None:
    """P1's contract does not link gateways to key providers; the demo names them QKD-<gateway_id>.
    Falls back to the only QKD provider when there is exactly one."""
    if f"QKD-{gateway_id}" in providers:
        return providers[f"QKD-{gateway_id}"]
    qkd = [p for p in providers.values() if p.source == KeySource.QKD_EMULATED]
    return qkd[0] if len(qkd) == 1 else None


def build_problem(
    topology: Topology,
    incidents: Iterable[Incident] = (),
    key_providers: Iterable[KeyProvider] | None = None,
    *,
    previous: dict[str, str] | None = None,
    settings: Settings = Settings(),
) -> RecoveryProblem:
    """key_providers: live status from P5 (GET /api/keys/status); overrides the topology's providers by id."""
    incidents = list(incidents)
    lost_sats = {i.target_id for i in incidents if i.type == IncidentType.SATELLITE_LOSS}
    quarantined = {i.target_id for i in incidents if i.type == IncidentType.GATEWAY_QUARANTINED}
    qkd_down = {i.target_id for i in incidents if i.type == IncidentType.QKD_UNAVAILABLE}
    down_domains = {d.id for d in topology.failure_domains if d.status in DOWN}

    providers = {p.id: p for p in topology.key_providers}
    for live in key_providers or ():
        providers[live.id] = live

    sat_reason = {}
    for s in topology.satellites:
        if s.id in lost_sats:
            sat_reason[s.id] = f"SATELLITE_LOST: {s.id}"
        elif s.status in DOWN:
            sat_reason[s.id] = f"SATELLITE_{s.status.value.upper()}: {s.id}"
    gw_reason = {}
    for g in topology.gateways:
        if g.id in quarantined:
            gw_reason[g.id] = f"GATEWAY_QUARANTINED: {g.id}"
        elif g.status in DOWN:
            gw_reason[g.id] = f"GATEWAY_{g.status.value.upper()}: {g.id}"
    term_reason = {t.id: f"TERMINAL_{t.status.value.upper()}: {t.id}" for t in topology.terminals if t.status in DOWN}

    routes = []
    for r in sorted(topology.routes, key=lambda r: r.id):
        lost = sorted(set(r.failure_domains) & down_domains)
        reason = (
            sat_reason.get(r.satellite_id) or gw_reason.get(r.gateway_id) or term_reason.get(r.terminal_id)
            or (f"FAILURE_DOMAIN_DOWN: {', '.join(lost)}" if lost else None)
            or (f"ROUTE_{r.status.value.upper()}: {r.id}" if r.status in DOWN else None)
        )
        routes.append(RouteOption(
            id=r.id, client_id=r.client_id, satellite_id=r.satellite_id, gateway_id=r.gateway_id,
            terminal_id=r.terminal_id, capacity=scaled(r.capacity_mbps), blocked_reason=reason,
        ))

    qkd_available = {}
    for g in topology.gateways:
        provider = _qkd_provider_for(g.id, providers)
        qkd_available[g.id] = (
            provider is not None and provider.id not in qkd_down and provider.status not in DOWN
        )
    pqc = [p for p in providers.values() if p.source == KeySource.PQC]
    # PQC is software; with no provider listed it is assumed available.
    pqc_available = not pqc or any(p.status not in DOWN for p in pqc)

    return RecoveryProblem(
        topology_version=topology.topology_version,
        clients={c.id: ClientDemand(
            id=c.id, priority=c.priority, bandwidth=scaled(c.bandwidth_mbps), rto_seconds=c.rto_seconds,
            allowed_sources=tuple(c.security_policy.allowed_key_sources),
        ) for c in topology.clients},
        routes=tuple(routes),
        satellite_capacity={s.id: scaled(s.capacity_mbps) for s in topology.satellites if s.id not in sat_reason},
        gateway_capacity={g.id: scaled(g.capacity_mbps) for g in topology.gateways if g.id not in gw_reason},
        qkd_available=qkd_available,
        pqc_available=pqc_available,
        previous=dict(previous or {}),
        settings=settings,
    )
