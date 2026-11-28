"""Build QKD links, clients and a KeyManager from P2's topology format (v1).

QKD is EMULATED. ``QKD-SAT-LEO1`` stands for an EAGLE-1-like QKD satellite and
is modelled as a trusted node: every gateway with a ``qkd_link_id`` gets one
emulated link gateway <-> QKD-SAT-LEO1. Nothing is imported from P2's code; the
topology is a plain mapping (parsed JSON). Malformed policies fail closed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from security.key_manager import KeyManager
from security.key_provider import KeyProvider
from security.qkd_channel import ChannelModel
from security.qkd_emulator import QKDLinkConfig
from security.qkd_scenarios import DemoClient
from security.policies import policy_from_allowed_sources

QKD_SATELLITE_ID = "QKD-SAT-LEO1"


def load_topology(path: str | Path) -> dict[str, Any]:
    """Read a topology JSON file (no other processing)."""
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _stable_seed(link_id: str) -> int:
    return int.from_bytes(hashlib.sha256(link_id.encode("utf-8")).digest()[:4], "big")


def qkd_links_from_topology(
    topology: Mapping[str, Any], *, channel: ChannelModel | None = None
) -> list[QKDLinkConfig]:
    """One link per gateway with a ``qkd_link_id``, sorted by link id."""
    links: dict[str, QKDLinkConfig] = {}
    for gw in topology.get("gateways", []):
        link_id = gw.get("qkd_link_id")
        if not link_id:
            continue
        gw_id = gw.get("id")
        if not gw_id:
            raise ValueError(f"gateway with qkd_link_id {link_id!r} has no id")
        if link_id in links:
            raise ValueError(f"duplicate qkd_link_id {link_id!r}")
        links[link_id] = QKDLinkConfig(
            link_id=link_id, endpoint_a=gw_id, endpoint_b=QKD_SATELLITE_ID,
            seed=_stable_seed(link_id), channel=channel)
    return [links[k] for k in sorted(links)]


def client_qkd_link(topology: Mapping[str, Any], client_id: str) -> str | None:
    """QKD link serving ``client_id`` (terminal -> USER_BEAM sat -> FEEDER gateway)."""
    terminals = sorted(t["id"] for t in topology.get("terminals", [])
                       if t.get("client_id") == client_id)
    if not terminals:
        return None
    topo_links = topology.get("links", [])
    gw_link = {g["id"]: g.get("qkd_link_id") for g in topology.get("gateways", [])}
    terminal = terminals[0]
    sats = sorted(l["from"] for l in topo_links
                  if l.get("type") == "USER_BEAM" and l.get("to") == terminal)
    if not sats:
        return None
    gateways = sorted(l["from"] for l in topo_links
                      if l.get("type") == "FEEDER" and l.get("to") == sats[0])
    return next((gw_link[g] for g in gateways if gw_link.get(g)), None)


def clients_from_topology(topology: Mapping[str, Any]) -> list[DemoClient]:
    """Clients with policy (fail closed) and QKD link; unmapped ones raise ValueError."""
    out: list[DemoClient] = []
    for c in topology.get("clients", []):
        sources = c.get("security_policy", {}).get("allowed_key_sources")
        if not sources:
            raise ValueError(f"client {c.get('id')!r} has no allowed_key_sources")
        link_id = client_qkd_link(topology, c["id"])
        if link_id is None:
            raise ValueError(f"client {c['id']!r} has no QKD link path")
        out.append(DemoClient(
            client_id=c["id"], name=c.get("name", c["id"]),
            bandwidth_mbps=c["bandwidth_mbps"], priority=c["priority"],
            policy=policy_from_allowed_sources(sources), link_id=link_id))
    return out


def build_manager_from_topology(
    topology: Mapping[str, Any],
    pqc_provider: KeyProvider | None = None,
    *,
    clock: Callable[[], float] | None = None,
    warmup_rounds: int = 3,
    channel: ChannelModel | None = None,
) -> KeyManager:
    """KeyManager with every topology QKD link registered and pools pre-filled."""
    km = KeyManager(pqc_provider, clock=clock) if clock else KeyManager(pqc_provider)
    for cfg in qkd_links_from_topology(topology, channel=channel):
        km.register_link(cfg)
    if warmup_rounds > 0:
        km.tick(warmup_rounds)
    return km
