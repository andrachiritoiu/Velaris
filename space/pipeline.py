"""I/O entry point: apply the REAL recorded Galileo timing assessment to a network state.

cache (sha-checked) -> parse -> constellation health -> per-site visibility ->
TimingAssessment per timing site -> graph.incidents.apply_timing_assessment.

Never fetches from the network. Any cache/parse problem yields UNKNOWN timing
(fail-safe: gateways DEGRADED with reason TIMING_UNKNOWN), never invented data.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from graph.incidents import apply_timing_assessment
from graph.views import NetworkState, TimingAssessment
from space.galileo import assess_constellation, assess_timing_sites, parse_galileo_nav
from space.galileo_cache import read_cached_nav
from space.geometry import visible_usable

DEFAULT_GALILEO_DIR = Path("data/galileo")
# Evaluation instant inside the cached file's day (2026-11-27, day 331); see docs/galileo_provenance.md
DEFAULT_EPOCH = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)


def real_timing_assessments(
    s: NetworkState,
    galileo_dir: Path = DEFAULT_GALILEO_DIR,
    at: datetime = DEFAULT_EPOCH,
    min_usable: int = 4,
    use_geometry: bool = True,
) -> list[TimingAssessment]:
    sites = s.topology.timing_sites
    cached = read_cached_nav(galileo_dir)
    records = parse_galileo_nav(cached.text).records if cached.text is not None else ()
    health = assess_constellation(records, at)
    visible = visible_usable(records, sites, at) if (use_geometry and records) else None
    out = assess_timing_sites(sites, health, cached.provenance, min_usable=min_usable, visible=visible)
    if cached.text is None:  # keep the cache failure reason visible to operators
        out = [a.model_copy(update={"reason": f"{a.reason}; cache: {cached.reason}"}) for a in out]
    return out


def with_real_timing(
    s: NetworkState,
    galileo_dir: Path = DEFAULT_GALILEO_DIR,
    at: datetime = DEFAULT_EPOCH,
    min_usable: int = 4,
    use_geometry: bool = True,
) -> NetworkState:
    return apply_timing_assessment(
        s, real_timing_assessments(s, galileo_dir, at, min_usable, use_geometry)
    )
