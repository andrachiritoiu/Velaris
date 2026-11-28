"""Print P2's six scenarios and risk findings as JSON. Run from the repository root:
python -m reports.evidence.collect_graph   (or: python reports/evidence/collect_graph.py)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from graph.dependencies import find_risks  # noqa: E402
from graph.loader import load_topology  # noqa: E402
from graph.scenarios import SCENARIOS, build_scenario  # noqa: E402

topology = load_topology(Path("data/topology_demo.json"))
out = {}
for name, spec in SCENARIOS.items():
    state, evaluation = build_scenario(topology, name)
    out[name] = {
        "description": spec.description,
        "eligible_routes": len(evaluation.eligible),
        "rejected_routes": len(evaluation.rejected),
        "risks": [
            {"client_id": f.client_id, "finding": f.finding, "apparent": f.apparent_redundancy,
             "effective": f.effective_redundancy, "message": f.message}
            for f in find_risks(state)
        ],
    }
print(json.dumps(out, indent=2))
