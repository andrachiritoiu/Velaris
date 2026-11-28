from __future__ import annotations

from pathlib import Path

from graph.constants import DataLabel, KeySource, Reason, TimingStatus
from graph.incidents import initial_state
from graph.loader import load_topology
from graph.routes import evaluate_routes
from space.pipeline import real_timing_assessments, with_real_timing

TOPO = load_topology(Path("data/topology_demo.json"))
BOTH = frozenset({KeySource.QKD, KeySource.PQC})


def test_real_data_verifies_both_sites_and_keeps_provenance() -> None:
    out = {a.timing_site_id: a for a in real_timing_assessments(initial_state(TOPO))}
    assert out["TS-BUC"].usable_svs == 8 and out["TS-LUX"].usable_svs == 6
    for a in out.values():
        assert a.status == TimingStatus.VERIFIED
        assert a.label == DataLabel.REAL_RECORDED
        assert a.source_sha256 and a.source_sha256.startswith("56a8a5b2")
    ev = evaluate_routes(with_real_timing(initial_state(TOPO)), BOTH)
    assert len(ev.eligible) == 13


def test_real_data_strict_threshold_degrades_lux_only() -> None:
    s = with_real_timing(initial_state(TOPO), min_usable=7)
    ev = evaluate_routes(s, BOTH)
    assert {e.gateway_id for e in ev.eligible} == {"GW-BUC"}
    assert all(r.reasons[0].code == Reason.TIMING_UNVERIFIED for r in ev.rejected)
    assert s.version == initial_state(TOPO).version + 1


def test_missing_cache_fails_safe_to_unknown(tmp_path: Path) -> None:
    s = with_real_timing(initial_state(TOPO), galileo_dir=tmp_path / "nope")
    assert all(a.status == TimingStatus.UNKNOWN and "cache" in a.reason for a in s.timing)
    ev = evaluate_routes(s, BOTH)
    assert not ev.eligible
    assert all(r.reasons[0].code == Reason.TIMING_UNKNOWN for r in ev.rejected)
