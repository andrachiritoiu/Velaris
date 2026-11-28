"""Tests for the BB84-lite QKD emulator."""
import pytest
from pydantic import ValidationError

from security.qkd_emulator import QKDLink, QKDLinkConfig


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
    assert r.qber_estimate == 0.0 and r.leak_ec_bits == 0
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
    import math

    def h(q: float) -> float:
        return 0.0 if q <= 0 or q >= 1 else -q * math.log2(q) - (1 - q) * math.log2(1 - q)

    for s in range(10):
        r = mk(s).run_round()
        assert not r.aborted and r.qber_estimate is not None
        n_kept = r.sifted_bits - r.sample_bits
        leak = math.ceil(1.16 * n_kept * h(r.qber_estimate))
        assert r.leak_ec_bits == leak
        n_final = math.floor(n_kept * (1 - h(r.qber_estimate)) - leak - 64)
        assert len(r.keys_a) == max(n_final, 0) // 256


def test_insufficient_sample() -> None:
    r = mk(1, qubits_per_round=256, sample_fraction=0.001).run_round()
    assert r.aborted and r.abort_reason == "insufficient_sample"
    assert r.keys_a == [] and r.keys_b == []
    assert r.qber_estimate is None and r.sample_bits == 0
