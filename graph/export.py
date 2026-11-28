"""Pure: payloads for P7 (Cytoscape) and P3 (eligible routes)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from graph.models import PROVISIONAL, SCHEMA_ID, Finding
from graph.routes import capacity_summary
from graph.views import NetworkState, RouteEvaluation

GENERATED_BY = "scripts/export_fixtures.py"


def _meta(s: NetworkState) -> dict[str, Any]:
    return {
        "schema": SCHEMA_ID,
        "provisional": PROVISIONAL,
        "generated_by": GENERATED_BY,
        "topology_version": s.version,
    }


def to_cytoscape(s: NetworkState, ev: RouteEvaluation, findings: Sequence[Finding]) -> dict[str, Any]:
    t = s.topology
    nodes: list[dict[str, Any]] = []
    for sat in t.satellites:
        nodes.append({"data": {
            "id": sat.id, "label": sat.id, "kind": "SATELLITE",
            "status": s.node_status[sat.id].value, "capacity_mbps": sat.capacity_mbps,
            "failure_domains": sorted(sat.failure_domains),
        }})
    for gw in t.gateways:
        nodes.append({"data": {
            "id": gw.id, "label": gw.name or gw.id, "kind": "GATEWAY",
            "status": s.node_status[gw.id].value, "capacity_mbps": gw.capacity_mbps,
            "failure_domains": sorted(gw.failure_domains),
        }})
    for term in t.terminals:
        nodes.append({"data": {
            "id": term.id, "label": term.id, "kind": "TERMINAL",
            "status": s.node_status[term.id].value,
            "failure_domains": sorted(term.failure_domains),
        }})
    for c in t.clients:
        nodes.append({"data": {
            "id": c.id, "label": c.name or c.id, "kind": "CLIENT",
            "status": s.node_status[c.id].value, "failure_domains": [],
        }})
    nodes.sort(key=lambda n: n["data"]["id"])

    edges = [
        {"data": {
            "id": link.id, "source": link.source, "target": link.target,
            "type": link.type.value, "encryption": link.encryption.value,
        }}
        for link in sorted(t.links, key=lambda x: x.id)
    ]

    eligible_ids = {r.route_id for r in ev.eligible}
    routes: list[dict[str, Any]] = []
    for r in ev.eligible:
        routes.append({
            "id": r.route_id, "client_id": r.client_id, "status": r.status.value,
            "eligible": True, "reasons": [],
        })
    for rj in ev.rejected:
        routes.append({
            "id": rj.route_id, "client_id": rj.client_id, "status": rj.status.value,
            "eligible": rj.route_id in eligible_ids,
            "reasons": [rr.code.value for rr in rj.reasons],
        })
    routes.sort(key=lambda x: x["id"])

    return {
        "meta": _meta(s),
        "elements": {"nodes": nodes, "edges": edges},
        "routes": routes,
        "findings": [f.model_dump(mode="json") for f in findings],
    }


def to_eligible_payload(scenarios: Mapping[str, tuple[NetworkState, RouteEvaluation]]) -> dict[str, Any]:
    clients: list[dict[str, Any]] = []
    if scenarios:
        first_state = next(iter(scenarios.values()))[0]
        clients = [
            {
                "id": c.id,
                "name": c.name,
                "priority": c.priority,
                "bandwidth_mbps": c.bandwidth_mbps,
                "allowed_key_sources": [k.value for k in c.security_policy.allowed_key_sources],
            }
            for c in sorted(first_state.topology.clients, key=lambda c: c.id)
        ]
    out_scenarios: dict[str, Any] = {}
    for name in sorted(scenarios):
        s, ev = scenarios[name]
        out_scenarios[name] = {
            "topology_version": s.version,
            "available_key_sources": [k.value for k in ev.available_key_sources],
            "eligible": [r.model_dump(mode="json") for r in ev.eligible],
            "rejected": [r.model_dump(mode="json") for r in ev.rejected],
            "capacity": capacity_summary(s, ev.exclude_degraded).model_dump(mode="json"),
        }
    return {
        "meta": {
            "schema": SCHEMA_ID,
            "provisional": PROVISIONAL,
            "generated_by": GENERATED_BY,
        },
        "clients": clients,
        "scenarios": out_scenarios,
    }
