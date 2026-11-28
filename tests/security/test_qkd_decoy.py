"""Tests for the EMULATED decoy-state BB84 mode and the PNS attack demo."""
import dataclasses
import math
import time

import pytest
from pydantic import ValidationError

from security import qkd_emulator as qe
from security.qkd_channel import ChannelModel, DecoyConfig, link_budget
from security.qkd_emulator import QKDLink, QKDLinkConfig

SEEDS = range(1, 21)


def mk(seed: int, el: float = 30.0, pns: bool = False, **dec: object) -> QKDLink:
    cfg = QKDLinkConfig(
        link_id="S1", endpoint_a="SAT", endpoint_b="OGS", seed=seed,
        channel=ChannelModel(), decoy=DecoyConfig(**dec),  # type: ignore[arg-type]
    )
    link = QKDLink(cfg)
    link.elevation_deg = el
    link.pns_attack = pns
    return link


def run(seeds: range = SEEDS, **kw: object) -> list[qe.RoundResult]:
    return [mk(s, **kw).run_round() for s in seeds]  # type: ignore[arg-type]


def test_validation() -> None:
    with pytest.raises(ValidationError):
        QKDLinkConfig(link_id="L", endpoint_a="A", endpoint_b="B", decoy=DecoyConfig())
    with pytest.raises(ValidationError):
        DecoyConfig(nu=0.5, mu=0.5)
    with pytest.raises(ValidationError):
        DecoyConfig(p_mu=0.6)
    with pytest.raises(ValidationError):
        DecoyConfig(p_mu=0.9, p_nu=0.1, p_vac=0.0)
    assert DecoyConfig(p_mu=0.9, p_nu=0.1, p_vac=0.0, estimator="naive").p_vac == 0.0


def test_decoy_none_unchanged_by_pns_toggle() -> None:
    for s in range(1, 6):
        for ch in (None, ChannelModel()):
            a = QKDLink(QKDLinkConfig(link_id="L", endpoint_a="A", endpoint_b="B", seed=s,
                                      channel=ch), auth_psk=bytes(32))
            b = QKDLink(QKDLinkConfig(link_id="L", endpoint_a="A", endpoint_b="B", seed=s,
                                      channel=ch), auth_psk=bytes(32))
            b.pns_attack = True
            ra, rb = a.run_round(), b.run_round()
            assert ra == rb and ra.gain_signal is None and ra.pns_tagged_fraction is None


def test_formulas_hand_computed() -> None:
    # eta = 0.1, Y0 = 0.01, e_d = 0.02, lam = 0.5, honest
    q, e = qe._decoy_gain(0.5, 0.1, 0.01, 0.02, None, 0.3)
    hit = 1 - math.exp(-0.05)
    assert q == pytest.approx(0.01 + 0.99 * hit, rel=1e-12)
    assert q == pytest.approx(0.058283, abs=1e-6)  # 0.01 + 0.99 * 0.048771
    assert e == pytest.approx((0.005 + 0.02 * 0.99 * hit) / q, rel=1e-12)
    assert qe._decoy_gain(0.0, 0.1, 0.01, 0.02, None, 0.3) == (pytest.approx(0.01), 0.5)
    # S(0.5) with eta_B = 0.3: 0.393469 - 0.606531 * (e^0.35 - 1)/0.7 = 0.030358
    assert qe._pns_s(0.5, 0.3) == pytest.approx(0.030359, abs=2e-6)
    # Q1^L etc. from Eqs. 34-37 at a fixed input
    dec = DecoyConfig()
    y1, q1, e1 = qe._decoy_estimate(dec, 0.01, 0.0021, 1e-6, 0.012)
    exp_y1 = 0.5 / (0.05 - 0.01) * (
        0.0021 * math.exp(0.1) - 0.01 * math.exp(0.5) * 0.04 - 0.96 * 1e-6
    )
    assert y1 == pytest.approx(exp_y1, rel=1e-12) and y1 == pytest.approx(0.020755, abs=1e-6)
    assert q1 == pytest.approx(0.5 * math.exp(-0.5) * y1, rel=1e-12)
    assert e1 == pytest.approx((0.012 * 0.0021 * math.exp(0.1) - 5e-7) / (0.1 * y1), rel=1e-12)
    assert qe._decoy_estimate(dec, 0.01, 1e-5, 1e-6, 0.3)[0] < 0
    # non-positive e1 numerator (E_nu = 0 with Q_0 > 0) is a failure, not e1 = 0
    assert qe._decoy_estimate(dec, 0.01, 0.0021, 1e-4, 0.0) == (0.0, 0.0, 0.5)
    # honest gain matches today's link budget
    b = link_budget(ChannelModel(), 30.0, False)
    q30, e30 = qe._decoy_gain(1.0, b.eta, b.p_dark, 0.01, None, 0.3)
    assert q30 == pytest.approx(b.p_det, rel=1e-3) and e30 == pytest.approx(b.qber_model, rel=2e-2)


def test_honest_decoy_keys() -> None:
    rs = run()
    eta = link_budget(ChannelModel(), 30.0, False).eta
    e1s = []
    for r in rs:
        assert not r.aborted and r.final_key_bits >= 256
        assert r.y1_lower is not None and r.q1_lower is not None and r.e1_upper is not None
        assert r.gain_signal is not None
        assert 0.90 <= r.y1_lower / eta <= 1.00
        assert 0.54 <= r.q1_lower / r.gain_signal <= 0.62
        assert 0.003 <= r.e1_upper <= 0.03
        assert abs(r.gain_signal / 2.19e-4 - 1) < 0.02
        assert r.pns_tagged_fraction is None and r.detections > 0
        assert "q1_lower" in repr(r) and "keys_a" not in repr(r)
        e1s.append(r.e1_upper)
    assert 0.009 <= sum(e1s) / len(e1s) <= 0.018
    assert 2.5 <= sum(len(r.keys_a) for r in rs) / len(rs) <= 5


@pytest.mark.parametrize("el", [30.0, 90.0])
def test_pns_caught_by_decoy(el: float) -> None:
    honest = run(el=el)
    atk = run(el=el, pns=True)
    fails = 0
    for h, a in zip(honest, atk):
        assert h.gain_signal and a.gain_signal and h.gain_decoy and a.gain_decoy
        assert abs(a.gain_signal / h.gain_signal - 1) < 0.02
        assert a.qber_estimate is not None and a.qber_estimate <= 0.025
        assert a.gain_decoy < 0.35 * h.gain_decoy
        if a.abort_reason == "decoy_estimate_failed":
            fails += 1
            assert a.y1_lower is not None and a.y1_lower <= 0 and a.leak_ec_bits == 0
            assert a.keys_a == [] and a.pns_tagged_fraction is not None
        else:
            assert a.keys_a == []
    assert fails >= 19
    assert sum(len(a.keys_a) for a in atk) <= 0.1 * sum(len(h.keys_a) for h in honest)


def test_pns_naive_is_the_documented_vulnerability() -> None:
    honest = run(estimator="naive")
    atk = run(estimator="naive", pns=True)
    for h, a in zip(honest, atk):
        assert not a.aborted and len(a.keys_a) >= 5
        assert abs(len(a.keys_a) - len(h.keys_a)) <= 1
        assert a.qber_estimate is not None and a.qber_estimate < 0.025
        assert a.pns_tagged_fraction is not None and a.pns_tagged_fraction >= 0.99
        assert a.gain_decoy is None


def test_determinism_and_draw_order() -> None:
    a, b = mk(3).run_round(), mk(3).run_round()
    assert a == b and a.keys_a == b.keys_a
    assert dataclasses.asdict(a) == dataclasses.asdict(b)
    ra = mk(7)
    rb = mk(7, pns=True)
    ca = ra._decoy_round(qe.random.Random(5), ra.config.decoy, ChannelModel(),  # type: ignore[arg-type]
                         link_budget(ChannelModel(), 30.0, False))
    cb = rb._decoy_round(qe.random.Random(5), rb.config.decoy, ChannelModel(),  # type: ignore[arg-type]
                         link_budget(ChannelModel(), 30.0, False))
    assert (ca.n_mu, ca.n_nu, ca.n_0) == (cb.n_mu, cb.n_nu, cb.n_0)
    assert ca.n_mu + ca.n_nu + ca.n_0 == 10**9


def test_mitm_decoy_stats_and_no_auth_rotation() -> None:
    psk = bytes(range(32))
    link = QKDLink(mk(4).config, auth_psk=psk)
    link.mitm_classical = True
    link.mitm_field = "decoy_stats"
    r = link.run_round()
    assert r.abort_reason == "auth_failed" and r.keys_a == []
    # decoy_estimate_failed does not rotate the authentication keys either
    atk = mk(4, pns=True)
    atk.rebootstrap_auth(psk)
    assert atk.run_round().abort_reason == "decoy_estimate_failed"
    assert atk._auth_key_a == psk and atk._auth_key_b == psk


def test_transcript_binds_decoy_stats() -> None:
    kw: dict[str, object] = dict(
        link_id="L", round_id=1, endpoint_a="A", endpoint_b="B", a_bases=[0], b_bases=[1],
        sample=[(0, 1, 1)], qber=0.02, leak=1, ec_digest=bytes(32), pa_seed=b"\x01",
    )
    legacy = bytes(qe._build_transcript(**kw))  # type: ignore[arg-type]
    a = bytes(qe._build_transcript(decoy_stats=bytes(64), **kw))  # type: ignore[arg-type]
    b = bytes(qe._build_transcript(decoy_stats=b"\x01" + bytes(63), **kw))  # type: ignore[arg-type]
    assert a.startswith(legacy) and len({legacy, a, b}) == 3


def test_runtime() -> None:
    t = time.perf_counter()
    mk(1).run_round()
    mk(2, pns=True).run_round()
    assert (time.perf_counter() - t) / 2 < 0.5


def test_negative_e1_numerator_aborts(monkeypatch: pytest.MonkeyPatch) -> None:
    orig = qe._decoy_estimate

    def noisy(dec: DecoyConfig, q_mu: float, q_nu: float, q_0: float, e_nu: float):  # type: ignore[no-untyped-def]
        return orig(dec, q_mu, q_nu, q_0, 0.0 if q_0 > 0 else e_nu)

    monkeypatch.setattr(qe, "_decoy_estimate", noisy)
    r = mk(2).run_round()
    assert r.abort_reason == "decoy_estimate_failed" and r.keys_a == [] and r.leak_ec_bits == 0
