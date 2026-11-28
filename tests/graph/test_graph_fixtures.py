from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from graph.scenarios import SCENARIOS, build_scenario

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.export_fixtures import render_all  # noqa: E402

FORBIDDEN = ("secret", "key_material")


def _keys(obj: Any) -> list[str]:
    if isinstance(obj, dict):
        out = [str(k) for k in obj]
        for v in obj.values():
            out.extend(_keys(v))
        return out
    if isinstance(obj, list):
        return [k for v in obj for k in _keys(v)]
    return []


def test_eligible_counts(topo) -> None:
    _, ev0 = build_scenario(topo, "S0")
    _, ev4 = build_scenario(topo, "S4")
    assert len(ev0.eligible) == 13
    assert len(ev4.eligible) == 7


def test_all_scenarios_build(topo) -> None:
    assert set(SCENARIOS) == {"S0", "S1", "S2", "S3", "S4", "S5"}
    for name in SCENARIOS:
        build_scenario(topo, name)


def test_fixtures_up_to_date(topo) -> None:
    for rel, text in render_all(topo).items():
        # git may check files out with CRLF on Windows; compare content, not line endings
        on_disk = (ROOT / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")
        assert on_disk == text, rel


def test_payloads_have_no_secret_keys(topo) -> None:
    for rel, text in render_all(topo).items():
        for key in _keys(json.loads(text)):
            low = key.lower()
            assert not any(f in low for f in FORBIDDEN), (rel, key)
