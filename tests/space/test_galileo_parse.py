"""Galileo RINEX parsing, health decoding and constellation assessment."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from graph.constants import DataLabel, TimingStatus
from space.galileo import (  # pyright: ignore[reportMissingImports]
    assess_constellation,
    decode_health,
    parse_galileo_nav,
    sv_usable,
)
from space.galileo_cache import read_cached_nav  # pyright: ignore[reportMissingImports]

DATA = Path("tests/data")
AT = datetime(2026, 11, 27, 12, 0, 0, tzinfo=timezone.utc)


def _recs(name: str):  # noqa: ANN202
    return parse_galileo_nav((DATA / name).read_text())


def test_snippet_records() -> None:
    res = _recs("rinex_snippet.rnx")
    assert [r.sv for r in res.records] == ["E09", "E11", "E18"] or sorted(
        r.sv for r in res.records
    ) == ["E09", "E11", "E18"]
    assert not res.errors


def test_snippet_g06_skipped() -> None:
    res = _recs("rinex_snippet.rnx")
    assert all(r.sv.startswith("E") for r in res.records)


def test_snippet_usability() -> None:
    by = {r.sv: r for r in _recs("rinex_snippet.rnx").records}
    ok, _ = sv_usable(by["E11"])
    assert ok and by["E11"].data_sources == 517 and by["E11"].health == 0
    assert by["E11"].sisa == pytest.approx(3.12)
    ok, reason = sv_usable(by["E09"])
    assert not ok and reason
    assert by["E09"].health == 130
    ok, reason = sv_usable(by["E18"])
    assert not ok and reason
    assert by["E18"].data_sources == 258 and by["E18"].health == 24


def test_snippet_toc() -> None:
    by = {r.sv: r for r in _recs("rinex_snippet.rnx").records}
    assert by["E11"].toc == datetime(2026, 11, 26, 23, 50, tzinfo=timezone.utc)
    assert by["E18"].toc == datetime(2026, 11, 27, 15, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (130, dict(e1b_hs=1, e1b_dvs=0, e5a_hs=0, e5a_dvs=0, e5b_hs=1, e5b_dvs=0)),
        (24, dict(e1b_hs=0, e1b_dvs=0, e5a_hs=1, e5a_dvs=1, e5b_hs=0, e5b_dvs=0)),
        (195, dict(e1b_hs=1, e1b_dvs=1, e5a_hs=0, e5a_dvs=0, e5b_hs=1, e5b_dvs=1)),
        (0, dict(e1b_hs=0, e1b_dvs=0, e5a_hs=0, e5a_dvs=0, e5b_hs=0, e5b_dvs=0)),
    ],
)
def test_decode_health(raw: int, expected: dict[str, int]) -> None:
    h = decode_health(raw)
    for k, v in expected.items():
        assert getattr(h, k) == v, k


def test_corrupt_snippet() -> None:
    res = _recs("rinex_snippet_corrupt.rnx")
    assert len(res.records) == 1 and res.records[0].sv == "E11"
    assert len(res.errors) == 1


@pytest.mark.parametrize("text", ["", "garbage\nnot rinex at all\n\x00\x01", "     3.05 N\n"])
def test_empty_or_garbage(text: str) -> None:
    res = parse_galileo_nav(text)
    assert res.records == ()
    h = assess_constellation(res.records, AT)
    assert h.status == TimingStatus.UNKNOWN
    assert h.usable == ()


def test_real_file_assessment() -> None:
    cached = read_cached_nav(Path("data/galileo"))
    assert cached.text is not None and cached.provenance is not None
    res = parse_galileo_nav(cached.text)
    h = assess_constellation(res.records, AT)
    assert len(h.usable) == 27
    assert len(h.usable) + len(h.unusable) == 30
    assert set(h.unusable) == {"E09", "E14", "E18"}
    assert all(h.unusable.values())
    assert h.label == DataLabel.REAL_RECORDED
    assert h.evaluated_at == AT
    assert list(h.usable) == sorted(h.usable)


def test_stale_record_unusable() -> None:
    from datetime import timedelta

    recs = _recs("rinex_snippet.rnx").records
    e11 = next(r for r in recs if r.sv == "E11")
    h = assess_constellation((e11,), e11.toc + timedelta(hours=4, minutes=1))
    assert h.usable == () and "stale" in h.unusable["E11"]
    h = assess_constellation((e11,), e11.toc + timedelta(hours=1))
    assert h.usable == ("E11",)


def test_fnav_only_sv_uses_fnav() -> None:
    recs = _recs("rinex_snippet.rnx").records
    e18 = next(r for r in recs if r.sv == "E18")
    h = assess_constellation((e18,), e18.toc)
    assert "E18" in h.unusable and "E5a" in h.unusable["E18"]
    healthy_f = e18.model_copy(update={"health": 0})
    h = assess_constellation((healthy_f,), e18.toc)
    assert h.usable == ("E18",)
