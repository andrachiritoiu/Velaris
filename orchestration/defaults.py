"""Default integrations for the running app: wire the workstream modules that already have P1 adapters.

Each integration is optional. If a module or its data is missing (for example in the slim P1
Docker image, which copies only main.py, api/, models/ and orchestration/), that integration
stays None and the endpoint keeps answering 503 dependency_unavailable.
"""

from __future__ import annotations

import logging
from pathlib import Path

from orchestration.integrations import Integrations

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
DEMO_TOPOLOGY = ROOT / "data" / "topology_demo.json"


def _key_status():
    """P5 QKD emulator -> GET /api/keys/status (public link metadata only)."""
    from orchestration.adapters.qkd import qkd_key_status
    from security.qkd_topology import build_manager_from_topology, load_topology

    manager = build_manager_from_topology(load_topology(DEMO_TOPOLOGY))
    return qkd_key_status(manager.status)


def default_integrations() -> Integrations:
    wired = {}
    for name, factory in {"key_status": _key_status}.items():
        try:
            wired[name] = factory()
        except (ImportError, OSError, ValueError) as error:
            log.warning("Integration %s not wired: %s", name, error)
    return Integrations(**wired)
