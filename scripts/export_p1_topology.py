"""Export P1's canonical demo topology for the P7 dashboard.

Writes fixtures/topology_p1_demo.json from orchestration.adapters.graph.load_demo_graph(), the same
civilian topology the P1 lab integrations (graph risks, P6 scan/protect/retest) accept. The dashboard
imports it through POST /api/topology/import. The globe gets the same version's gateway
coordinates and GEO slots in a separate display file. Re-run after P2 changes data/topology_demo.json.

Usage: python scripts/export_p1_topology.py   (needs requirements.p1.txt + networkx)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from orchestration.adapters.graph import load_demo_graph  # noqa: E402

TARGET = ROOT / "fixtures" / "topology_p1_demo.json"
GLOBE_POSITIONS = ROOT / "p7-dashboard" / "src" / "data" / "demoPositions.json"


def main() -> None:
    fixture = load_demo_graph()
    topology = fixture.topology.model_dump(mode="json")
    TARGET.write_text(json.dumps(topology, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    positions = {
        **{f"gateway:{gateway.id}": {"lat": gateway.lat, "lon": gateway.lon}
           for gateway in fixture.sidecar.gateways},
        **{f"satellite:{sat.id}": {"lat": 0, "lon": sat.slot_deg, "orbit": sat.orbit}
           for sat in fixture.sidecar.satellites if sat.orbit == "GEO" and sat.slot_deg is not None},
    }
    display = {"topology_version": topology["topology_version"], "positions": positions}
    GLOBE_POSITIONS.write_text(json.dumps(display, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {TARGET.relative_to(ROOT)}: {topology['topology_version']}, "
          f"{len(topology['clients'])} clients, {len(topology['routes'])} routes")


if __name__ == "__main__":
    main()
