"""BB84-lite QKD EMULATOR (C3-ORBIT, fictional isolated lab).

This is an EMULATION: a classical pseudo-random simulation of BB84 statistics.
There is no physics and no real security. Simplifications: no photon loss or
multi-photon (PNS) effects; error correction is real Cascade (4 passes, with
back-tracking) run with both parties in one process (Alice's parities are read
directly); the leak counts only
Alice's disclosed parities plus a 64-bit BLAKE2b verification tag (a PRF, not a
proven universal hash), with no sub-block parity reuse; a sampled QBER of 0 is
floored to 0.005 for the Cascade block size;
privacy amplification is Toeplitz (2-universal) with a seed from the round's
Mersenne Twister, so it is public but not truly uniform; no finite-key analysis;
the classical channel is authenticated with HMAC-SHA3-256 under a pre-shared
bootstrap key (a QKDLink constructor argument, never part of the config) that is
refreshed each round from the QKD output (computationally secure, NOT
information-theoretic Wegman-Carter); the authenticated transcript binds link
id, round id and endpoints and holds the public messages (bases, sample, QBER,
EC leak count, PA seed) plus a SHA3-256 digest of every Cascade parity, the EC
verification seed and tag; the
eavesdropper is a full intercept-resend model only. Key bits come from a
non-cryptographic PRNG (Mersenne Twister) whose 64-bit seed also drives public
values (e.g. the PA seed), so keys are not unpredictable in principle. With no
finite-key analysis, a round at a true QBER of about 0.10 can still deliver a
key when the sampled QBER comes out low.

Optional decoy mode (QKDLinkConfig.decoy, needs a channel model): an asymptotic
weak-coherent-pulse source with vacuum + weak decoy states; counts are drawn
pseudo-randomly, there is no finite-key analysis. estimator "decoy" bounds the
single-photon yield/error (Ma-Qi-Zhao-Lo 2005) and aborts with
"decoy_estimate_failed" when a photon-number-splitting (PNS) attack makes the
bound fail. estimator "naive" is DELIBERATELY INSECURE (ideal-source key
formula on a multi-photon source): it exists only to demonstrate that the PNS
attack (QKDLink.pns_attack, a lab toggle) is invisible without decoys. With
decoy=None the module behaves exactly as without this mode.

The six module-level step functions are the upgrade points; signatures are fixed.
"""
from __future__ import annotations

import dataclasses
import hashlib
import hmac
import math
import random
import secrets
import struct
from dataclasses import dataclass, field
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from security.qkd_channel import ChannelModel, DecoyConfig, link_budget

EC_EFFICIENCY = 1.16  # analytic lite reference; no longer used by EC (real Cascade)
CASCADE_PASSES = 4
CASCADE_QBER_FLOOR = 0.005
EC_VERIFY_BITS = 64
EC_VERIFY_DOMAIN = b"C3-ORBIT/QKD-lite/EC-verify/v1"
PA_SECURITY_MARGIN_BITS = 64
AUTH_KEY_BYTES = 32
PA_DOMAIN = b"C3-ORBIT/QKD-lite/PA/v1"  # public, unused: Toeplitz PA needs no domain

State = Optional[tuple[int, int]]


class QKDAuthError(Exception):
    """Raised by a real classical-channel authenticator (unused in lite)."""


class QKDECVerificationError(Exception):
    """Cascade output failed the verification tag; `leak` bits were disclosed."""

    def __init__(self, leak: int, b_corr: Optional[list[int]] = None) -> None:
        super().__init__("error-correction verification failed")
        self.leak = leak
        self.b_corr = b_corr  # kept so the caller can wipe it


class QKDLinkConfig(BaseModel):
    """Configuration of one emulated QKD link."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    link_id: str = Field(min_length=1)
    endpoint_a: str
    endpoint_b: str
    qubits_per_round: int = Field(default=8192, ge=256)
    channel_error_rate: float = Field(default=0.02, ge=0.0, lt=0.5)
    sample_fraction: float = Field(default=0.2, gt=0.0, lt=1.0)
    qber_abort_threshold: float = Field(default=0.11, gt=0.0, le=0.5)
    key_size_bytes: int = Field(default=32, ge=1)
    seed: Optional[int] = None
    channel: Optional[ChannelModel] = None  # None: legacy fixed channel_error_rate
    decoy: Optional[DecoyConfig] = None  # None: ideal single-photon source

    @model_validator(mode="after")
    def _endpoints_differ(self) -> "QKDLinkConfig":
        if self.endpoint_a == self.endpoint_b:
            raise ValueError("endpoint_a and endpoint_b must differ")
        if self.decoy is not None and self.channel is None:
            raise ValueError("decoy states require a channel model")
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
    detections: int = 0
    simulated_detections: int = 0
    eta_db: Optional[float] = None
    projected_key_bits: int = 0
    gain_signal: Optional[float] = None
    gain_decoy: Optional[float] = None
    gain_vacuum: Optional[float] = None
    error_decoy: Optional[float] = None
    y1_lower: Optional[float] = None
    q1_lower: Optional[float] = None
    e1_upper: Optional[float] = None
    pns_tagged_fraction: Optional[float] = None  # lab ground truth, unknown to A/B

    def __repr__(self) -> str:
        return (
            f"RoundResult(link_id={self.link_id!r}, round_id={self.round_id}, "
            f"raw_bits={self.raw_bits}, sifted_bits={self.sifted_bits}, "
            f"sample_bits={self.sample_bits}, qber_estimate={self.qber_estimate!r}, "
            f"leak_ec_bits={self.leak_ec_bits}, final_key_bits={self.final_key_bits}, "
            f"aborted={self.aborted}, abort_reason={self.abort_reason!r}, "
            f"n_keys={len(self.keys_a)}, projected_key_bits={self.projected_key_bits}, "
            f"q1_lower={self.q1_lower!r}, e1_upper={self.e1_upper!r})"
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


def _channel_lossy(
    rng: random.Random, bits: list[int], bases: list[int], p_det: float, q: float
) -> list[State]:
    """Exact lossy channel: per pulse, detect with p_det (flip with q) else None."""
    states: list[State] = []
    for b, ba in zip(bits, bases):
        if rng.random() < p_det:
            flip = rng.random() < q
            states.append((b ^ 1 if flip else b, ba))
        else:
            states.append(None)
    return states


def _draw_detections(rng: random.Random, n: int, p_det: float) -> int:
    """Binomial(n, p_det) draw (Python 3.11 safe): Gaussian if mu >= 30 else Poisson."""
    mu = n * p_det
    if mu >= 30:
        d = round(rng.gauss(mu, math.sqrt(mu * (1 - p_det))))
    else:
        limit, prod, d = math.exp(-mu), rng.random(), 0
        while prod > limit:
            d += 1
            prod *= rng.random()
    return max(0, min(n, d))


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
) -> tuple[float, int, list[int], list[int], list[tuple[int, int, int]]]:
    """Disclose a random sample; return (qber, k, a_kept, b_kept, sample).

    sample = sorted (index, a_bit, b_bit) disclosed publicly. k < 1 -> qber 0.0.
    """
    k = round(sample_fraction * len(a_sift))
    if k < 1:
        return 0.0, 0, list(a_sift), list(b_sift), []
    idx = set(rng.sample(range(len(a_sift)), k))
    sample = [(i, a_sift[i], b_sift[i]) for i in sorted(idx)]
    mism = sum(1 for i in idx if a_sift[i] != b_sift[i])
    a_kept = [v for i, v in enumerate(a_sift) if i not in idx]
    b_kept = [v for i, v in enumerate(b_sift) if i not in idx]
    return mism / k, k, a_kept, b_kept, sample


def _parity(bits: list[int], idx: list[int]) -> int:
    v = 0
    for i in idx:
        v ^= bits[i]
    return v


def _cascade(
    rng: random.Random, a: list[int], b_kept: list[int], qber: float
) -> tuple[list[int], int, bytes]:
    """Cascade passes only.

    Returns (corrected Bob bits, parities disclosed by Alice, SHA3-256 digest of
    every disclosed parity pair in order).
    """
    n = len(a)
    b = list(b_kept)
    leak = 0
    dig = hashlib.sha3_256(b"C3-ORBIT/QKD/cascade-parities/v1")
    if n == 0:
        return b, 0, dig.digest()
    k1 = min(n, max(4, round(0.73 / max(qber, CASCADE_QBER_FLOOR))))
    blocks: list[list[list[int]]] = []
    blk_of: list[list[int]] = []
    a_par: list[list[int]] = []
    b_par: list[list[int]] = []

    def binary(blk: list[int]) -> int:
        nonlocal leak
        lo, hi = 0, len(blk)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            leak += 1  # Alice discloses the parity of a[blk[lo:mid]]
            pa_, pb_ = _parity(a, blk[lo:mid]), _parity(b, blk[lo:mid])
            dig.update(bytes((pa_, pb_)))
            if pa_ != pb_:
                hi = mid
            else:
                lo = mid
        return blk[lo]

    for i in range(CASCADE_PASSES):
        k = min(n, k1 << i)
        order = list(range(n))
        if i > 0:
            rng.shuffle(order)
        blks = [order[s : s + k] for s in range(0, n, k)]
        of = [0] * n
        for j, blk in enumerate(blks):
            for pos in blk:
                of[pos] = j
        blocks.append(blks)
        blk_of.append(of)
        a_par.append([_parity(a, blk) for blk in blks])
        b_par.append([_parity(b, blk) for blk in blks])
        dig.update(bytes(a_par[i]) + bytes(b_par[i]))
        leak += len(blks)
        odd = {
            (jp, j)
            for jp in range(i + 1)
            for j in range(len(blocks[jp]))
            if b_par[jp][j] != a_par[jp][j]
        }
        while odd:
            pi, j = min(odd, key=lambda t: (len(blocks[t[0]][t[1]]), t[0], t[1]))
            p = binary(blocks[pi][j])
            b[p] ^= 1
            for jp in range(i + 1):
                t = (jp, blk_of[jp][p])
                b_par[jp][t[1]] ^= 1
                if t in odd:
                    odd.remove(t)
                else:
                    odd.add(t)
    return b, leak, dig.digest()


def _error_correct(
    rng: random.Random, a_kept: list[int], b_kept: list[int], qber: float
) -> tuple[list[int], int, bytes]:
    """Real Cascade + BLAKE2b tag; returns (b_corr, leak_ec_bits, public EC digest).

    The digest covers all Cascade parities, the verification seed and Alice's tag.
    """
    b_corr, leak, par_digest = _cascade(rng, a_kept, b_kept, qber)
    vseed = rng.getrandbits(128).to_bytes(16, "big")

    def tag(x: list[int]) -> bytes:
        h = hashlib.blake2b(digest_size=EC_VERIFY_BITS // 8, key=vseed)
        h.update(EC_VERIFY_DOMAIN + len(x).to_bytes(4, "big"))
        buf = bytearray()
        for i in range(0, len(x), 4096):
            buf.clear()
            for j in range(i, min(i + 4096, len(x)), 8):
                v = 0
                chunk = x[j : j + 8]
                for bit in chunk:
                    v = (v << 1) | bit
                buf.append(v << (8 - len(chunk)))
            h.update(buf)
        buf.clear()
        return h.digest()

    leak += EC_VERIFY_BITS
    tag_a = tag(a_kept)
    if tag_a != tag(b_corr):
        raise QKDECVerificationError(leak, b_corr)
    ec_digest = hashlib.sha3_256(par_digest + vseed + tag_a).digest()
    return b_corr, leak, ec_digest


def _secret_key_length(n_kept: int, qber: float, leak_ec: int, margin: int) -> int:
    """Asymptotic secret key length in bits (may be negative)."""
    return math.floor(n_kept * (1 - _h(qber)) - leak_ec - margin)


def _draw(rng: random.Random, n: int, p: float) -> int:
    """_draw_detections, but n <= 0 returns 0 and consumes no rng."""
    return _draw_detections(rng, n, p) if n > 0 else 0


def _pns_s(lam: float, eta_b: float) -> float:
    """S(lam) = sum_n Poisson(lam; n) (1 - (1-eta_b)^(n-1)) for n >= 1 (n = 0 adds 0)."""
    if lam <= 0.0:
        return 0.0
    extra = lam if eta_b >= 1.0 else math.expm1(lam * (1 - eta_b)) / (1 - eta_b)
    return -math.expm1(-lam) - math.exp(-lam) * extra


def _decoy_gain(
    lam: float, eta: float, y0: float, e_d: float, pns_t: Optional[float], eta_b: float
) -> tuple[float, float]:
    """Gain Q and error rate E at intensity lam; pns_t is Eve's forwarding prob (None: honest)."""
    if pns_t is None:
        hit = -math.expm1(-eta * lam)
    else:
        hit = pns_t * _pns_s(lam, eta_b)
    q = y0 + (1 - y0) * hit
    eq = 0.5 * y0 + e_d * (1 - y0) * hit
    return q, (eq / q if q > 0 else 0.5)


def _pns_tuning(mu: float, eta: float, eta_b: float) -> float:
    """Eve's forwarding probability t so that Q_mu with PNS equals the honest Q_mu."""
    s = _pns_s(mu, eta_b)
    if s <= 0.0:
        return 0.0
    return min(1.0, max(0.0, -math.expm1(-eta * mu) / s))


@dataclass(frozen=True)
class _DecoyRound:
    """Counts of one decoy round (steps 0-2 of the spec)."""

    n_mu: int
    n_nu: int
    n_0: int
    d_mu: int
    d_nu: int
    d_0: int
    m_nu: int
    err_nu: int
    n_sim: int
    e_mu: float
    tagged: Optional[float]


def _decoy_estimate(
    dec: DecoyConfig, q_mu: float, q_nu: float, q_0: float, e_nu: float
) -> tuple[float, float, float]:
    """Vacuum + weak decoy bounds (Ma-Qi-Zhao-Lo 2005, Eqs. 34-37): (Y1^L, Q1^L, e1^U).

    Conservative: a non-positive e1 numerator (noise) is a failure, returned as y1 = 0.
    """
    mu, nu = dec.mu, dec.nu
    y1 = mu / (mu * nu - nu * nu) * (
        q_nu * math.exp(nu) - q_mu * math.exp(mu) * nu * nu / (mu * mu)
        - (mu * mu - nu * nu) / (mu * mu) * q_0
    )
    if y1 <= 0.0:
        return y1, 0.0, 0.5
    num = e_nu * q_nu * math.exp(nu) - 0.5 * q_0
    if num <= 0.0:
        return 0.0, 0.0, 0.5
    e1 = num / (nu * y1)
    return y1, mu * math.exp(-mu) * y1, min(0.5, max(0.0, e1))


def _authenticate_classical(
    transcript_a: bytes, transcript_b: bytes, key_a: bytes, key_b: bytes
) -> None:
    """Alice tags her transcript; Bob verifies against his; mismatch -> QKDAuthError."""
    tag_a = hmac.new(key_a, transcript_a, "sha3_256").digest()
    tag_b = hmac.new(key_b, transcript_b, "sha3_256").digest()
    if not hmac.compare_digest(tag_a, tag_b):
        raise QKDAuthError("classical channel authentication failed")


TRANSCRIPT_DOMAIN = b"C3-ORBIT/QKD/auth/v1"


def _build_transcript(
    link_id: str, round_id: int, endpoint_a: str, endpoint_b: str,
    a_bases: list[int], b_bases: list[int], sample: list[tuple[int, int, int]],
    qber: float, leak: int, ec_digest: bytes, pa_seed: bytes,
    decoy_stats: Optional[bytes] = None,
) -> bytearray:
    """Length-prefixed concatenation of the round's public classical messages."""
    out = bytearray(TRANSCRIPT_DOMAIN)

    def field_(data: bytes) -> None:
        out.extend(len(data).to_bytes(4, "big"))
        out.extend(data)

    def bits(x: list[int]) -> bytes:
        return len(x).to_bytes(4, "big") + _pack_bits(x)

    field_(link_id.encode())
    field_(round_id.to_bytes(8, "big"))
    field_(endpoint_a.encode())
    field_(endpoint_b.encode())
    field_(bits(a_bases))
    field_(bits(b_bases))
    field_(len(sample).to_bytes(4, "big") + b"".join(i.to_bytes(4, "big") for i, _, _ in sample))
    field_(bits([x for _, x, _ in sample]))
    field_(bits([y for _, _, y in sample]))
    field_(struct.pack(">d", qber))
    field_(leak.to_bytes(8, "big"))
    field_(ec_digest)
    field_(pa_seed)
    if decoy_stats is not None:
        field_(decoy_stats)
    return out


MITM_FIELDS = ("a_bases", "b_bases", "sample", "qber", "leak", "ec_digest", "pa_seed",
              "decoy_stats")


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
    """Toeplitz PA (2-universal): y_i = XOR_j s[i-j+n-1] & x_j. ctx is ignored."""
    n = len(bits)
    m = 8 * out_len_bytes
    length = n + m - 1
    if out_len_bytes < 1 or m > n or 8 * len(seed) < length:
        raise ValueError("invalid Toeplitz PA parameters")
    s_int = int.from_bytes(seed, "big") & ((1 << length) - 1)
    x = int("".join(map(str, bits)), 2)
    y = 0
    for _ in range(m):
        y = (y << 1) | ((s_int & x).bit_count() & 1)
        s_int >>= 1
    out = y.to_bytes(out_len_bytes, "big")
    del x, y  # ints are immutable: best-effort only
    return out


def _check_psk(psk: object) -> bytes:
    """Validate a pre-shared key without echoing it in any error."""
    if type(psk) is not bytes or len(psk) != AUTH_KEY_BYTES:
        raise ValueError("auth_psk must be 32 bytes")
    return bytes(psk)


class QKDLink:
    """One emulated QKD link; each run_round() call is one BB84-lite round."""

    def __init__(self, config: QKDLinkConfig, auth_psk: Optional[bytes] = None) -> None:
        self.config = config
        self.online: bool = True
        self.eavesdropper: bool = False
        self.pns_attack: bool = False  # lab toggle; ignored when config.decoy is None
        self._extra: dict[str, Any] = {}
        self._round_counter = 0
        self._seed: int = config.seed if config.seed is not None else secrets.randbits(64)
        psk = secrets.token_bytes(AUTH_KEY_BYTES) if auth_psk is None else _check_psk(auth_psk)
        self._auth_key_a: bytes = psk
        self._auth_key_b: bytes = psk
        self.mitm_classical: bool = False
        self.elevation_deg: Optional[float] = (
            config.channel.default_elevation_deg if config.channel else None
        )
        self.daylight: bool = False
        self._meta: tuple[int, int] = (0, 0)
        self.mitm_field: str = "pa_seed"  # which in-transit message the MITM alters

    def __reduce__(self) -> Any:
        raise TypeError("QKDLink holds authentication keys and cannot be pickled")

    def __copy__(self) -> "QKDLink":
        raise TypeError("QKDLink holds authentication keys and cannot be copied")

    def __deepcopy__(self, memo: Any) -> "QKDLink":
        raise TypeError("QKDLink holds authentication keys and cannot be copied")

    def rebootstrap_auth(self, psk: bytes) -> None:
        """Reset both ends' authentication keys to a fresh out-of-band PSK."""
        psk = _check_psk(psk)
        self._auth_key_a = psk
        self._auth_key_b = psk

    def _tamper(self, view: dict[str, Any]) -> None:
        """Alter one public message in transit (Bob's received copy)."""
        f = self.mitm_field
        if f in ("a_bases", "b_bases"):
            view[f][0] ^= 1
        elif f == "sample":
            i, x, y = view["sample"][0]
            view["sample"][0] = (i + 1, x, y)
        elif f == "qber":
            view["qber"] += 0.001
        elif f == "leak":
            view["leak"] += 1
        elif f in ("ec_digest", "pa_seed", "decoy_stats"):
            # without decoy mode Bob receives an unexpected extra message
            v = bytearray(view.get(f, bytes(64)))
            v[0] ^= 1
            view[f] = bytes(v)
        else:
            raise ValueError(f"unknown mitm_field {f!r}")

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
            projected_key_bits=len(ka) * 8 * self.config.key_size_bytes,
            **self._extra,
        )

    def run_round(self) -> RoundResult:
        """Run one round of the BB84-lite pipeline."""
        self._round_counter += 1
        self._extra = {}
        rid = self._round_counter
        ch = self.config.channel
        budget = link_budget(ch, self.elevation_deg, self.daylight) if ch else None
        if not self.online or (budget is not None and budget.link_down):
            return self._result(rid, reason="link_offline")
        scratch: list[list[Any]] = []
        try:
            res = self._pipeline(rid, scratch, budget)
            if budget is not None and ch is not None:
                res = dataclasses.replace(
                    res, detections=self._meta[0], simulated_detections=self._meta[1],
                    eta_db=budget.eta_db if math.isfinite(budget.eta_db) else None,
                    projected_key_bits=(
                        res.final_key_bits * self._meta[0] // self._meta[1]
                        if self._meta[1] > 0 else res.final_key_bits
                    ),
                )
            return res
        finally:
            for lst in scratch:  # best-effort wipe of all intermediate bit lists
                lst.clear()

    def _decoy_round(
        self, rng: random.Random, dec: DecoyConfig, ch: ChannelModel, budget: Any
    ) -> _DecoyRound:
        """Steps 0-2: pulse intensity counts, clicks and decoy statistics."""
        n_pulses = round(ch.source_rate_hz * ch.round_duration_s)
        eta, y0, e_d = budget.eta, budget.p_dark, ch.misalignment_e_d
        eta_b = ch.detector_efficiency * 10 ** (-ch.rx_optics_loss_db / 10)
        t = _pns_tuning(dec.mu, eta, eta_b)
        pns_t = t if self.pns_attack else None
        if dec.estimator == "decoy":
            n_nu = _draw(rng, n_pulses, dec.p_nu)
            n_0 = _draw(rng, n_pulses - n_nu, dec.p_vac / (1 - dec.p_nu))
        else:
            n_nu = n_0 = 0
        n_mu = n_pulses - n_nu - n_0
        q_mu, e_mu = _decoy_gain(dec.mu, eta, y0, e_d, pns_t, eta_b)
        d_mu = _draw(rng, n_mu, q_mu)
        d_nu = d_0 = m_nu = err = 0
        if dec.estimator == "decoy":
            q_nu, e_nu = _decoy_gain(dec.nu, eta, y0, e_d, pns_t, eta_b)
            if self.eavesdropper:
                e_nu += 0.25 * (1 - 2 * e_nu)
            d_nu = _draw(rng, n_nu, q_nu)
            d_0 = _draw(rng, n_0, y0)
            m_nu = _draw(rng, d_nu, 0.5)
            err = _draw(rng, m_nu, e_nu)
        tagged = (
            1 - y0 * math.exp(-dec.mu) * (1 + dec.mu) / q_mu
            if self.pns_attack and q_mu > 0 else None
        )
        return _DecoyRound(n_mu, n_nu, n_0, d_mu, d_nu, d_0, m_nu, err,
                           min(d_mu, self.config.qubits_per_round), e_mu, tagged)

    def _decoy_extras(self, dec: DecoyConfig, dr: _DecoyRound) -> dict[str, Any]:
        """Measured gains (steps 4); estimates are added later when step 6 runs."""
        ex: dict[str, Any] = {
            "gain_signal": dr.d_mu / dr.n_mu if dr.n_mu else None,
            "pns_tagged_fraction": dr.tagged,
        }
        if dec.estimator == "decoy":
            ex["gain_decoy"] = dr.d_nu / dr.n_nu if dr.n_nu else None
            ex["gain_vacuum"] = dr.d_0 / dr.n_0 if dr.n_0 else None
            ex["error_decoy"] = dr.err_nu / dr.m_nu if dr.m_nu else None
        return ex

    def _pipeline(
        self, rid: int, scratch: list[list[Any]], budget: Any = None
    ) -> RoundResult:
        """Pipeline steps 1-12; registers intermediates in scratch for wiping."""
        cfg = self.config
        rng = random.Random(f"{self._seed}|{cfg.link_id}|{rid}")
        n = cfg.qubits_per_round
        n_sim = n
        n_pulses = 0
        dec = cfg.decoy
        dr: Optional[_DecoyRound] = None
        if dec is not None and budget is not None and cfg.channel is not None:
            dr = self._decoy_round(rng, dec, cfg.channel, budget)
            n_sim = dr.n_sim
            n = dr.n_mu + dr.n_nu + dr.n_0
            self._meta = (dr.d_mu, n_sim)
            self._extra = self._decoy_extras(dec, dr)
        elif budget is not None and cfg.channel is not None:
            n_pulses = round(cfg.channel.source_rate_hz * cfg.channel.round_duration_s)
            if n_pulses > n:
                d = _draw_detections(rng, n_pulses, budget.p_det)
                n_sim = min(d, n)
            else:
                d, n_sim = 0, n_pulses
            self._meta = (d, n_sim)
            n = n_pulses  # raw_bits reports pulses sent
        a_bits, a_bases = _prepare_states(rng, n_sim)
        scratch.extend((a_bits, a_bases))
        if self.eavesdropper:
            bits, bases = _eve_intercept_resend(rng, a_bits, a_bases)
            scratch.extend((bits, bases))
        else:
            bits, bases = a_bits, a_bases
        if dr is not None:
            states = _channel(rng, bits, bases, dr.e_mu)
        elif budget is None:
            states = _channel(rng, bits, bases, cfg.channel_error_rate)
        elif n_pulses > cfg.qubits_per_round:
            states = _channel(rng, bits, bases, budget.qber_model)
        else:
            states = _channel_lossy(rng, bits, bases, budget.p_det, budget.qber_model)
            self._meta = (sum(1 for x in states if x is not None), n_sim)
        scratch.append(states)
        b_bases, b_bits = _measure(rng, states)
        scratch.extend((b_bases, b_bits))
        a_sift, b_sift = _sift(a_bases, b_bases, a_bits, b_bits)
        scratch.extend((a_sift, b_sift))
        sifted = len(a_sift)
        qber, k, a_kept, b_kept, sample = _estimate_qber(rng, a_sift, b_sift, cfg.sample_fraction)
        scratch.extend((a_kept, b_kept))
        if k < 1:
            return self._result(rid, raw=n, sifted=sifted, reason="insufficient_sample")
        if qber > cfg.qber_abort_threshold:
            return self._result(
                rid, raw=n, sifted=sifted, sample=k, qber=qber, reason="qber_above_threshold"
            )
        q1_frac = e1 = 0.0
        if dr is not None and dec is not None and dec.estimator == "decoy":
            ex = self._extra
            if dr.n_nu == 0 or dr.n_0 == 0 or dr.m_nu == 0:
                y1 = 0.0
            else:
                y1, q1, e1 = _decoy_estimate(
                    dec, ex["gain_signal"], ex["gain_decoy"], ex["gain_vacuum"],
                    ex["error_decoy"],
                )
                ex["y1_lower"] = y1
                if y1 > 0.0:
                    ex.update(q1_lower=q1, e1_upper=e1)
                q1_frac = min(1.0, q1 / ex["gain_signal"]) if ex["gain_signal"] else 0.0
            if y1 <= 0.0:
                return self._result(
                    rid, raw=n, sifted=sifted, sample=k, qber=qber,
                    reason="decoy_estimate_failed",
                )
        if not a_kept:
            return self._result(
                rid, raw=n, sifted=sifted, sample=k, qber=qber,
                reason="insufficient_key_material",
            )
        try:
            b_corr, leak, ec_digest = _error_correct(rng, a_kept, b_kept, qber)
        except QKDECVerificationError as e:
            if e.b_corr is not None:
                scratch.append(e.b_corr)
            return self._result(
                rid, raw=n, sifted=sifted, sample=k, qber=qber, leak=e.leak,
                reason="ec_verification_failed",
            )
        scratch.append(b_corr)
        if dec is not None and dec.estimator == "decoy":
            n_final = math.floor(
                len(a_kept) * q1_frac * (1 - _h(e1)) - leak - PA_SECURITY_MARGIN_BITS
            )
        else:
            n_final = _secret_key_length(len(a_kept), qber, leak, PA_SECURITY_MARGIN_BITS)
        ks = cfg.key_size_bytes
        # one extra block of PA output becomes the next authentication key
        n_keys = (max(n_final, 0) - 8 * AUTH_KEY_BYTES) // (8 * ks)
        if n_keys < 1:
            return self._result(
                rid, raw=n, sifted=sifted, sample=k, qber=qber, leak=leak,
                reason="insufficient_key_material",
            )
        out_bytes = n_keys * ks + AUTH_KEY_BYTES
        m = out_bytes * 8
        seed_len = len(a_kept) + m - 1
        pa_seed = rng.getrandbits(seed_len).to_bytes((seed_len + 7) // 8, "big")
        # Alice's view of the public messages, and Bob's view as received in transit
        bob = {
            "a_bases": list(a_bases), "b_bases": list(b_bases), "sample": list(sample),
            "qber": qber, "leak": leak, "ec_digest": ec_digest, "pa_seed": pa_seed,
        }
        stats: Optional[bytes] = None
        if dr is not None:
            stats = struct.pack(
                ">8Q", dr.n_mu, dr.n_nu, dr.n_0, dr.d_mu, dr.d_nu, dr.d_0, dr.m_nu, dr.err_nu
            )
            bob["decoy_stats"] = stats
        if self.mitm_classical:
            self._tamper(bob)
        tr_a = _build_transcript(
            cfg.link_id, rid, cfg.endpoint_a, cfg.endpoint_b,
            a_bases, b_bases, sample, qber, leak, ec_digest, pa_seed, stats,
        )
        tr_b = _build_transcript(
            cfg.link_id, rid, cfg.endpoint_a, cfg.endpoint_b,
            bob["a_bases"], bob["b_bases"], bob["sample"], bob["qber"],
            bob["leak"], bob["ec_digest"], bob["pa_seed"],
            bob.get("decoy_stats"),
        )
        try:
            _authenticate_classical(bytes(tr_a), bytes(tr_b), self._auth_key_a, self._auth_key_b)
        except QKDAuthError:
            return self._result(
                rid, raw=n, sifted=sifted, sample=k, qber=qber, leak=leak,
                reason="auth_failed",
            )
        finally:
            tr_a.clear()
            tr_b.clear()
        ctx = b""
        out_a = _privacy_amplify(a_kept, out_bytes, pa_seed, ctx)
        out_b = _privacy_amplify(b_corr, out_bytes, pa_seed, ctx)
        self._auth_key_a = out_a[-AUTH_KEY_BYTES:]
        self._auth_key_b = out_b[-AUTH_KEY_BYTES:]
        keys_a = [(f"{cfg.link_id}:r{rid}:k{i}", out_a[i * ks : (i + 1) * ks]) for i in range(n_keys)]
        keys_b = [(f"{cfg.link_id}:r{rid}:k{i}", out_b[i * ks : (i + 1) * ks]) for i in range(n_keys)]
        return self._result(
            rid, raw=n, sifted=sifted, sample=k, qber=qber, leak=leak,
            keys_a=keys_a, keys_b=keys_b,
        )
