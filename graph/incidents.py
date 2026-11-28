"""Pure: incident application. Every function returns a NEW NetworkState."""
from __future__ import annotations

from collections.abc import Sequence

from graph.constants import IncidentType, NodeStatus, TimingStatus
from graph.models import Incident, Topology
from graph.views import NetworkState, TimingAssessment


def initial_state(t: Topology) -> NetworkState:
    ids = [x.id for x in (*t.satellites, *t.gateways, *t.terminals, *t.clients)]
    return NetworkState(
        topology=t, version=t.version, node_status={i: NodeStatus.UP for i in ids}
    )


def _degrade_site(t: Topology, status: dict[str, NodeStatus], site_id: str) -> None:
    for gw in t.gateways:
        if gw.timing_site_id == site_id and status.get(gw.id) == NodeStatus.UP:
            status[gw.id] = NodeStatus.DEGRADED


def apply_incident(s: NetworkState, i: Incident) -> NetworkState:
    status = dict(s.node_status)
    lost = s.lost_domains
    if i.type == IncidentType.SATELLITE_LOSS:
        status[i.target] = NodeStatus.DOWN
    elif i.type == IncidentType.GATEWAY_COMPROMISED:
        status[i.target] = NodeStatus.QUARANTINED
    elif i.type == IncidentType.FAILURE_DOMAIN_LOSS:
        lost = lost | {i.target}
    elif i.type == IncidentType.TIMING_DEGRADED:
        _degrade_site(s.topology, status, i.target)
    elif i.type == IncidentType.NODE_RESTORED:
        status[i.target] = NodeStatus.UP
    return s.model_copy(update={
        "node_status": status, "lost_domains": lost, "version": s.version + 1,
        "events": (*s.events, i),
    })


def apply_timing_assessment(s: NetworkState, a: Sequence[TimingAssessment]) -> NetworkState:
    status = dict(s.node_status)
    new_ids = {x.timing_site_id for x in a}
    kept = [x for x in s.timing if x.timing_site_id not in new_ids]
    timing = tuple(sorted([*kept, *a], key=lambda x: x.timing_site_id))
    for x in a:
        if x.status != TimingStatus.VERIFIED:
            _degrade_site(s.topology, status, x.timing_site_id)
    return s.model_copy(update={
        "node_status": status, "timing": timing, "version": s.version + 1,
    })
