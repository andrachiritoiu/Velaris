"""BB84-lite QKD EMULATOR (C3-ORBIT, fictional isolated lab).

This is an EMULATION: a classical pseudo-random simulation of BB84 statistics.
There is no physics and no real security. Simplifications: no photon loss or
multi-photon (PNS) effects; error correction (EC) is EMULATED as an oracle copy
with the leaked bit count computed analytically; SHAKE-256 is not a 2-universal
family; no finite-key analysis; the classical channel is unauthenticated; the
eavesdropper is a full intercept-resend model only. Key bits come from a
non-cryptographic PRNG (Mersenne Twister) whose 64-bit seed also drives public
values (e.g. the PA seed), so keys are not unpredictable in principle. With no
finite-key analysis, a round at a true QBER of about 0.10 can still deliver a
key when the sampled QBER comes out low.

The six module-level step functions are the upgrade points; signatures are fixed.
"""
from __future__ import annotations

import hashlib
import math
import random
import secrets
from dataclasses import dataclass, field
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

EC_EFFICIENCY = 1.16
PA_SECURITY_MARGIN_BITS = 64
PA_DOMAIN = b"C3-ORBIT/QKD-lite/PA/v1"

State = Optional[tuple[int, int]]


class QKDAuthError(Exception):
    """Raised by a real classical-channel authenticator (unused in lite)."""


class QKDLinkConfig(BaseModel):
    """Configuration of one emulated QKD link."""

    model_config = ConfigDict(frozen=True)

    link_id: str = Field(min_length=1)
    endpoint_a: str
    endpoint_b: str
    qubits_per_round: int = Field(default=8192, ge=256)
    channel_error_rate: float = Field(default=0.02, ge=0.0, lt=0.5)
    sample_fraction: float = Field(default=0.2, gt=0.0, lt=1.0)
    qber_abort_threshold: float = Field(default=0.11, gt=0.0, le=0.5)
    key_size_bytes: int = Field(default=32, ge=1)
    seed: Optional[int] = None

    @model_validator(mode="after")
    def _endpoints_differ(self) -> "QKDLinkConfig":
        if self.endpoint_a == self.endpoint_b:
            raise ValueError("endpoint_a and endpoint_b must differ")
        return self


@dataclass(frozen=True)
class RoundResult:
    """Outcome of one round. Key bytes are never shown in repr/str."""

    link_id: str
    round_id: int
    raw_bits: int
    sifted_bits: int
    sample_bits: int
    qber_estimate: Optional[float]
    leak_ec_bits: int
    final_key_bits: int
    aborted: bool
    abort_reason: Optional[str]
    keys_a: list[tuple[str, bytes]] = field(repr=False)
    keys_b: list[tuple[str, bytes]] = field(repr=False)

    def __repr__(self) -> str:
        return (
            f"RoundResult(link_id={self.link_id!r}, round_id={self.round_id}, "
            f"raw_bits={self.raw_bits}, sifted_bits={self.sifted_bits}, "
            f"sample_bits={self.sample_bits}, qber_estimate={self.qber_estimate!r}, "
            f"leak_ec_bits={self.leak_ec_bits}, final_key_bits={self.final_key_bits}, "
            f"aborted={self.aborted}, abort_reason={self.abort_reason!r}, "
            f"n_keys={len(self.keys_a)})"
        )

    __str__ = __repr__


def _h(q: float) -> float:
    """Binary entropy in bits."""
    if q <= 0.0 or q >= 1.0:
        return 0.0
    return -q * math.log2(q) - (1 - q) * math.log2(1 - q)


def _prepare_states(rng: random.Random, n: int) -> tuple[list[int], list[int]]:
    """Alice's random bits then bases (0 = Z, 1 = X)."""
    bits = [rng.getrandbits(1) for _ in range(n)]
    bases = [rng.getrandbits(1) for _ in range(n)]
    return bits, bases


def _eve_intercept_resend(
    rng: random.Random, bits: list[int], bases: list[int]
) -> tuple[list[int], list[int]]:
    """Full intercept-resend: Eve measures in a random basis and resends."""
    out_bits: list[int] = []
    out_bases: list[int] = []
    for b, ab in zip(bits, bases):
        eb = rng.getrandbits(1)
        out_bits.append(b if eb == ab else rng.getrandbits(1))
        out_bases.append(eb)
    return out_bits, out_bases


def _channel(
    rng: random.Random, bits: list[int], bases: list[int], error_rate: float
) -> list[State]:
    """Noisy channel: flip each bit with probability error_rate (None = lost)."""
    states: list[State] = []
    for b, ba in zip(bits, bases):
        flip = rng.random() < error_rate
        states.append((b ^ 1 if flip else b, ba))
    return states


def _measure(rng: random.Random, states: list[State]) -> tuple[list[int], list[int]]:
    """Bob measures in random bases; wrong basis gives a random result."""
    b_bases: list[int] = []
    b_bits: list[int] = []
    for st in states:
        bb = rng.getrandbits(1)
        b_bases.append(bb)
        if st is None:
            b_bits.append(-1)
        else:
            b_bits.append(st[0] if st[1] == bb else rng.getrandbits(1))
    return b_bases, b_bits


def _sift(
    a_bases: list[int], b_bases: list[int], a_bits: list[int], b_bits: list[int]
) -> tuple[list[int], list[int]]:
    """Keep positions with matching bases and no loss."""
    a_s: list[int] = []
    b_s: list[int] = []
    for i, bb in enumerate(b_bits):
        if a_bases[i] == b_bases[i] and bb != -1:
            a_s.append(a_bits[i])
            b_s.append(bb)
    return a_s, b_s


def _estimate_qber(
    rng: random.Random, a_sift: list[int], b_sift: list[int], sample_fraction: float
) -> tuple[float, int, list[int], list[int]]:
    """Disclose a random sample; return (qber, k, a_kept, b_kept). k < 1 -> qber 0.0."""
    k = round(sample_fraction * len(a_sift))
    if k < 1:
        return 0.0, 0, list(a_sift), list(b_sift)
    idx = set(rng.sample(range(len(a_sift)), k))
    mism = sum(1 for i in idx if a_sift[i] != b_sift[i])
    a_kept = [v for i, v in enumerate(a_sift) if i not in idx]
    b_kept = [v for i, v in enumerate(b_sift) if i not in idx]
    return mism / k, k, a_kept, b_kept


def _error_correct(
    a_kept: list[int], b_kept: list[int], qber: float, f_ec: float
) -> tuple[list[int], int]:
    """LITE EC: oracle copy of Alice's bits; leak = ceil(f_ec * n * h(qber))."""
    leak = math.ceil(f_ec * len(a_kept) * _h(qber))
    return list(a_kept), leak


def _secret_key_length(n_kept: int, qber: float, leak_ec: int, margin: int) -> int:
    """Asymptotic secret key length in bits (may be negative)."""
    return math.floor(n_kept * (1 - _h(qber)) - leak_ec - margin)


def _authenticate_classical(transcript: bytes) -> None:
    """LITE no-op; an upgrade would raise QKDAuthError on failure."""
    return None


def _pack_bits(bits: list[int]) -> bytes:
    out = bytearray(len(bits).to_bytes(4, "big"))
    for i in range(0, len(bits), 8):
        chunk = bits[i : i + 8]
        v = 0
        for b in chunk:
            v = (v << 1) | b
        v <<= 8 - len(chunk)
        out.append(v)
    return bytes(out)


def _privacy_amplify(bits: list[int], out_len_bytes: int, seed: bytes, ctx: bytes) -> bytes:
    """Hash-based PA (SHAKE-256; not 2-universal)."""
    data = PA_DOMAIN + len(ctx).to_bytes(4, "big") + ctx + seed + _pack_bits(bits)
    return hashlib.shake_256(data).digest(out_len_bytes)


class QKDLink:
    """One emulated QKD link; each run_round() call is one BB84-lite round."""

    def __init__(self, config: QKDLinkConfig) -> None:
        self.config = config
        self.online: bool = True
        self.eavesdropper: bool = False
        self._round_counter = 0
        self._seed: int = config.seed if config.seed is not None else secrets.randbits(64)

    def _result(
        self,
        round_id: int,
        *,
        raw: int = 0,
        sifted: int = 0,
        sample: int = 0,
        qber: Optional[float] = None,
        leak: int = 0,
        reason: Optional[str] = None,
        keys_a: Optional[list[tuple[str, bytes]]] = None,
        keys_b: Optional[list[tuple[str, bytes]]] = None,
    ) -> RoundResult:
        ka = keys_a or []
        kb = keys_b or []
        return RoundResult(
            link_id=self.config.link_id,
            round_id=round_id,
            raw_bits=raw,
            sifted_bits=sifted,
            sample_bits=sample,
            qber_estimate=qber,
            leak_ec_bits=leak,
            final_key_bits=len(ka) * 8 * self.config.key_size_bytes,
            aborted=reason is not None,
            abort_reason=reason,
            keys_a=ka,
            keys_b=kb,
        )

    def run_round(self) -> RoundResult:
        """Run one round of the BB84-lite pipeline."""
        self._round_counter += 1
        rid = self._round_counter
        if not self.online:
            return self._result(rid, reason="link_offline")
        scratch: list[list[Any]] = []
        try:
            return self._pipeline(rid, scratch)
        finally:
            for lst in scratch:  # best-effort wipe of all intermediate bit lists
                lst.clear()

    def _pipeline(self, rid: int, scratch: list[list[Any]]) -> RoundResult:
        """Pipeline steps 1-12; registers intermediates in scratch for wiping."""
        cfg = self.config
        rng = random.Random(f"{self._seed}|{cfg.link_id}|{rid}")
        n = cfg.qubits_per_round
        a_bits, a_bases = _prepare_states(rng, n)
        scratch.extend((a_bits, a_bases))
        if self.eavesdropper:
            bits, bases = _eve_intercept_resend(rng, a_bits, a_bases)
            scratch.extend((bits, bases))
        else:
            bits, bases = a_bits, a_bases
        states = _channel(rng, bits, bases, cfg.channel_error_rate)
        scratch.append(states)
        b_bases, b_bits = _measure(rng, states)
        scratch.extend((b_bases, b_bits))
        a_sift, b_sift = _sift(a_bases, b_bases, a_bits, b_bits)
        scratch.extend((a_sift, b_sift))
        sifted = len(a_sift)
        qber, k, a_kept, b_kept = _estimate_qber(rng, a_sift, b_sift, cfg.sample_fraction)
        scratch.extend((a_kept, b_kept))
        if k < 1:
            return self._result(rid, raw=n, sifted=sifted, reason="insufficient_sample")
        if qber > cfg.qber_abort_threshold:
            return self._result(
                rid, raw=n, sifted=sifted, sample=k, qber=qber, reason="qber_above_threshold"
            )
        b_corr, leak = _error_correct(a_kept, b_kept, qber, EC_EFFICIENCY)
        scratch.append(b_corr)
        n_final = _secret_key_length(len(a_kept), qber, leak, PA_SECURITY_MARGIN_BITS)
        ks = cfg.key_size_bytes
        n_keys = max(n_final, 0) // (8 * ks)
        if n_keys == 0:
            return self._result(
                rid, raw=n, sifted=sifted, sample=k, qber=qber, leak=leak,
                reason="insufficient_key_material",
            )
        _authenticate_classical(
            bytes(a_bases + b_bases) + f"|{k}|{leak}|{qber!r}".encode()
        )
        pa_seed = rng.getrandbits(128).to_bytes(16, "big")
        ctx = f"{cfg.link_id}|{rid}".encode()
        out_a = _privacy_amplify(a_kept, n_keys * ks, pa_seed, ctx)
        out_b = _privacy_amplify(b_corr, n_keys * ks, pa_seed, ctx)
        keys_a = [(f"{cfg.link_id}:r{rid}:k{i}", out_a[i * ks : (i + 1) * ks]) for i in range(n_keys)]
        keys_b = [(f"{cfg.link_id}:r{rid}:k{i}", out_b[i * ks : (i + 1) * ks]) for i in range(n_keys)]
        return self._result(
            rid, raw=n, sifted=sifted, sample=k, qber=qber, leak=leak,
            keys_a=keys_a, keys_b=keys_b,
        )
