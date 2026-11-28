"""Galileo broadcast-navigation parsing and constellation health (pure, phase 1: no geometry)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict

from graph.constants import DataLabel, TimingStatus
from graph.models import TimingSite
from graph.views import TimingAssessment

MAX_AGE = timedelta(hours=4)
_SKIP_8 = frozenset("GCJI")
_SKIP_4 = frozenset("RS")


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class GalNavRecord(_Frozen):
    sv: str
    toc: datetime  # UTC (timezone-aware)
    af0: float
    af1: float
    af2: float
    iodnav: float
    crs: float
    delta_n: float
    m0: float
    cuc: float
    e: float
    cus: float
    sqrt_a: float
    toe: float
    cic: float
    omega0: float
    cis: float
    i0: float
    crc: float
    omega: float
    omega_dot: float
    idot: float
    data_sources: int
    gal_week: float
    sisa: float
    health: int


class SignalHealth(_Frozen):
    e1b_dvs: int
    e1b_hs: int
    e5a_dvs: int
    e5a_hs: int
    e5b_dvs: int
    e5b_hs: int


class NavParseResult(_Frozen):
    records: tuple[GalNavRecord, ...]
    errors: tuple[str, ...]


class ConstellationHealth(_Frozen):
    status: TimingStatus
    usable: tuple[str, ...]
    unusable: dict[str, str]
    label: DataLabel
    evaluated_at: datetime
    data_epoch: str | None = None
    min_usable: int = 4


class Provenance(_Frozen):
    file_name: str
    source_url: str
    retrieved_at: str
    sha256: str
    label: DataLabel
    source_archive: str | None = None


class CachedNav(_Frozen):
    text: str | None
    provenance: Provenance | None
    status: TimingStatus
    reason: str


def _num(s: str) -> float:
    s = s.strip()
    if not s:
        raise ValueError("empty field")
    return float(s.replace("D", "E").replace("d", "e"))


def _fields(line: str, n: int, start: int = 4) -> list[str]:
    return [line[start + 19 * i : start + 19 * (i + 1)] for i in range(n)]


def _parse_record(lines: list[str]) -> GalNavRecord:
    first = lines[0]
    sv = first[0:3]
    toc = datetime(
        int(first[4:8]), int(first[9:11]), int(first[12:14]),
        int(first[15:17]), int(first[18:20]), int(first[21:23]), tzinfo=timezone.utc,
    )
    af = [_num(x) for x in _fields(first, 3, 23)]
    o = [[_num(x) for x in _fields(lines[k], 4)] for k in range(1, 5)]
    b5 = _fields(lines[5], 3)
    idot, ds, week = _num(b5[0]), _num(b5[1]), _num(b5[2])
    b6 = _fields(lines[6], 2)
    sisa, health = _num(b6[0]), _num(b6[1])
    return GalNavRecord(
        sv=sv, toc=toc, af0=af[0], af1=af[1], af2=af[2],
        iodnav=o[0][0], crs=o[0][1], delta_n=o[0][2], m0=o[0][3],
        cuc=o[1][0], e=o[1][1], cus=o[1][2], sqrt_a=o[1][3],
        toe=o[2][0], cic=o[2][1], omega0=o[2][2], cis=o[2][3],
        i0=o[3][0], crc=o[3][1], omega=o[3][2], omega_dot=o[3][3],
        idot=idot, data_sources=int(ds), gal_week=week, sisa=sisa, health=int(health),
    )


def parse_galileo_nav(text: str) -> NavParseResult:
    """Parse Galileo records of a RINEX 3 nav file; other systems are skipped. Never raises."""
    records: list[GalNavRecord] = []
    errors: list[str] = []
    try:
        lines = text.splitlines()
        start = next((i + 1 for i, ln in enumerate(lines) if "END OF HEADER" in ln), None)
        if start is None:
            return NavParseResult(records=(), errors=("no END OF HEADER found",))
        i = start
        while i < len(lines):
            ln = lines[i]
            c = ln[:1]
            if c == "E":
                chunk = lines[i : i + 8]
                try:
                    if len(chunk) < 8:
                        raise ValueError("truncated record")
                    records.append(_parse_record(chunk))
                except (ValueError, IndexError) as exc:
                    errors.append(f"line {i + 1} ({ln[:3]}): {exc}")
                i += 8
            elif c in _SKIP_8:
                i += 8
            elif c in _SKIP_4:
                i += 4
            else:
                i += 1
    except Exception as exc:  # noqa: BLE001 - parser must never raise on bad data
        errors.append(f"unexpected parse failure: {exc}")
    return NavParseResult(records=tuple(records), errors=tuple(errors))


def decode_health(raw: int) -> SignalHealth:
    return SignalHealth(
        e1b_dvs=raw & 1, e1b_hs=(raw >> 1) & 3,
        e5a_dvs=(raw >> 3) & 1, e5a_hs=(raw >> 4) & 3,
        e5b_dvs=(raw >> 6) & 1, e5b_hs=(raw >> 7) & 3,
    )


def _is_inav(r: GalNavRecord) -> bool:
    return bool(r.data_sources & 0b101)


def sv_usable(r: GalNavRecord) -> tuple[bool, str]:
    if r.sisa == 255:
        return False, "SISA NAPA (255)"
    h = decode_health(r.health)
    if _is_inav(r):
        sigs = {"E1B": (h.e1b_hs, h.e1b_dvs), "E5b": (h.e5b_hs, h.e5b_dvs)}
    elif r.data_sources & 0b10:
        sigs = {"E5a": (h.e5a_hs, h.e5a_dvs)}
    else:
        return False, f"unknown data source {r.data_sources}"
    bad = [f"{n} HS={hs} DVS={dvs}" for n, (hs, dvs) in sigs.items() if hs or dvs]
    if bad:
        return False, "signal unhealthy: " + ", ".join(bad)
    return True, "healthy"


def _status(usable: int, total: int, min_usable: int) -> TimingStatus:
    if total == 0:
        return TimingStatus.UNKNOWN
    return TimingStatus.DEGRADED if usable < min_usable else TimingStatus.VERIFIED


def assess_constellation(
    recs: Sequence[GalNavRecord], at: datetime, min_usable: int = 4
) -> ConstellationHealth:
    chosen: dict[str, GalNavRecord] = {}
    for sv in sorted({r.sv for r in recs}):
        cand = [r for r in recs if r.sv == sv and r.toc <= at]
        inav = [r for r in cand if _is_inav(r)]
        pool = inav or cand
        if pool:
            chosen[sv] = max(pool, key=lambda r: r.toc)
    usable: list[str] = []
    unusable: dict[str, str] = {}
    for sv, r in chosen.items():
        ok, reason = sv_usable(r)
        if ok and at - r.toc > MAX_AGE:
            ok, reason = False, f"stale: record age {at - r.toc} > 4 h"
        if ok:
            usable.append(sv)
        else:
            unusable[sv] = reason
    epoch = max((r.toc for r in chosen.values()), default=None)
    return ConstellationHealth(
        status=_status(len(usable), len(chosen), min_usable),
        usable=tuple(usable), unusable=unusable, label=DataLabel.REAL_RECORDED,
        evaluated_at=at, data_epoch=epoch.isoformat() if epoch else None, min_usable=min_usable,
    )


def what_if(h: ConstellationHealth, unhealthy: set[str]) -> ConstellationHealth:
    bad = {sv for sv in h.usable if sv in unhealthy}
    usable = tuple(sv for sv in h.usable if sv not in bad)
    unusable = dict(h.unusable)
    unusable.update({sv: "what-if: marked unhealthy" for sv in sorted(bad)})
    return h.model_copy(update={
        "usable": usable, "unusable": unusable, "label": DataLabel.SIMULATED,
        "status": _status(len(usable), len(unusable) + len(usable), h.min_usable),
    })


def assess_timing_sites(
    sites: Sequence[TimingSite], h: ConstellationHealth, prov: Provenance | None,
    min_usable: int = 4,
    visible: Mapping[str, Sequence[str]] | None = None,
) -> list[TimingAssessment]:
    """Per-site verdict. Without ``visible`` (phase 1) every site gets the
    constellation-wide count; with ``visible`` (site id -> usable SVs above the
    elevation mask, from space.geometry.visible_usable) each site is judged on
    what it can actually see."""

    def verdict(n: int, what: str) -> tuple[TimingStatus, str]:
        if h.status == TimingStatus.UNKNOWN:
            return TimingStatus.UNKNOWN, "no usable Galileo navigation data"
        if n < min_usable:
            return TimingStatus.DEGRADED, f"only {n} {what} (< {min_usable})"
        return TimingStatus.VERIFIED, f"{n} {what} (>= {min_usable})"

    out: list[TimingAssessment] = []
    for s in sorted(sites, key=lambda s: s.id):
        if visible is None:
            n, what = len(h.usable), "usable Galileo SVs"
        else:
            n, what = len(visible.get(s.id, ())), "usable Galileo SVs in view"
        status, reason = verdict(n, what)
        out.append(TimingAssessment(
            timing_site_id=s.id, status=status,
            usable_svs=None if status == TimingStatus.UNKNOWN else n,
            reason=reason, label=h.label, data_epoch=h.data_epoch,
            source_sha256=prov.sha256 if prov else None,
        ))
    return out
