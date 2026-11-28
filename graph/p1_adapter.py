"""Adapter between P1's official contract (models.topology / models.operations) and P2's graph.

P1 code is not importable at module import time: P1 objects are accepted as pydantic models or
dicts. P1's ``TopologyRisk`` is imported only inside the hook, so pure functions here
stay usable without the backend stack.

P1's Topology is authoritative for what exists and for statuses, capacities and policies.
P2's ``data/topology_demo.json`` is the SIDECAR for P2-only fields (links, timing sites,
lat/lon, qkd_link_id, supported_key_sources, terminal client_id).
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from graph.constants import (
    Encryption, IncidentType, KeySource, NodeStatus, RouteStatus,
)
from graph.dependencies import find_risks
from graph.incidents import apply_incident, initial_state
from graph.loader import load_topology
from graph.models import Client, ClientSecurityPolicy, Incident, Topology
from graph.routes import capacity_summary, enumerate_routes, evaluate_routes
from graph.views import NetworkState
from space.pipeline import DEFAULT_GALILEO_DIR, with_real_timing

if TYPE_CHECKING:  # P1 backend contracts (models/ package)
    from models.operations import TopologyRisk
    from models.topology import Topology as P1Topology

DEFAULT_SIDECAR_PATH = Path("data/topology_demo.json")
PQC_PROVIDER_ID = "PQC-ML-KEM-768"

_KEY_TO_P1: dict[KeySource, str] = {KeySource.QKD: "qkd_emulated", KeySource.PQC: "pqc"}
_KEY_FROM_P1: dict[str, KeySource] = {v: k for k, v in _KEY_TO_P1.items()}
_STATUS_FROM_P1: dict[str, NodeStatus] = {
    "available": NodeStatus.UP, "unknown": NodeStatus.UP,
    "unavailable": NodeStatus.DOWN, "quarantined": NodeStatus.QUARANTINED,
}
_ENC_TO_P1: dict[Encryption, str] = {
    Encryption.NONE: "plaintext", Encryption.AES_256_GCM: "aes_256_gcm",
    Encryption.CLASSICAL: "unknown",
}
_ROUTE_STATUS_TO_P1: dict[RouteStatus, str] = {
    RouteStatus.UP: "available", RouteStatus.DOWN: "unavailable",
    RouteStatus.EXCLUDED: "quarantined", RouteStatus.DEGRADED: "unknown",
}
_INCIDENT_FROM_P1: dict[str, IncidentType | None] = {
    "satellite_loss": IncidentType.SATELLITE_LOSS,
    "gateway_quarantined": IncidentType.GATEWAY_COMPROMISED,
    "qkd_unavailable": None,
}


def _plain(x: Any) -> Any:
    """Pydantic model -> JSON-mode dict; mapping -> dict; anything else unchanged."""
    dump = getattr(x, "model_dump", None)
    if callable(dump):
        return dump(mode="json")
    if isinstance(x, Mapping):
        return dict(x)
    return x


def _enum_value(x: Any) -> str:
    return str(getattr(x, "value", x))


def _declared(domains: Iterable[str]) -> list[str]:
    return sorted(d for d in domains if not d.startswith("NODE:"))


# ---------------------------------------------------------------- P2 -> P1

def _policy_id(allowed: tuple[KeySource, ...]) -> str:
    names = [k.value for k in allowed]
    if len(names) == 1:
        return f"POL-{names[0]}-ONLY"
    return "POL-" + "-".join(names)


def to_p1_topology(t: Topology, topology_version: str = "demo-v1") -> dict[str, Any]:
    """Pure: render a P2 topology as P1-valid Topology JSON (enumerated routes, UNVERIFIED)."""
    policies: dict[tuple[tuple[KeySource, ...], bool, bool], dict[str, Any]] = {}
    used_ids: set[str] = set()
    for c in sorted(t.clients, key=lambda c: c.id):
        p = c.security_policy
        key = (p.allowed_key_sources, p.encryption_required, p.authentication_required)
        if key in policies:
            continue
        pid = _policy_id(p.allowed_key_sources)
        while pid in used_ids:
            pid += "-X"
        used_ids.add(pid)
        policies[key] = {
            "id": pid,
            "encryption_required": p.encryption_required,
            "authentication_required": p.authentication_required,
            "allowed_key_sources": [_KEY_TO_P1[k] for k in p.allowed_key_sources],
        }

    def policy_of(c: Client) -> dict[str, Any]:
        p = c.security_policy
        key = (p.allowed_key_sources, p.encryption_required, p.authentication_required)
        return dict(policies[key])

    routes = [
        {
            "id": r.id, "satellite_id": r.satellite_id, "gateway_id": r.gateway_id,
            "terminal_id": r.terminal_id, "client_id": r.client_id,
            "capacity_mbps": float(r.capacity_mbps), "status": "available",
            "security_status": "UNVERIFIED", "encryption": _ENC_TO_P1[r.encryption],
            "key_source": None, "failure_domains": _declared(r.failure_domains),
        }
        for r in enumerate_routes(initial_state(t))
    ]
    qkd_ids = sorted({g.qkd_link_id for g in t.gateways if g.qkd_link_id})
    providers = [{"id": i, "source": "qkd_emulated", "status": "available"} for i in qkd_ids]
    providers.append({"id": PQC_PROVIDER_ID, "source": "pqc", "status": "available"})
    return {
        "topology_version": topology_version,
        "satellites": [
            {"id": s.id, "name": s.id, "status": "available",
             "failure_domains": _declared(s.failure_domains),
             "capacity_mbps": float(s.capacity_mbps)}
            for s in sorted(t.satellites, key=lambda x: x.id)
        ],
        "gateways": [
            {"id": g.id, "name": g.name or g.id, "status": "available",
             "failure_domains": _declared(g.failure_domains),
             "capacity_mbps": float(g.capacity_mbps)}
            for g in sorted(t.gateways, key=lambda x: x.id)
        ],
        "terminals": [
            {"id": x.id, "name": x.id, "status": "available",
             "failure_domains": _declared(x.failure_domains)}
            for x in sorted(t.terminals, key=lambda x: x.id)
        ],
        "clients": [
            {"id": c.id, "priority": c.priority, "bandwidth_mbps": float(c.bandwidth_mbps),
             "rto_seconds": float(c.rto_seconds), "security_policy": policy_of(c)}
            for c in sorted(t.clients, key=lambda x: x.id)
        ],
        "routes": routes,
        "failure_domains": [
            {"id": d.id, "status": "available"}
            for d in sorted(t.failure_domains, key=lambda x: x.id)
        ],
        "key_providers": providers,
        "security_policies": sorted(policies.values(), key=lambda p: p["id"]),
    }


# ---------------------------------------------------------------- P1 -> P2

def state_from_p1(p1: Any, sidecar: Topology) -> tuple[NetworkState, dict[str, str]]:
    """Pure: P2 state from P1 topology + sidecar; returns (state, our_route_id -> P1 route id).

    P1 overrides capacities, declared failure domains, client demand/priority/RTO/policy and
    node statuses. Raises ValueError if P1 contains nodes or routes the sidecar cannot explain.
    Terminals without an imported route (and their links) are left out of the state so that
    routes P1 did not import never count as redundancy.
    """
    d = _plain(p1)
    side_ids = {
        "satellite": {x.id for x in sidecar.satellites},
        "gateway": {x.id for x in sidecar.gateways},
        "terminal": {x.id for x in sidecar.terminals},
        "client": {x.id for x in sidecar.clients},
    }
    p1_nodes: dict[str, dict[str, Any]] = {
        "satellite": {x["id"]: x for x in d.get("satellites", [])},
        "gateway": {x["id"]: x for x in d.get("gateways", [])},
        "terminal": {x["id"]: x for x in d.get("terminals", [])},
        "client": {x["id"]: x for x in d.get("clients", [])},
    }
    unknown = [f"{k} {i}" for k, ids in p1_nodes.items() for i in sorted(set(ids) - side_ids[k])]
    if unknown:
        raise ValueError("P1 nodes unknown to the sidecar: " + ", ".join(unknown))

    by_tuple = {(r["gateway_id"], r["satellite_id"], r["terminal_id"]): r["id"]
                for r in d.get("routes", [])}
    ours = {(r.gateway_id, r.satellite_id, r.terminal_id): r.id
            for r in enumerate_routes(initial_state(sidecar))}
    missing = [f"{i} ({'/'.join(k)})" for k, i in sorted(by_tuple.items()) if k not in ours]
    if missing:
        raise ValueError("P1 routes the sidecar cannot explain: " + ", ".join(missing))
    route_map = {ours[k]: i for k, i in sorted(by_tuple.items())}

    keep_terms = {k[2] for k in by_tuple}
    sats_p1, gws_p1 = p1_nodes["satellite"], p1_nodes["gateway"]
    terms_p1, clients_p1 = p1_nodes["terminal"], p1_nodes["client"]

    def fds(rec: Mapping[str, Any]) -> tuple[str, ...]:
        return tuple(_declared(rec.get("failure_domains", [])))

    satellites = tuple(
        s.model_copy(update={"capacity_mbps": float(sats_p1[s.id]["capacity_mbps"]),
                             "failure_domains": fds(sats_p1[s.id])})
        for s in sidecar.satellites if s.id in sats_p1)
    gateways = tuple(
        g.model_copy(update={"capacity_mbps": float(gws_p1[g.id]["capacity_mbps"]),
                             "failure_domains": fds(gws_p1[g.id])})
        for g in sidecar.gateways if g.id in gws_p1)
    terminals = tuple(
        x.model_copy(update={"failure_domains": fds(terms_p1[x.id])})
        for x in sidecar.terminals if x.id in terms_p1 and x.id in keep_terms)
    clients: list[Client] = []
    for c in sidecar.clients:
        if c.id not in clients_p1:
            continue
        rec = clients_p1[c.id]
        pol = rec["security_policy"]
        policy = ClientSecurityPolicy(
            encryption_required=bool(pol["encryption_required"]),
            authentication_required=bool(pol["authentication_required"]),
            allowed_key_sources=tuple(
                _KEY_FROM_P1[_enum_value(k)] for k in pol["allowed_key_sources"]),
        )
        clients.append(c.model_copy(update={
            "priority": int(rec["priority"]), "bandwidth_mbps": float(rec["bandwidth_mbps"]),
            "rto_seconds": int(round(float(rec["rto_seconds"]))), "security_policy": policy}))
    kept = {x.id for x in (*satellites, *gateways, *terminals, *clients)}
    links = tuple(lk for lk in sidecar.links if lk.source in kept and lk.target in kept)
    topo = sidecar.model_copy(update={
        "satellites": satellites, "gateways": gateways, "terminals": terminals,
        "clients": tuple(clients), "links": links})

    state = initial_state(topo)
    status = dict(state.node_status)
    for kind in ("satellite", "gateway", "terminal"):
        for nid, rec in p1_nodes[kind].items():
            if nid in status:
                status[nid] = _STATUS_FROM_P1[_enum_value(rec.get("status", "unknown"))]
    lost = frozenset(
        x["id"] for x in d.get("failure_domains", [])
        if _enum_value(x.get("status", "unknown")) in ("unavailable", "quarantined"))
    return state.model_copy(update={"node_status": status, "lost_domains": lost}), route_map


def incident_to_internal(p1_incident: Any) -> Incident | None:
    """P1 incident -> internal Incident; qkd_unavailable -> None (handled as a QKD link outage)."""
    d = _plain(p1_incident)
    typ = _INCIDENT_FROM_P1[_enum_value(d["type"])]
    if typ is None:
        return None
    return Incident(id=str(d["id"]), type=typ, target=str(d["target_id"]))


def _prepare(
    p1: Any, sidecar: Topology, galileo_dir: Path | None,
) -> tuple[NetworkState, dict[str, str]]:
    state, route_map = state_from_p1(p1, sidecar)
    if galileo_dir is not None:
        state = with_real_timing(state, galileo_dir)
    return state, route_map


def risks_for_p1(
    p1: Any, sidecar: Topology, galileo_dir: Path | None = DEFAULT_GALILEO_DIR,
) -> list[dict[str, Any]]:
    """TopologyRisk-shaped dicts per client (including clients with zero routes)."""
    state, route_map = _prepare(p1, sidecar, galileo_dir)
    out: list[dict[str, Any]] = []
    for f in find_risks(state):
        if f.client_id is None:
            continue
        out.append({
            "client_id": f.client_id,
            "route_ids": [route_map[r] for r in f.route_ids if r in route_map],
            "finding": f.finding.value,
            "severity": f.severity.value.lower(),
            "message": f.message,
        })
    return sorted(out, key=lambda r: r["client_id"])


def eligibility_for_p1(
    p1: Any, sidecar: Topology, incidents: Iterable[Any] = (), key_providers: Iterable[Any] = (),
    galileo_dir: Path | None = None,
) -> dict[str, Any]:
    """Eligible / rejected routes (P1 route ids, reason codes) and the capacity summary."""
    state, route_map = _prepare(p1, sidecar, galileo_dir)
    unavailable: set[str] = set()
    for raw in incidents:
        inc = incident_to_internal(raw)
        if inc is not None:
            state = apply_incident(state, inc)
        else:
            unavailable.add(str(_plain(raw)["target_id"]))
    for raw in key_providers:
        kp = _plain(raw)
        if (_enum_value(kp["source"]) == "qkd_emulated"
                and _enum_value(kp.get("status")) != "available"):
            unavailable.add(str(kp["id"]))
    ev = evaluate_routes(
        state, frozenset(KeySource), True, unavailable_qkd_links=frozenset(unavailable))
    return {
        "eligible": [
            {
                "route_id": route_map[e.route_id], "client_id": e.client_id,
                "satellite_id": e.satellite_id, "gateway_id": e.gateway_id,
                "terminal_id": e.terminal_id, "capacity_mbps": e.capacity_mbps,
                "status": _ROUTE_STATUS_TO_P1[e.status],
                "key_sources": [_KEY_TO_P1[k] for k in e.supported_key_sources],
                "qkd_link_id": e.qkd_link_id,
            }
            for e in ev.eligible if e.route_id in route_map
        ],
        "rejected": [
            {
                "route_id": route_map[r.route_id], "client_id": r.client_id,
                "status": _ROUTE_STATUS_TO_P1[r.status],
                "reasons": [x.code.value for x in r.reasons],
            }
            for r in ev.rejected if r.route_id in route_map
        ],
        "capacity": capacity_summary(state, True).model_dump(mode="json"),
        "unavailable_qkd_links": sorted(unavailable),
    }


def graph_risks_hook(
    sidecar_path: Path = DEFAULT_SIDECAR_PATH, galileo_dir: Path | None = DEFAULT_GALILEO_DIR,
) -> Callable[[P1Topology], Awaitable[list[TopologyRisk]]]:
    """Build P1's ``Integrations.graph_risks``; the sidecar is loaded once, here."""
    from models.operations import TopologyRisk as _TopologyRisk

    sidecar = load_topology(sidecar_path)

    async def graph_risks(topology: P1Topology) -> list[TopologyRisk]:
        return [
            _TopologyRisk.model_validate(r) for r in risks_for_p1(topology, sidecar, galileo_dir)
        ]

    return graph_risks


__all__ = [
    "eligibility_for_p1", "graph_risks_hook", "incident_to_internal", "risks_for_p1",
    "state_from_p1", "to_p1_topology",
]
