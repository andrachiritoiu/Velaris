"""Tests for the BB84-lite QKD emulator."""
import hashlib
import hmac
import math
import random
import statistics
import time

import pytest
from pydantic import ValidationError

from security import qkd_emulator as qe
from security.qkd_emulator import _privacy_amplify, QKDLink, QKDLinkConfig, _cascade, _error_correct, _h


def mk(seed: int | None = 0, **kw: object) -> QKDLink:
    return QKDLink(QKDLinkConfig(link_id="L1", endpoint_a="A", endpoint_b="B", seed=seed, **kw))  # type: ignore[arg-type]


def test_no_eve_stats_and_keys() -> None:
    lens = []
    for s in range(20):
        r = mk(s).run_round()
        assert not r.aborted
        assert r.qber_estimate is not None and 0.005 <= r.qber_estimate <= 0.045
        assert 3900 <= r.sifted_bits <= 4300
        assert abs(r.sample_bits - round(0.2 * r.sifted_bits)) <= 1
        assert r.keys_a == r.keys_b and r.keys_a is not r.keys_b
        assert 6 <= len(r.keys_a) <= 10
        assert 450 <= r.leak_ec_bits <= 800
        assert all(len(k) == 32 for _, k in r.keys_a)
        ids = [i for i, _ in r.keys_a]
        assert len(set(ids)) == len(ids)
        assert r.final_key_bits % 256 == 0
        lens.append(len(r.keys_a))
    assert 7 <= sum(lens) / len(lens) <= 9


def test_eve_aborts() -> None:
    qs = []
    for s in range(20):
        link = mk(s)
        link.eavesdropper = True
        r = link.run_round()
        assert r.aborted and r.abort_reason == "qber_above_threshold"
        assert r.qber_estimate is not None and 0.20 <= r.qber_estimate <= 0.32
        assert r.keys_a == [] and r.keys_b == []
        qs.append(r.qber_estimate)
    assert 0.24 <= sum(qs) / len(qs) <= 0.28


def test_offline() -> None:
    link = mk(1)
    link.online = False
    r1, r2 = link.run_round(), link.run_round()
    assert r1.aborted and r1.abort_reason == "link_offline"
    assert r1.keys_a == [] and r1.qber_estimate is None
    assert (r1.round_id, r2.round_id) == (1, 2)


def test_determinism() -> None:
    a, b = mk(5), mk(5)
    ra = [a.run_round() for _ in range(3)]
    rb = [b.run_round() for _ in range(3)]
    assert ra == rb
    assert mk(6).run_round().keys_a != ra[0].keys_a
    assert ra[0].keys_a != ra[1].keys_a
    assert mk(None).run_round().keys_a != mk(None).run_round().keys_a


def test_key_id_format() -> None:
    r = mk(3).run_round()
    assert [i for i, _ in r.keys_a] == [f"L1:r1:k{i}" for i in range(len(r.keys_a))]


def test_zero_and_high_error() -> None:
    r = mk(2, channel_error_rate=0.0).run_round()
    assert r.qber_estimate == 0.0 and 100 <= r.leak_ec_bits <= 115
    assert 10 <= len(r.keys_a) <= 14
    # At e=0.10 the sampled QBER fluctuates (std ~0.01): abort is near-certain, not absolute.
    rs = [mk(s, channel_error_rate=0.10).run_round() for s in range(20)]
    aborted = [r for r in rs if r.aborted]
    assert len(aborted) >= 17
    assert {r.abort_reason for r in aborted} <= {"qber_above_threshold", "insufficient_key_material"}
    assert all(len(r.keys_a) <= 1 for r in rs)


def test_repr_hides_keys() -> None:
    r = mk(4).run_round()
    assert r.keys_a
    for text in (repr(r), str(r)):
        assert "n_keys=" in text
        assert all(k.hex() not in text and repr(k) not in text for _, k in r.keys_a)


def test_config_validation() -> None:
    base = dict(link_id="L", endpoint_a="A", endpoint_b="B")
    for bad in (
        dict(endpoint_b="A"), dict(link_id=""), dict(qubits_per_round=0),
        dict(channel_error_rate=0.5), dict(sample_fraction=1.0), dict(sample_fraction=0.0),
        dict(qber_abort_threshold=0.0), dict(key_size_bytes=0),
    ):
        with pytest.raises(ValidationError):
            QKDLinkConfig(**{**base, **bad})  # type: ignore[arg-type]


def test_exact_key_length() -> None:
    for s in range(10):
        r = mk(s).run_round()
        assert not r.aborted and r.qber_estimate is not None
        n_kept = r.sifted_bits - r.sample_bits
        assert r.leak_ec_bits >= qe.EC_VERIFY_BITS
        n_final = math.floor(n_kept * (1 - _h(r.qber_estimate)) - r.leak_ec_bits - 64)
        assert len(r.keys_a) == (max(n_final, 0) - 256) // 256  # one block feeds auth


def test_insufficient_sample() -> None:
    r = mk(1, qubits_per_round=256, sample_fraction=0.001).run_round()
    assert r.aborted and r.abort_reason == "insufficient_sample"
    assert r.keys_a == [] and r.keys_b == []
    assert r.qber_estimate is None and r.sample_bits == 0


def _synth(s: int, q: float, n: int = 3277) -> tuple[random.Random, list[int], list[int], float]:
    rng = random.Random(s)
    a = [rng.getrandbits(1) for _ in range(n)]
    b = [x ^ (rng.random() < q) for x in a]
    qest = sum(rng.random() < q for _ in range(819)) / 819
    return rng, a, b, qest


@pytest.mark.parametrize("q", [0.01, 0.02, 0.03, 0.05])
def test_cascade_corrects_and_efficiency(q: float) -> None:
    ok = 0
    fs = []
    for s in range(100):
        rng, a, b, qest = _synth(s, q)
        try:
            out, leak, _ = _error_correct(rng, a, b, qest)
        except qe.QKDECVerificationError:
            continue
        ok += out == a
        fs.append((leak - qe.EC_VERIFY_BITS) / (len(a) * _h(q)))
    assert ok >= 99
    assert 1.05 <= statistics.median(fs) <= 1.25


def test_cascade_leak_accounting() -> None:
    a = [random.Random(7).getrandbits(1) for _ in range(3277)]
    out, leak, _ = _cascade(random.Random(1), a, list(a), 0.02)
    assert out == a and leak == 173  # 4 passes of ceil(3277/k), k = 36..288
    b = list(a)
    b[0] ^= 1
    out, leak, _ = _cascade(random.Random(1), a, b, 0.02)
    assert out == a and leak == 178  # 173 + 5 BINARY steps (spec check 3)
    out2, leak2, _ = _error_correct(random.Random(1), a, b, 0.02)
    assert out2 == a and leak2 == leak + 64
    assert _cascade(random.Random(1), a, list(a), 0.0)[1] == 44


def test_ec_verification_failure_aborts(monkeypatch: pytest.MonkeyPatch) -> None:
    def bad(rng: random.Random, a: list[int], b: list[int], q: float) -> tuple[list[int], int, bytes]:
        out = list(a)
        out[0] ^= 1
        return out, 100, bytes(32)

    monkeypatch.setattr(qe, "_cascade", bad)
    r = mk(0).run_round()
    assert r.aborted and r.abort_reason == "ec_verification_failed"
    assert r.leak_ec_bits == 164 and r.keys_a == [] and r.keys_b == []


def test_round_speed() -> None:
    t = time.perf_counter()
    mk(0).run_round()
    assert time.perf_counter() - t < 0.5


@pytest.mark.parametrize("q", [0.01, 0.02, 0.05, 0.10])
def test_leak_equals_disclosed_parities(q: float, monkeypatch: pytest.MonkeyPatch) -> None:
    orig = qe._parity
    count = 0
    alice: list[int] = []

    def counting(bits: list[int], idx: list[int]) -> int:
        nonlocal count
        count += bits is alice
        return orig(bits, idx)

    monkeypatch.setattr(qe, "_parity", counting)
    for s in range(20):
        rng, a, b, qest = _synth(s, q)
        alice = a
        count = 0
        try:
            _, leak, _ = _error_correct(rng, a, b, qest)
        except qe.QKDECVerificationError as e:
            leak = e.leak
        assert count + qe.EC_VERIFY_BITS == leak


def test_no_kept_bits_aborts() -> None:
    for s in range(5):
        r = mk(s, qubits_per_round=256, sample_fraction=0.999).run_round()
        assert r.aborted and r.keys_a == []


def _tv2() -> tuple[list[int], bytes]:
    r = random.Random(20261128)
    bits = [r.getrandbits(1) for _ in range(3300)]
    return bits, r.getrandbits(5299).to_bytes(663, "big")


def test_toeplitz_vectors() -> None:
    seed = bytes.fromhex("a5c33c")
    cases = [
        ([1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 0, 0, 1, 1], "97"),
        ([1] + [0] * 15, "d2"),
        ([0] * 15 + [1], "3c"),
        ([0] * 16, "00"),
    ]
    for bits, out in cases:
        assert _privacy_amplify(bits, 1, seed, b"").hex() == out
    bits, seed2 = _tv2()
    y = _privacy_amplify(bits, 250, seed2, b"")
    assert len(y) == 250 and y[:8].hex() == "9c08e9c8a6eab41b"
    assert hashlib.sha256(y).hexdigest() == (
        "1568565b098e29b125230419ca51a76c0fe492dd185bab8383beacfcd1cc0761"
    )
    assert _privacy_amplify(bits, 250, seed2, b"") == y


def test_toeplitz_avalanche_and_speed() -> None:
    bits, seed = _tv2()
    t = time.perf_counter()
    y = _privacy_amplify(bits, 250, seed, b"")
    assert time.perf_counter() - t < 0.3
    r = random.Random(1)
    fracs = []
    for _ in range(50):
        b2 = list(bits)
        b2[r.randrange(3300)] ^= 1
        d = int.from_bytes(y, "big") ^ int.from_bytes(_privacy_amplify(b2, 250, seed, b""), "big")
        fracs.append(d.bit_count() / 2000)
    assert 0.45 <= sum(fracs) / 50 <= 0.55
    with pytest.raises(ValueError):
        _privacy_amplify(bits, 250, seed[:-1], b"")
    with pytest.raises(ValueError):
        _privacy_amplify(bits[:100], 250, seed, b"")


PSK = bytes(range(32))


def mka(seed: int = 0, **kw: object) -> QKDLink:
    return QKDLink(
        QKDLinkConfig(link_id="L1", endpoint_a="A", endpoint_b="B", seed=seed, **kw),  # type: ignore[arg-type]
        auth_psk=PSK,
    )


def test_auth_rotation() -> None:
    link = mka(1)
    assert hmac.compare_digest(link._auth_key_a, PSK)
    counts = []
    for _ in range(3):
        old = link._auth_key_a
        r = link.run_round()
        assert not r.aborted
        counts.append(len(r.keys_a))
        assert not hmac.compare_digest(link._auth_key_a, old)
        assert hmac.compare_digest(link._auth_key_a, link._auth_key_b)
        assert all(link._auth_key_a != k for _, k in r.keys_a)
    assert all(5 <= c <= 10 for c in counts)


def test_key_count_minus_at_most_one() -> None:
    for s in range(10):
        r = mka(s).run_round()
        n_kept = r.sifted_bits - r.sample_bits
        n_final = math.floor(n_kept * (1 - _h(r.qber_estimate or 0.0)) - r.leak_ec_bits - 64)
        assert len(r.keys_a) == (max(n_final, 0) - 256) // 256


def test_mitm_auth_failed_no_rotation() -> None:
    link = mka(2)
    link.mitm_classical = True
    r = link.run_round()
    assert r.aborted and r.abort_reason == "auth_failed" and r.keys_a == [] and r.keys_b == []
    assert link._auth_key_a == PSK and link._auth_key_b == PSK
    link.mitm_classical = False
    assert not link.run_round().aborted


def test_diverged_keys_and_rebootstrap() -> None:
    link = mka(3)
    link._auth_key_b = bytes(32)
    r = link.run_round()
    assert r.aborted and r.abort_reason == "auth_failed"
    link.rebootstrap_auth(b"\x07" * 32)
    assert not link.run_round().aborted
    with pytest.raises(ValueError):
        link.rebootstrap_auth(b"short")


def test_psk_not_in_config_and_validated() -> None:
    assert "auth_psk" not in QKDLinkConfig.model_fields
    bad = b"\x01\x02\x03" * 10 + b"\x04"  # 31 bytes
    for evil in (bad, bytearray(PSK), "x" * 32, None and b""):
        if evil is None:
            continue
        with pytest.raises(ValueError) as ei:
            QKDLink(QKDLinkConfig(link_id="L", endpoint_a="A", endpoint_b="B"), auth_psk=evil)  # type: ignore[arg-type]
        assert str(ei.value) == "auth_psk must be 32 bytes"
    with pytest.raises(ValueError) as ei2:
        mka(1).rebootstrap_auth(bad)
    assert "x01" not in str(ei2.value) and bad.hex() not in str(ei2.value)


def test_link_not_picklable_or_copyable() -> None:
    import copy
    import pickle

    link = mka(1)
    for fn in (pickle.dumps, copy.copy, copy.deepcopy):
        with pytest.raises(TypeError):
            fn(link)


@pytest.mark.parametrize("field", list(qe.MITM_FIELDS))
def test_mitm_each_field(field: str) -> None:
    link = mka(4)
    link.mitm_classical = True
    link.mitm_field = field
    r = link.run_round()
    assert r.aborted and r.abort_reason == "auth_failed" and r.keys_a == []
    assert link._auth_key_a == PSK


def test_transcript_binds_every_argument() -> None:
    base: dict[str, object] = dict(
        link_id="L", round_id=1, endpoint_a="A", endpoint_b="B",
        a_bases=[0, 1, 1], b_bases=[1, 0, 1], sample=[(0, 1, 1), (2, 0, 1)],
        qber=0.02, leak=100, ec_digest=bytes(32), pa_seed=b"\x01\x02",
    )
    ref = bytes(qe._build_transcript(**base))  # type: ignore[arg-type]
    alt: dict[str, object] = dict(
        link_id="M", round_id=2, endpoint_a="C", endpoint_b="D",
        a_bases=[1, 1, 1], b_bases=[1, 1, 1], sample=[(1, 1, 1), (2, 0, 1)],
        qber=0.03, leak=101, ec_digest=b"\x01" * 32, pa_seed=b"\x01\x03",
    )
    for k, v in alt.items():
        assert bytes(qe._build_transcript(**{**base, k: v})) != ref, k  # type: ignore[arg-type]
    assert bytes(qe._build_transcript(**{**base, "sample": [(0, 0, 1), (2, 0, 1)]})) != ref  # type: ignore[arg-type]
    assert ref.startswith(b"C3-ORBIT/QKD/auth/v1")


def _boom(rng: random.Random, a: list[int], b: list[int], q: float) -> tuple[list[int], int, bytes]:
    return [x ^ 1 for x in a], 10, bytes(32)


@pytest.mark.parametrize("case", ["eve", "ec_fail", "no_material", "offline"])
def test_aborts_keep_auth_keys(case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    kw: dict[str, object] = {}
    if case == "no_material":
        kw = dict(qubits_per_round=512)
    link = mka(1, **kw)
    if case == "eve":
        link.eavesdropper = True
    elif case == "ec_fail":
        monkeypatch.setattr(qe, "_cascade", _boom)
    elif case == "offline":
        link.online = False
    r = link.run_round()
    assert r.aborted and r.keys_a == []
    assert {"eve": "qber_above_threshold", "ec_fail": "ec_verification_failed",
            "no_material": "insufficient_key_material", "offline": "link_offline"}[case] == r.abort_reason
    assert hmac.compare_digest(link._auth_key_a, PSK) and hmac.compare_digest(link._auth_key_b, PSK)


def test_final_key_bits_exclude_auth_block() -> None:
    r = mka(1).run_round()
    assert r.final_key_bits == len(r.keys_a) * 256
    r16 = mka(1, key_size_bytes=16).run_round()
    n_kept = r16.sifted_bits - r16.sample_bits
    n_final = math.floor(n_kept * (1 - _h(r16.qber_estimate or 0.0)) - r16.leak_ec_bits - 64)
    assert len(r16.keys_a) == (n_final - 256) // 128
    assert r16.final_key_bits == len(r16.keys_a) * 128
    assert all(len(k) == 16 for _, k in r16.keys_a)


def test_auth_determinism() -> None:
    a, b = mka(5), mka(5)
    for _ in range(3):
        assert a.run_round() == b.run_round()
