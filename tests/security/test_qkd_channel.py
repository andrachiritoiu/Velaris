"""Tests for the physical LEO downlink channel model (EMULATED QKD)."""
import random
import statistics

import pytest

from security import qkd_emulator as qe
from security.qkd_channel import ChannelModel, PassSchedule, link_budget
from security.qkd_emulator import QKDLink, QKDLinkConfig


def mkc(seed: int, el: float | None = 30.0, daylight: bool = False, **ch: object) -> QKDLink:
    cfg = QKDLinkConfig(
        link_id="S1", endpoint_a="SAT", endpoint_b="OGS", seed=seed,
        channel=ChannelModel(**ch),  # type: ignore[arg-type]
    )
    link = QKDLink(cfg)
    link.elevation_deg = el
    link.daylight = daylight
    return link


def test_channel_none_unchanged() -> None:
    for s in range(1, 6):
        for eve in (False, True):
            a = QKDLink(QKDLinkConfig(link_id="L", endpoint_a="A", endpoint_b="B", seed=s))
            a.eavesdropper = eve
            r = a.run_round()
            assert (r.detections, r.simulated_detections, r.eta_db) == (0, 0, None)
            assert r.raw_bits == 8192


def test_link_budget_numbers() -> None:
    b = link_budget(ChannelModel(), 30.0, False)
    assert abs(b.slant_km - 993) < 2 and abs(b.eta_db - 33.6) < 0.2
    assert abs(b.qber_model - 0.0111) < 0.0005 and abs(b.p_det - 4.37e-4) < 2e-5
    assert abs(link_budget(ChannelModel(), 90.0, False).slant_km - 550) < 0.5
    assert abs(link_budget(ChannelModel(), 10.0, False).slant_km - 1815) < 3
    m = ChannelModel(altitude_km=550, tx_aperture_m=0.3, rx_aperture_m=1.0, divergence_urad=10)
    # Micius geometry at 1200 km slant: 90 deg at 1200 km altitude
    g = link_budget(m.model_copy(update={"altitude_km": 1200.0}), 90.0, False)
    assert abs(g.geo_db - 21.8) < 0.3
    day = link_budget(ChannelModel(), 30.0, True)
    assert abs(day.qber_model - 0.0315) < 0.002
    hz = link_budget(ChannelModel(atmosphere="haze"), 10.0, False)
    assert abs(hz.eta_db - 49.6) < 0.3 and abs(hz.qber_model - 0.0514) < 0.003


def test_clear_night_30deg() -> None:
    qs, keys = [], []
    for s in range(1, 21):
        r = mkc(s).run_round()
        assert not r.aborted and r.raw_bits == 10**9
        assert abs(r.detections - 4.37e5) < 0.01 * 4.37e5
        assert r.simulated_detections == 8192 and r.eta_db is not None
        assert r.qber_estimate is not None and 0 <= r.qber_estimate <= 0.025
        assert len(r.keys_a) >= 4
        qs.append(r.qber_estimate)
        keys.append(len(r.keys_a))
    assert 0.007 <= statistics.mean(qs) <= 0.016


def test_haze_10deg_worse() -> None:
    qs, keys = [], []
    for s in range(1, 21):
        r = mkc(s, 10.0, atmosphere="haze").run_round()
        assert not r.aborted or r.abort_reason in {
            "qber_above_threshold", "insufficient_key_material"}
        assert r.eta_db is not None and abs(r.eta_db - 49.6) < 0.3
        if r.qber_estimate is not None:
            qs.append(r.qber_estimate)
        keys.append(len(r.keys_a))
    assert 0.035 <= statistics.mean(qs) <= 0.07
    clear = statistics.mean(len(mkc(s).run_round().keys_a) for s in range(1, 21))
    assert statistics.mean(keys) < clear


@pytest.mark.parametrize(
    "el,atm", [(30.0, "cloud"), (90.0, "cloud"), (5.0, "clear"), (None, "clear")]
)
def test_link_offline_no_rotation(el: float | None, atm: str) -> None:
    link = mkc(1, el, atmosphere=atm)
    ka, kb = link._auth_key_a, link._auth_key_b
    r = link.run_round()
    assert r.aborted and r.abort_reason == "link_offline" and r.raw_bits == 0
    assert r.keys_a == [] and (link._auth_key_a, link._auth_key_b) == (ka, kb)


def test_day_30deg() -> None:
    rs = [mkc(s, daylight=True).run_round() for s in range(1, 11)]
    qs = [r.qber_estimate for r in rs if r.qber_estimate is not None]
    assert 0.02 <= statistics.mean(qs) <= 0.045
    assert sum(len(r.keys_a) for r in rs) > 0


def test_pass_schedule() -> None:
    ps = PassSchedule(start_s=100.0, max_elevation_deg=60.0)
    assert abs(ps.duration_s - 469) < 3
    half = ps.duration_s / 2
    assert abs((ps.elevation_at(100 + half) or 0) - 60) < 0.01
    assert abs((ps.elevation_at(100.0) or 0) - 10) < 0.1
    assert abs((ps.elevation_at(100 + ps.duration_s) or 0) - 10) < 0.1
    assert ps.elevation_at(50.0) is None and ps.elevation_at(100 + ps.duration_s + 1) is None
    assert abs(PassSchedule(start_s=0, max_elevation_deg=90).duration_s - 476) < 3
    assert abs(PassSchedule(start_s=0, max_elevation_deg=30).duration_s - 420) < 3


def test_pass_keys_rise_and_fall() -> None:
    ps = PassSchedule(start_s=0.0, max_elevation_deg=60.0)
    link = mkc(7)
    per: dict[float, int] = {}
    det: dict[float, int] = {}
    proj: dict[float, int] = {}
    total = 0
    t = 0.0
    while t <= ps.duration_s + 20:
        link.elevation_deg = ps.elevation_at(t)
        link.daylight = ps.daylight
        r = link.run_round()
        n = len(r.keys_a)
        total += n
        per[t] = n
        det[t] = r.detections
        proj[t] = r.projected_key_bits
        t += 10.0
    assert total > 0
    mid = ps.duration_s / 2
    centre = [v for k, v in per.items() if abs(k - mid) <= 30]
    edge = [v for k, v in per.items() if abs(abs(k - mid) - 200) <= 30]
    # simulated keys saturate at the 8192-qubit cap; the underlying detections rise then fall
    assert statistics.mean(centre) >= statistics.mean(edge) - 1.5
    dc = [v for k, v in det.items() if abs(k - mid) <= 30]
    de = [v for k, v in det.items() if abs(abs(k - mid) - 200) <= 30]
    assert statistics.mean(dc) > statistics.mean(de) > 0
    tm = min(proj, key=lambda k: abs(k - mid))
    assert proj[tm] > proj[20.0] and proj[tm] > proj[max(k for k in proj if k < ps.duration_s - 10)]
    assert per[max(per)] == 0 and det[max(per)] == 0  # after the pass: offline


def test_exact_lossy_mode() -> None:
    rng = random.Random(3)
    bits = [rng.getrandbits(1) for _ in range(4096)]
    states = qe._channel_lossy(rng, bits, bits, 0.5, 0.01)
    frac = sum(1 for x in states if x is None) / 4096
    assert abs(frac - 0.5) < 0.03
    link = mkc(2, source_rate_hz=4096.0)
    r = link.run_round()
    assert r.raw_bits == 4096 and r.simulated_detections == 4096 and r.detections <= 4096


def test_draw_detections_branches() -> None:
    rng = random.Random(1)
    assert 0 <= qe._draw_detections(rng, 1000, 0.001) <= 1000
    assert abs(qe._draw_detections(rng, 10**6, 0.01) - 10**4) < 500


def test_projected_key_bits() -> None:
    clear = mkc(1).run_round()
    haze = mkc(1, 10.0, atmosphere="haze").run_round()
    assert clear.projected_key_bits > haze.projected_key_bits
    assert clear.projected_key_bits == clear.final_key_bits * clear.detections // 8192
    plain = QKDLink(QKDLinkConfig(link_id="L", endpoint_a="A", endpoint_b="B", seed=1)).run_round()
    assert plain.projected_key_bits == plain.final_key_bits > 0
    assert "projected_key_bits=" in repr(plain)
