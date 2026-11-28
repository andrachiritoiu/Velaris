"""Timing assessment of sites and effect on routes (S5 golden)."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pytest

from graph.constants import DataLabel, KeySource, Reason, RouteStatus, TimingStatus
from graph.incidents import apply_timing_assessment, initial_state
from graph.models import Topology
from graph.routes import evaluate_routes
from graph.views import TimingAssessment
from space.galileo import (  # pyright: ignore[reportMissingImports]
    ConstellationHealth,
    assess_constellation,
    assess_timing_sites,
    parse_galileo_nav,
    what_if,
)
from space.galileo_cache import read_cached_nav  # pyright: ignore[reportMissingImports]

AT = datetime(2026, 11, 27, 12, 0, 0, tzinfo=timezone.utc)
BOTH = frozenset({KeySource.QKD, KeySource.PQC})
Mk = Callable[..., TimingAssessment]


@pytest.fixture(scope="module")
def real_health() -> ConstellationHealth:
    cached = read_cached_nav(Path("data/galileo"))
    assert cached.text is not None
    return assess_constellation(parse_galileo_nav(cached.text).records, AT)


@pytest.fixture(scope="module")
def real_prov():  # noqa: ANN201
    cached = read_cached_nav(Path("data/galileo"))
    assert cached.provenance is not None
    return cached.provenance


def _sites(topo: Topology):  # noqa: ANN202
    sites = [s for s in topo.timing_sites if s.id in ("TS-BUC", "TS-LUX")]
    assert len(sites) == 2
    return sites


def test_what_if_degraded(real_health: ConstellationHealth) -> None:
    keep = set(real_health.usable[:3])
    h = what_if(real_health, set(real_health.usable) - keep)
    assert len(h.usable) == 3
    assert h.status == TimingStatus.DEGRADED
    assert h.label == DataLabel.SIMULATED
    assert real_health.label == DataLabel.REAL_RECORDED  # input not mutated
    assert len(real_health.usable) == 27


def test_assess_sites_verified(topo: Topology, real_health: ConstellationHealth, real_prov) -> None:  # noqa: ANN001
    out = assess_timing_sites(_sites(topo), real_health, real_prov)
    assert [a.timing_site_id for a in out] == ["TS-BUC", "TS-LUX"]
    for a in out:
        assert a.status == TimingStatus.VERIFIED
        assert a.usable_svs == 27
        assert a.label == DataLabel.REAL_RECORDED
        assert a.source_sha256 == real_prov.sha256


def test_assess_sites_unknown(topo: Topology, real_prov) -> None:  # noqa: ANN001
    h = assess_constellation((), AT)
    assert h.status == TimingStatus.UNKNOWN
    out = assess_timing_sites(_sites(topo), h, real_prov)
    assert {a.status for a in out} == {TimingStatus.UNKNOWN}
    assert all(a.reason for a in out)


def test_assess_sites_degraded_simulated(
    topo: Topology, real_health: ConstellationHealth, real_prov  # noqa: ANN001
) -> None:
    h = what_if(real_health, set(real_health.usable[3:]))
    out = assess_timing_sites(_sites(topo), h, real_prov)
    assert {a.status for a in out} == {TimingStatus.DEGRADED}
    assert {a.label for a in out} == {DataLabel.SIMULATED}


def test_integration_degraded_s5(topo: Topology, make_assessment: Mk) -> None:
    s = apply_timing_assessment(
        initial_state(topo), [make_assessment("TS-LUX", TimingStatus.DEGRADED)]
    )
    ev = evaluate_routes(s, BOTH, exclude_degraded=True)
    assert sorted(r.route_id for r in ev.eligible) == [
        "R:GW-BUC:SAT-C:T-EMS-1", "R:GW-BUC:SAT-C:T-MIL-2",
    ]
    assert len(ev.rejected) == 11
    for rej in ev.rejected:
        assert rej.status == RouteStatus.DEGRADED
        assert [(r.code, r.subject) for r in rej.reasons] == [(Reason.TIMING_UNVERIFIED, "TS-LUX")]


def test_integration_unknown(topo: Topology, make_assessment: Mk) -> None:
    s = apply_timing_assessment(
        initial_state(topo), [make_assessment("TS-LUX", TimingStatus.UNKNOWN)]
    )
    ev = evaluate_routes(s, BOTH, exclude_degraded=True)
    assert len(ev.eligible) == 2
    assert len(ev.rejected) == 11
    for rej in ev.rejected:
        assert [r.code for r in rej.reasons] == [Reason.TIMING_UNKNOWN]


def test_integration_verified_no_effect(
    topo: Topology, real_health: ConstellationHealth, real_prov  # noqa: ANN001
) -> None:
    s = apply_timing_assessment(
        initial_state(topo), assess_timing_sites(_sites(topo), real_health, real_prov)
    )
    assert len(evaluate_routes(s, BOTH, True).eligible) == 13
