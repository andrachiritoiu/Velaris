"""Galileo phase 2 geometry: broadcast ephemeris -> ECEF, elevation, per-site visibility."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path

import pytest

from graph.loader import load_topology
from graph.models import TimingSite
from space.galileo import GalNavRecord, assess_constellation, parse_galileo_nav
from space.galileo_cache import read_cached_nav
from space.geometry import (
    WGS84_A,
    elevation_deg,
    geodetic_to_ecef,
    sv_ecef,
    sv_ecef_tk,
    visible_usable,
)

AT = datetime(2026, 11, 27, 12, 0, 0, tzinfo=timezone.utc)
WGS84_B = 6356752.314245


@pytest.fixture(scope="module")
def records() -> tuple[GalNavRecord, ...]:
    text = read_cached_nav(Path("data/galileo")).text
    assert text is not None
    return parse_galileo_nav(text).records


@pytest.fixture(scope="module")
def sites() -> tuple[TimingSite, ...]:
    return load_topology(Path("data/topology_demo.json")).timing_sites


def _latest(records: tuple[GalNavRecord, ...], sv: str) -> GalNavRecord:
    pool = [r for r in records if r.sv == sv and r.toc <= AT and r.data_sources & 0b101]
    return max(pool, key=lambda r: r.toc)


def test_radius_of_usable_svs(records: tuple[GalNavRecord, ...]) -> None:
    usable = assess_constellation(records, AT).usable
    assert usable
    for sv in usable:
        rad_km = math.dist(sv_ecef(_latest(records, sv), AT), (0.0, 0.0, 0.0)) / 1e3
        assert 29_500 <= rad_km <= 29_700, (sv, rad_km)


def test_radius_at_toe_matches_kepler(records: tuple[GalNavRecord, ...]) -> None:
    r = _latest(records, "E11")
    a = r.sqrt_a**2
    m, ek = r.m0, r.m0
    for _ in range(50):
        ek = m + r.e * math.sin(ek)
    expected = a * (1 - r.e * math.cos(ek))
    got = math.dist(sv_ecef_tk(r, 0.0), (0.0, 0.0, 0.0))
    assert abs(got - expected) < 1_000.0


def test_geodetic_known_values() -> None:
    x, y, z = geodetic_to_ecef(0.0, 0.0)
    assert (x, y, z) == pytest.approx((WGS84_A, 0.0, 0.0), abs=1e-6)
    x, y, z = geodetic_to_ecef(0.0, 90.0, 100.0)
    assert (x, y, z) == pytest.approx((0.0, WGS84_A + 100.0, 0.0), abs=1e-6)
    x, y, z = geodetic_to_ecef(90.0, 0.0)
    assert (x, y, z) == pytest.approx((0.0, 0.0, WGS84_B), abs=1e-3)


def test_elevation_zenith_and_below() -> None:
    lat, lon = 49.69, 6.33
    site = geodetic_to_ecef(lat, lon)
    above = geodetic_to_ecef(lat, lon, 20_000_000.0)
    assert elevation_deg(site, lat, lon, above) == pytest.approx(90.0, abs=1e-6)
    antipode = geodetic_to_ecef(-lat, lon + 180.0, 20_000_000.0)
    assert elevation_deg(site, lat, lon, antipode) < 0


def test_visible_counts_per_site(
    records: tuple[GalNavRecord, ...], sites: tuple[TimingSite, ...]
) -> None:
    vis = visible_usable(records, sites, AT)
    assert sorted(vis) == ["TS-BUC", "TS-LUX"]
    usable = set(assess_constellation(records, AT).usable)
    for sid in ("TS-LUX", "TS-BUC"):
        assert 5 <= len(vis[sid]) <= 15
        assert list(vis[sid]) == sorted(vis[sid])
        assert set(vis[sid]) <= usable
    # recorded after sanity checks (radius, Kepler cross-check) passed
    assert vis["TS-BUC"] == ("E02", "E03", "E05", "E08", "E12", "E16", "E25", "E32")
    assert vis["TS-LUX"] == ("E02", "E03", "E08", "E16", "E25", "E32")


def test_mask_monotone_and_deterministic(
    records: tuple[GalNavRecord, ...], sites: tuple[TimingSite, ...]
) -> None:
    a = visible_usable(records, sites, AT)
    assert a == visible_usable(records, tuple(reversed(sites)), AT)
    low = visible_usable(records, sites, AT, mask_deg=0.0)
    for sid in a:
        assert set(a[sid]) <= set(low[sid])


def test_assess_timing_sites_uses_per_site_visibility(
    records: tuple[GalNavRecord, ...], sites: tuple[TimingSite, ...]
) -> None:
    from graph.constants import TimingStatus
    from space.galileo import assess_timing_sites

    at = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)
    h = assess_constellation(records, at)
    vis = visible_usable(records, sites, at)
    out = {a.timing_site_id: a for a in assess_timing_sites(sites, h, None, visible=vis)}
    assert out["TS-BUC"].usable_svs == 8 and out["TS-LUX"].usable_svs == 6
    assert all(a.status == TimingStatus.VERIFIED for a in out.values())
    # a stricter threshold separates the sites: LUX sees fewer satellites than BUC
    strict = {a.timing_site_id: a for a in assess_timing_sites(sites, h, None, min_usable=7, visible=vis)}
    assert strict["TS-BUC"].status == TimingStatus.VERIFIED
    assert strict["TS-LUX"].status == TimingStatus.DEGRADED
