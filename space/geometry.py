"""Galileo phase 2 geometry (pure): broadcast ephemeris -> ECEF, site elevation, per-site visibility.

Algorithm: Galileo OS SIS ICD §5.1.1 (identical to IS-GPS-200 Table 20-IV).
Time: RINEX Galileo week numbers are aligned with GPS weeks (epoch 1980-01-06) and GST is aligned
with GPS time. Evaluation instants are taken on the same scale as GalNavRecord.toc (the RINEX epoch,
i.e. GST, which the parser tags as UTC), so no leap-second offset is applied (<= 18 s, ~0.1 deg elev).
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime, timezone

from graph.models import TimingSite
from space.galileo import GalNavRecord, assess_constellation

MU = 3.986004418e14  # m^3/s^2 (Galileo)
OMEGA_E = 7.2921151467e-5  # rad/s
WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
WGS84_E2 = WGS84_F * (2 - WGS84_F)
WEEK_S = 604800.0
HALF_WEEK_S = 302400.0
_GPS_EPOCH = datetime(1980, 1, 6, tzinfo=timezone.utc)

Vec3 = tuple[float, float, float]


def _gst_week_sow(t: datetime) -> tuple[int, float]:
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    s = (t - _GPS_EPOCH).total_seconds()
    week = int(s // WEEK_S)
    return week, s - week * WEEK_S


def _tk(r: GalNavRecord, t: datetime) -> float:
    week, sow = _gst_week_sow(t)
    tk = (week - int(round(r.gal_week))) * WEEK_S + sow - r.toe
    # week crossover: bring into ±302400 s
    while tk > HALF_WEEK_S:
        tk -= WEEK_S
    while tk < -HALF_WEEK_S:
        tk += WEEK_S
    return tk


def _kepler(m: float, e: float) -> float:
    ek = m
    for _ in range(30):
        d = (ek - e * math.sin(ek) - m) / (1 - e * math.cos(ek))
        ek -= d
        if abs(d) < 1e-14:
            break
    return ek


def sv_ecef_tk(r: GalNavRecord, tk: float) -> Vec3:
    """ECEF position (m) at tk seconds from toe."""
    a = r.sqrt_a**2
    n = math.sqrt(MU / a**3) + r.delta_n
    ek = _kepler(r.m0 + n * tk, r.e)
    vk = math.atan2(math.sqrt(1 - r.e**2) * math.sin(ek), math.cos(ek) - r.e)
    phi = vk + r.omega
    s2, c2 = math.sin(2 * phi), math.cos(2 * phi)
    u = phi + r.cus * s2 + r.cuc * c2
    rad = a * (1 - r.e * math.cos(ek)) + r.crs * s2 + r.crc * c2
    inc = r.i0 + r.idot * tk + r.cis * s2 + r.cic * c2
    xp, yp = rad * math.cos(u), rad * math.sin(u)
    om = r.omega0 + (r.omega_dot - OMEGA_E) * tk - OMEGA_E * r.toe
    co, so, ci = math.cos(om), math.sin(om), math.cos(inc)
    return (xp * co - yp * ci * so, xp * so + yp * ci * co, yp * math.sin(inc))


def sv_ecef(r: GalNavRecord, t: datetime) -> Vec3:
    return sv_ecef_tk(r, _tk(r, t))


def geodetic_to_ecef(lat_deg: float, lon_deg: float, h_m: float = 0.0) -> Vec3:
    lat, lon = math.radians(lat_deg), math.radians(lon_deg)
    sl, cl = math.sin(lat), math.cos(lat)
    n = WGS84_A / math.sqrt(1 - WGS84_E2 * sl * sl)
    return (
        (n + h_m) * cl * math.cos(lon),
        (n + h_m) * cl * math.sin(lon),
        (n * (1 - WGS84_E2) + h_m) * sl,
    )


def elevation_deg(site_ecef: Vec3, site_lat: float, site_lon: float, sv: Vec3) -> float:
    lat, lon = math.radians(site_lat), math.radians(site_lon)
    dx, dy, dz = (sv[i] - site_ecef[i] for i in range(3))
    sl, cl, so, co = math.sin(lat), math.cos(lat), math.sin(lon), math.cos(lon)
    east = -so * dx + co * dy
    north = -sl * co * dx - sl * so * dy + cl * dz
    up = cl * co * dx + cl * so * dy + sl * dz
    return math.degrees(math.atan2(up, math.hypot(east, north)))


def _chosen(records: Sequence[GalNavRecord], at: datetime) -> dict[str, GalNavRecord]:
    """Same selection rule as galileo.assess_constellation: latest I/NAV with toc <= at, else F/NAV."""
    out: dict[str, GalNavRecord] = {}
    for sv in sorted({r.sv for r in records}):
        cand = [r for r in records if r.sv == sv and r.toc <= at]
        pool = [r for r in cand if r.data_sources & 0b101] or cand
        if pool:
            out[sv] = max(pool, key=lambda r: r.toc)
    return out


def visible_usable(
    records: Sequence[GalNavRecord], sites: Sequence[TimingSite], at: datetime,
    mask_deg: float = 10.0,
) -> dict[str, tuple[str, ...]]:
    usable = assess_constellation(records, at).usable
    chosen = _chosen(records, at)
    pos = {sv: sv_ecef(chosen[sv], at) for sv in usable}
    out: dict[str, tuple[str, ...]] = {}
    for s in sorted(sites, key=lambda s: s.id):
        site = geodetic_to_ecef(s.lat, s.lon)
        out[s.id] = tuple(
            sv for sv in sorted(pos) if elevation_deg(site, s.lat, s.lon, pos[sv]) >= mask_deg
        )
    return out
