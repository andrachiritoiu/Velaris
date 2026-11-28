"""Render the P2 hand-off fixtures (P3 eligible routes, P7 Cytoscape, risks) from data/topology_demo.json.

Usage: python scripts/export_fixtures.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.dependencies import find_risks  # noqa: E402
from graph.export import to_cytoscape, to_eligible_payload  # noqa: E402
from graph.loader import load_topology  # noqa: E402
from graph.models import Topology  # noqa: E402
from graph.p1_adapter import to_p1_topology  # noqa: E402
from graph.scenarios import SCENARIOS, build_scenario  # noqa: E402

TOPOLOGY_PATH = ROOT / "data" / "topology_demo.json"
OUT_ELIGIBLE = "fixtures/eligible_routes_demo.json"
OUT_CYTO = "fixtures/cytoscape_demo.json"
OUT_RISKS = "fixtures/risks_demo.json"
OUT_P1 = "data/topology_demo.p1.json"


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def render_all(t: Topology) -> dict[str, str]:
    """Pure: relative output path -> file text. Nothing is written here."""
    built = {name: build_scenario(t, name) for name in sorted(SCENARIOS)}
    eligible = to_eligible_payload(built)
    cyto = {
        name: to_cytoscape(built[name][0], built[name][1], find_risks(built[name][0]))
        for name in ("S0", "S4")
    }
    risks = {
        name: [f.model_dump(mode="json") for f in find_risks(built[name][0])]
        for name in ("S0", "S1", "S2", "S3", "S4")
    }
    return {
        OUT_ELIGIBLE: _dump(eligible),
        OUT_CYTO: _dump(cyto),
        OUT_RISKS: _dump(risks),
        OUT_P1: _dump(to_p1_topology(t)),
    }


def main() -> None:
    texts = render_all(load_topology(TOPOLOGY_PATH))
    for rel, text in texts.items():
        target = ROOT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print(f"wrote {rel}")


if __name__ == "__main__":
    main()
