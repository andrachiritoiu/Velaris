"""Pure: route enumeration, eligibility and capacity."""
from __future__ import annotations

import networkx as nx

from graph.builder import node_domains
from graph.constants import (
    REASON_PRECEDENCE, Encryption, KeySource, LinkType, NodeStatus, Reason, RouteStatus,
    SecurityStatus, TimingStatus, Verification,
)
from graph.models import Gateway, Route
from graph.views import (
    CapacitySummary, EligibleRoute, NetworkState, RejectedRoute, RejectReason, RouteEvaluation,
)

_ENC_RANK = {Encryption.NONE: 0, Encryption.CLASSICAL: 1, Encryption.AES_256_GCM: 2}


def route_id(gw: str, sat: str, term: str) -> str:
    return f"R:{gw}:{sat}:{term}"


def enumerate_routes(s: NetworkState) -> list[Route]:
    t = s.topology
    sats = {x.id: x for x in t.satellites}
    gws = {x.id: x for x in t.gateways}
    terms = {x.id: x for x in t.terminals}
    access = {lk.source: lk for lk in t.links if lk.type == LinkType.ACCESS}
    feeders = [lk for lk in t.links if lk.type == LinkType.FEEDER]
    beams = [lk for lk in t.links if lk.type == LinkType.USER_BEAM]
    out: list[Route] = []
    for f in feeders:
        if f.source not in gws or f.target not in sats:
            continue
        for b in beams:
            if b.source != f.target or b.target not in terms:
                continue
            gw, sat, term = gws[f.source], sats[f.target], terms[b.target]
            encs = [f.encryption, b.encryption]
            acc = access.get(term.id)
            if acc is not None:
                encs.append(acc.encryption)
            enc = min(encs, key=lambda e: _ENC_RANK[e])
            if enc == Encryption.NONE:
                sec = SecurityStatus.UNPROTECTED
            elif enc == Encryption.CLASSICAL:
                sec = SecurityStatus.CLASSICAL
            else:
                sec = SecurityStatus.PROTECTED
            doms = node_domains(t, gw.id) | node_domains(t, sat.id) | node_domains(t, term.id)
            sts = [s.node_status.get(n, NodeStatus.UP) for n in (gw.id, sat.id, term.id)]
            if NodeStatus.DOWN in sts or (doms & s.lost_domains):
                status = RouteStatus.DOWN
            elif NodeStatus.QUARANTINED in sts:
                status = RouteStatus.EXCLUDED
            elif NodeStatus.DEGRADED in sts:
                status = RouteStatus.DEGRADED
            else:
                status = RouteStatus.UP
            out.append(Route(
                id=route_id(gw.id, sat.id, term.id), satellite_id=sat.id, gateway_id=gw.id,
                terminal_id=term.id, client_id=term.client_id,
                capacity_mbps=float(min(sat.capacity_mbps, gw.capacity_mbps)),
                status=status, security_status=sec, encryption=enc, key_source=None,
                failure_domains=tuple(sorted(doms)),
            ))
    return sorted(out, key=lambda r: r.id)


def _timing_reason(s: NetworkState, gw: Gateway) -> RejectReason:
    site = gw.timing_site_id
    for a in s.timing:
        if a.timing_site_id == site and a.status == TimingStatus.UNKNOWN:
            return RejectReason(code=Reason.TIMING_UNKNOWN, subject=site)
    return RejectReason(code=Reason.TIMING_UNVERIFIED, subject=site)


def evaluate_routes(
    s: NetworkState, available_key_sources: frozenset[KeySource], exclude_degraded: bool = True,
    unavailable_qkd_links: frozenset[str] = frozenset(),
) -> RouteEvaluation:
    """``unavailable_qkd_links``: P5 QKD link ids that are offline or exhausted; QKD is
    removed only for routes whose gateway uses one of those links."""
    t = s.topology
    gws = {g.id: g for g in t.gateways}
    terms = {x.id: x for x in t.terminals}
    clients = {c.id: c for c in t.clients}
    eligible: list[EligibleRoute] = []
    rejected: list[RejectedRoute] = []
    for r in enumerate_routes(s):
        gw, term, client = gws[r.gateway_id], terms[r.terminal_id], clients[r.client_id]
        reasons: list[RejectReason] = []
        for n in (r.gateway_id, r.satellite_id, r.terminal_id):
            st = s.node_status.get(n, NodeStatus.UP)
            if st == NodeStatus.DOWN:
                reasons.append(RejectReason(code=Reason.NODE_DOWN, subject=n))
            elif st == NodeStatus.QUARANTINED:
                reasons.append(RejectReason(code=Reason.NODE_QUARANTINED, subject=n))
            elif st == NodeStatus.DEGRADED and exclude_degraded and n == gw.id:
                reasons.append(_timing_reason(s, gw))
        for d in sorted(set(r.failure_domains) & s.lost_domains):
            reasons.append(RejectReason(code=Reason.DOMAIN_LOST, subject=d))
        allowed = [
            k for k in client.security_policy.allowed_key_sources
            if k in gw.supported_key_sources and k in term.supported_key_sources
        ]
        qkd_down = gw.qkd_link_id is None or gw.qkd_link_id in unavailable_qkd_links
        keys = [
            k for k in allowed
            if k in available_key_sources and not (k == KeySource.QKD and qkd_down)
        ]
        if not allowed:
            reasons.append(RejectReason(code=Reason.NO_SHARED_KEY_SOURCE))
        elif not keys:
            reasons.append(RejectReason(code=Reason.KEY_SOURCE_UNAVAILABLE))
        if reasons:
            reasons.sort(key=lambda x: REASON_PRECEDENCE.index(x.code))
            rejected.append(RejectedRoute(
                route_id=r.id, client_id=r.client_id, status=r.status, reasons=tuple(reasons)))
        else:
            eligible.append(EligibleRoute(
                route_id=r.id, client_id=r.client_id, satellite_id=r.satellite_id,
                gateway_id=r.gateway_id, terminal_id=r.terminal_id,
                capacity_mbps=r.capacity_mbps, status=r.status,
                verification=Verification.UNVERIFIED, encryption=r.encryption,
                supported_key_sources=tuple(keys), qkd_link_id=gw.qkd_link_id))
    return RouteEvaluation(
        topology_version=s.version, exclude_degraded=exclude_degraded,
        available_key_sources=tuple(sorted(available_key_sources, key=lambda k: k.value)),
        eligible=tuple(eligible), rejected=tuple(rejected))


def capacity_summary(s: NetworkState, exclude_degraded: bool = True) -> CapacitySummary:
    t = s.topology
    ok = {NodeStatus.UP} if exclude_degraded else {NodeStatus.UP, NodeStatus.DEGRADED}

    def usable(nid: str, fds: tuple[str, ...]) -> bool:
        return (
            s.node_status.get(nid, NodeStatus.UP) in ok
            and not ({*fds, f"NODE:{nid}"} & s.lost_domains)
        )

    gw_cap = {g.id: float(g.capacity_mbps) for g in t.gateways if usable(g.id, g.failure_domains)}
    feeders = [lk for lk in t.links if lk.type == LinkType.FEEDER and lk.source in gw_cap]
    fed = {lk.target for lk in feeders}
    sat_cap = {
        x.id: float(x.capacity_mbps) for x in t.satellites
        if x.id in fed and usable(x.id, x.failure_domains)
    }
    g: nx.DiGraph = nx.DiGraph()
    g.add_node("_SRC")
    g.add_node("_SNK")
    for gid, c in gw_cap.items():
        g.add_edge("_SRC", gid, capacity=c)
    for sid, c in sat_cap.items():
        g.add_edge(sid, "_SNK", capacity=c)
    for lk in feeders:
        if lk.target in sat_cap:
            g.add_edge(lk.source, lk.target)
    flow = float(nx.maximum_flow_value(g, "_SRC", "_SNK")) if gw_cap and sat_cap else 0.0
    return CapacitySummary(
        satellites_up_mbps=float(sum(sat_cap.values())),
        gateways_up_mbps=float(sum(gw_cap.values())),
        max_deliverable_mbps=flow,
        satellite_capacity=dict(sat_cap), gateway_capacity=dict(gw_cap))
