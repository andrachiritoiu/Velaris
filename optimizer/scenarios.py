"""Named benchmark scenarios on the demo topology, plus a seeded random generator for stress tests."""

from __future__ import annotations

import json
import random
from datetime import datetime, timezone
from pathlib import Path

from models.operations import Incident, IncidentType
from models.topology import KeyProvider, KeySource, ResourceStatus, Topology
from optimizer.problem import RecoveryProblem, Settings, build_problem

DEMO_TOPOLOGY = Path(__file__).resolve().parents[1] / "tests" / "optimizer" / "fixtures" / "demo_topology.json"
RUN_ID = "benchmark-run"


def load_demo_topology(path: Path = DEMO_TOPOLOGY) -> Topology:
    return Topology.model_validate(json.loads(path.read_text(encoding="utf-8")))


def incident(topology: Topology, kind: IncidentType, target: str) -> Incident:
    return Incident(
        run_id=RUN_ID, topology_version=topology.topology_version, id=f"inc-{target}",
        type=kind, target_id=target, timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def qkd_offline(topology: Topology) -> list[KeyProvider]:
    return [
        KeyProvider(id=p.id, source=p.source, status=ResourceStatus.UNAVAILABLE)
        for p in topology.key_providers if p.source == KeySource.QKD_EMULATED
    ]


def demo_scenarios(topology: Topology | None = None, settings: Settings = Settings()) -> dict[str, RecoveryProblem]:
    t = topology or load_demo_topology()
    sat_a = incident(t, IncidentType.SATELLITE_LOSS, "SAT-A")
    return {
        "satellite_loss": build_problem(t, [sat_a], settings=settings),
        "satellite_loss_qkd_exhausted": build_problem(t, [sat_a], qkd_offline(t), settings=settings),
        "gateway_quarantined": build_problem(t, [incident(t, IncidentType.GATEWAY_QUARANTINED, "GW-FRA")], settings=settings),
        "qkd_unavailable_frankfurt": build_problem(t, [incident(t, IncidentType.QKD_UNAVAILABLE, "QKD-GW-FRA")], settings=settings),
    }


def random_problem(seed: int, clients: int = 40, satellites: int = 6, gateways: int = 5) -> RecoveryProblem:
    """Seeded synthetic topology with capacity well below demand, to stress packing."""
    rng = random.Random(seed)
    sat_ids = [f"SAT-{i}" for i in range(satellites)]
    gw_ids = [f"GW-{i}" for i in range(gateways)]
    policy_options = [["qkd_emulated"], ["qkd_emulated", "pqc"], ["pqc", "qkd_emulated"], ["pqc"]]
    topo_clients, terminals, routes = [], [], []
    for i in range(clients):
        allowed = rng.choice(policy_options)
        topo_clients.append({
            "id": f"CL-{i}", "priority": rng.randint(1, 5), "bandwidth_mbps": float(rng.choice([5, 10, 15, 20, 25, 30])),
            "rto_seconds": 300.0, "security_policy": {
                "id": f"POL-{i}", "encryption_required": True, "authentication_required": True,
                "allowed_key_sources": allowed,
            },
        })
        terminals.append({"id": f"T-{i}", "name": f"T-{i}"})
        for sat in rng.sample(sat_ids, k=rng.randint(1, 3)):
            gw = rng.choice(gw_ids)
            routes.append({
                "id": f"R:{gw}:{sat}:T-{i}", "satellite_id": sat, "gateway_id": gw, "terminal_id": f"T-{i}",
                "client_id": f"CL-{i}", "capacity_mbps": 60.0,
            })
    topology = Topology.model_validate({
        "topology_version": f"random-{seed}",
        "satellites": [{"id": s, "name": s, "capacity_mbps": float(rng.choice([40, 60, 80]))} for s in sat_ids],
        "gateways": [{"id": g, "name": g, "capacity_mbps": float(rng.choice([60, 100, 140]))} for g in gw_ids],
        "terminals": terminals, "clients": topo_clients,
        "routes": list({r["id"]: r for r in routes}.values()),
        "failure_domains": [],
        "key_providers": [{"id": f"QKD-{g}", "source": "qkd_emulated", "status": rng.choice(["available", "available", "unavailable"])} for g in gw_ids]
        + [{"id": "PQC", "source": "pqc", "status": "available"}],
        "security_policies": [c["security_policy"] for c in topo_clients],
    })
    return build_problem(topology, [incident(topology, IncidentType.SATELLITE_LOSS, sat_ids[0])])
