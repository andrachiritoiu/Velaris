"""Convert P2's data/topology_demo.json into P1's Topology import contract.

Writes fixtures/topology_p1_demo.json, which the P7 dashboard imports through
POST /api/topology/import to start a run. Route enumeration mirrors
graph.routes.enumerate_routes (feeder gateway->satellite x user beam satellite->terminal)
without importing networkx, so it runs in the P1 environment.

Usage: python scripts/export_p1_topology.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "topology_demo.json"
TARGET = ROOT / "fixtures" / "topology_p1_demo.json"

KEY_SOURCES = {"QKD": "qkd_emulated", "PQC": "pqc"}
ENCRYPTION = {"NONE": "plaintext", "AES_256_GCM": "aes_256_gcm"}  # CLASSICAL has no P1 equivalent
ENC_RANK = {"NONE": 0, "CLASSICAL": 1, "AES_256_GCM": 2}


def convert(p2: dict) -> dict:
    sats = {s["id"]: s for s in p2["satellites"]}
    gws = {g["id"]: g for g in p2["gateways"]}
    terms = {t["id"]: t for t in p2["terminals"]}
    links = p2["links"]
    feeders = [lk for lk in links if lk["type"] == "FEEDER"]
    beams = [lk for lk in links if lk["type"] == "USER_BEAM"]
    access = {lk["from"]: lk for lk in links if lk["type"] == "ACCESS"}

    policies = []
    clients = []
    for c in p2["clients"]:
        policy = {
            "id": f"POL-{c['id']}",
            "encryption_required": c["security_policy"]["encryption_required"],
            "authentication_required": c["security_policy"]["authentication_required"],
            "allowed_key_sources": [KEY_SOURCES[k] for k in c["security_policy"]["allowed_key_sources"]],
        }
        policies.append(policy)
        clients.append({
            "id": c["id"], "priority": c["priority"], "bandwidth_mbps": float(c["bandwidth_mbps"]),
            "rto_seconds": float(c["rto_seconds"]), "security_policy": policy,
        })

    routes = []
    for f in feeders:
        if f["from"] not in gws or f["to"] not in sats:
            continue
        for b in beams:
            if b["from"] != f["to"] or b["to"] not in terms:
                continue
            gw, sat, term = gws[f["from"]], sats[f["to"]], terms[b["to"]]
            encs = [f["encryption"], b["encryption"]]
            if term["id"] in access:
                encs.append(access[term["id"]]["encryption"])
            weakest = min(encs, key=lambda e: ENC_RANK[e])
            domains = sorted(set(gw["failure_domains"]) | set(sat["failure_domains"]) | set(term["failure_domains"]))
            routes.append({
                "id": f"R:{gw['id']}:{sat['id']}:{term['id']}",
                "satellite_id": sat["id"], "gateway_id": gw["id"],
                "terminal_id": term["id"], "client_id": term["client_id"],
                "capacity_mbps": float(min(sat["capacity_mbps"], gw["capacity_mbps"])),
                "status": "available", "security_status": "UNVERIFIED",
                "encryption": ENCRYPTION.get(weakest, "unknown"),
                "failure_domains": domains,
            })
    routes.sort(key=lambda r: r["id"])

    key_providers = [
        {"id": g["qkd_link_id"], "source": "qkd_emulated", "status": "unknown"}
        for g in p2["gateways"] if g.get("qkd_link_id")
    ]
    key_providers.append({"id": "PQC-ML-KEM", "source": "pqc", "status": "unknown"})

    return {
        "topology_version": f"p2-demo-v{p2['version']}",
        "satellites": [
            {"id": s["id"], "name": f"{s['id']} · {s.get('orbit', 'GEO')} {s['slot_deg']}°E" if "slot_deg" in s else s["id"],
             "status": "available", "capacity_mbps": float(s["capacity_mbps"]), "failure_domains": s["failure_domains"]}
            for s in p2["satellites"]
        ],
        "gateways": [
            {"id": g["id"], "name": g.get("name", g["id"]), "status": "available",
             "capacity_mbps": float(g["capacity_mbps"]), "failure_domains": g["failure_domains"]}
            for g in p2["gateways"]
        ],
        "terminals": [
            {"id": t["id"], "name": f"Terminal {t['id']}", "status": "available", "failure_domains": t["failure_domains"]}
            for t in p2["terminals"]
        ],
        "clients": clients,
        "routes": routes,
        "failure_domains": [{"id": d["id"], "status": "available"} for d in p2["failure_domains"]],
        "key_providers": key_providers,
        "security_policies": policies,
    }


def main() -> None:
    topology = convert(json.loads(SOURCE.read_text(encoding="utf-8")))
    TARGET.write_text(json.dumps(topology, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {TARGET.relative_to(ROOT)}: {len(topology['routes'])} routes, {len(topology['clients'])} clients")


if __name__ == "__main__":
    main()
