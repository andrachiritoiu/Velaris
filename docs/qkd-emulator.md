# QKD emulator and key management (P5)

> **QKD IS EMULATED. There is no quantum hardware and no physics here.**
> The code is a pseudo-random simulation of BB84 statistics inside a
> fictional, isolated lab. Do not present it as real quantum key distribution.

## What P5 does in C3-ORBIT

P5 supplies one-time 256-bit symmetric keys for the ground-segment links and
decides, per client policy, whether a key comes from QKD (emulated) or from PQC
(P4, ML-KEM). It measures availability itself (clients can never claim a link is
down), records everything in a tamper-evident audit log, and exposes read-only
status to the UI and optimizer. Keys feed P6's AES-256-GCM.

Try it: `python scripts/qkd_demo.py [--seed N] [--no-color]` (under 1 s).

## Architecture

```
 QKDLink (BB84-lite, security/qkd_emulator.py)  <- ChannelModel / PassSchedule
        | run_round(): keys_a / keys_b (32 B each, paired ids)
        v
 KeyPool (one per link, one-time keys, TTL, capacity)
        |
        v
 KeyManager  --- AuditLog (HMAC chain) --- policies.decide()
   |-- QKDKeyProvider (KeyProvider, source=QKD)     + injected PQC KeyProvider (P4)
   |
   +--> KeyProvider contract ......... P6 (via request_key / peer_key), P4 implements the PQC side
   +--> qkd_eligibility .............. P3 (route_eligibility, key_budgets)
   +--> qkd_api  /api/keys/qkd/* ..... P1 (router), P7 (UI)
   +--> qkd_scenarios ................ P1 (/api/incidents), demo script
```

## BB84-lite pipeline (one `run_round()`)

Defaults from `QKDLinkConfig`: 8192 qubits per round, channel error 0.02,
sample fraction 0.2, abort threshold 0.11, 32-byte keys.

1. **Prepare / send / measure.** Alice draws random bits and bases (0 = Z,
   1 = X); Bob measures in random bases (wrong basis gives a random bit). With
   `eavesdropper = True`, Eve does a full intercept-resend.
2. **Sifting.** Keep positions with equal bases and no loss (about half).
3. **QBER estimate.** A random 20% of the sifted bits is disclosed and compared;
   the sample is discarded. If QBER > 0.11 the round aborts
   (`qber_above_threshold`, an `eavesdropper_suspected` audit event follows).
   Intercept-resend gives about 25%.
4. **Cascade error correction.** 4 passes, first block size
   `max(4, round(0.73 / max(qber, 0.005)))`, doubling each pass, with
   back-tracking. Leak = every parity Alice discloses plus a 64-bit BLAKE2b
   verification tag. A failed tag aborts (`ec_verification_failed`).
5. **Authenticated classical channel.** The public messages (link id, round id,
   endpoints, bases, sample, QBER, EC leak, digest of all Cascade parities,
   PA seed) form a transcript tagged with HMAC-SHA3-256 under a 32-byte
   pre-shared key. Any alteration aborts with `auth_failed`. After each
   successful round the next authentication key is cut from the QKD output.
6. **Privacy amplification.** Toeplitz hashing (2-universal) with a public seed.
7. **Key length** (asymptotic):
   `n = floor(n_kept * (1 - h(qber)) - leak_ec - 64)`, where `h` is binary
   entropy and 64 is `PA_SECURITY_MARGIN_BITS`. 256 bits go to the next
   authentication key; the rest is cut into 32-byte keys. If fewer than one key
   fits: `insufficient_key_material`.

Example (seed 7, clean link): 8192 raw, 4084 sifted, QBER 1.5%, EC leak 535
bits, 8 keys (2048 bits). Other abort reasons: `link_offline`,
`insufficient_sample`.

## Channel model and pass schedule

`ChannelModel` is a link budget for a LEO downlink, not a physics simulation.
Defaults: 550 km, 8 cm transmit aperture, 10 urad divergence, 60 cm receiver,
clear sky (T0 0.80), 2 dB pointing, 3 dB optics, 0.60 detector efficiency, dark
count 1e-6 (night) / 2e-5 (day), misalignment error 1%, source 1 GHz, 1 s
rounds, elevation mask 10 degrees. Below the mask, with cloud, or with
`online = False` the round is `link_offline`.
`PassSchedule(start_s, max_elevation_deg)` gives elevation over time (a 58 degree
pass lasts 468 s above the mask).

Pass table (`ChannelModel()` defaults, one round per elevation, seed 7; the
projected value varies with the seed, produced by `scripts/qkd_demo.py`):

| Elevation | Loss (dB) | Model QBER | Sampled QBER | Projected key (kbit per 1 s round) |
|-----------|-----------|------------|--------------|-----------------------------------|
| 11 deg    | 41.6      | 1.70%      | 2.06%        | 15                                |
| 20 deg    | 36.8      | 1.23%      | 1.69%        | 53                                |
| 30 deg    | 33.6      | 1.11%      | 1.09%        | 109                               |
| 40 deg    | 31.4      | 1.07%      | 0.97%        | 179                               |
| 50 deg    | 29.9      | 1.05%      | 0.97%        | 255                               |
| 58 deg    | 29.0      | 1.04%      | 0.97%        | 314                               |

(Other seeds shift the projection by a few percent, for example about 17 kbit at
11 degrees and about 316 kbit at 58 degrees.) "Projected" scales the keys from
the simulated detections (capped for speed) up to the full detection count.

### Satellite-pass scenario (keys banked, then spent)

`build_pass_manager` + `run_satellite_pass_scenario` (`security/qkd_scenarios.py`)
replay one pass on a link with a `ChannelModel` and an EMPTY pool, on a manual
`ScenarioClock` (no sleeping). Defaults: 60 degree pass from t=60 s, 10 s steps,
60 s lead, 300 s tail, 2 keys requested per step through one `QKD_PREFERRED`
session, pool capacity 32 (about 8 keys per in-pass round, so the pool fills in
a few steps and lasts about 16 steps after the pass). Before the pass every key
is PQC fallback, during it QKD, after it QKD from the reserve until
`reserve_exhausted_t_s`, then PQC again (`QKD_ONLY` without PQC is blocked
instead). `PassReport` holds metadata only, never key bytes. Demo section [G].

## Policies and decision table

`policies.decide(policy, qkd_available, pqc_available, current_source)` is a
pure function. Availability is measured by the manager.

| Policy          | Preference | First preference up | Only the other source up   | Both down |
|-----------------|------------|---------------------|----------------------------|-----------|
| `QKD_ONLY`      | QKD        | QKD                 | BLOCKED (PQC not allowed)  | BLOCKED   |
| `QKD_PREFERRED` | QKD, PQC   | QKD                 | PQC (fallback)             | BLOCKED   |
| `PQC_ALLOWED`   | PQC, QKD   | PQC (saves QKD keys)| QKD (fallback)             | BLOCKED   |

The five demo clients (`DEMO_CLIENTS`): CL-MIL QKD_ONLY, CL-GOV and
CL-EMS QKD_PREFERRED, CL-CI (critical infrastructure) and CL-COM (commercial) PQC_ALLOWED.

## Anti-downgrade rules

- A client claim that a link is down is ignored (`unverified_claim_ignored`);
  only measured pool and link state counts.
- A `QKD_ONLY` session never falls back to PQC; it is blocked (`DowngradeBlocked`
  if it already held a QKD key, else `PolicyViolation`).
- A QKD to PQC switch is allowed only if the policy permits it, is audited
  (`session_source_changed`, `downgrade=True`) and counted. `requires_new_session`
  is set on any source change; PQC sessions that could return to QKD are listed
  by `sessions_needing_rekey()`.
- Peer retrieval: a key is delivered once, only to the designated peer; every
  failure is `KeyNotFound` with a generic message (no probing of key ids).

## Audit log

`AuditLog` is append-only: each event stores `prev_hash` and an HMAC-SHA256
over (prev_hash + canonical body) with a per-log random secret. `verify()`
checks sequence, chain, timestamp order and every MAC; `head()` is the last
hash (differs run to run). Events: `link_registered`, `qkd_round`,
`eavesdropper_suspected`, `session_opened`, `key_issued`, `key_fetched`,
`key_blocked`, `key_request_failed`, `key_fetch_failed`,
`session_source_changed`, `unverified_claim_ignored`, `fault_injected`,
`reserve_drained`. Events never hold key bytes; the API redacts session ids.

## Integration guide

All imports are from the repo root (`security.*`).

**P1 (API and incidents)**

```python
from security.qkd_scenarios import build_demo_manager, run_qkd_loss_scenario
from security.qkd_api import create_qkd_router

km = build_demo_manager(pqc_provider)           # pqc_provider: P4's KeyProvider or None
app.include_router(create_qkd_router(lambda: km))   # GET /api/keys/qkd/{status,audit,metrics}
# Per-run detail (e.g. one KeyManager per P6 lab run): pass a resolver; every route
# then accepts ?run_id= (unknown run -> 404). Without it the OpenAPI is unchanged.
# app.include_router(create_qkd_router(get_km, get_run_manager=lambda request, run_id: ...))
# P1 keeps the public GET /api/keys/status (orchestration/adapters/qkd.py reads km.status()).
report = run_qkd_loss_scenario(km)              # report.steps[i].step / .outcomes / .link_status
# map each step to an incident, e.g. "qkd_offline_reserve_drained", "eavesdropper"
```

**Availability semantics.** P1's summary marks a QKD link available when it is
`online` and its pool has keys; P5 also serves QKD from the reserve while a link
is offline (`km.qkd_available`). They agree on every P1 flow because P1's
`qkd_unavailable` incident takes the link offline *and* drains the reserve.
`tests/security/test_qkd_p1_consistency.py` runs P1's real adapter and incident
handler to keep it that way. Anything that takes a link offline without draining
(e.g. the satellite-pass scenario) should read `km.qkd_available` or
`unavailable_qkd_links(km)` instead of `online`.

Lab fault injection (`set_link_offline`, `inject_eavesdropper`, `drain_reserve`,
`restore`) lives in `security/qkd_scenarios.py` and is audited. Call
`km.tick(n)` periodically to run rounds and fill the pools.

**P3 (optimizer)**

```python
from security.qkd_eligibility import route_eligibility, key_budgets
e = route_eligibility(km, "QKD-GW-FRA", ["QKD", "PQC"], route_id="r1")  # or a SecurityPolicy
if e.eligible: ...                       # e.key_source, e.is_fallback, e.reason
budget = key_budgets(km)["QKD-GW-FRA"]  # .available, .keys_per_round: cap sessions per link
```

`eligible` only says keys exist now; several routes can share one link, so cap
allocations with `key_budgets`. Nothing here consumes keys.

**P4 (PQC provider)** implement this protocol (`security/key_provider.py`),
`source` returning `KeySource.PQC`:

```python
@property
def source(self) -> KeySource: ...
def is_available(self, link_id: str) -> bool: ...
def get_key(self, link_id: str, requester_id: str) -> KeyMaterial: ...
def get_key_by_id(self, link_id: str, key_id: str, requester_id: str,
                  handshake: bytes | None = None) -> KeyMaterial: ...
```

Keys are 32 bytes; raise `KeyUnavailable`, `KeyExhausted` or `KeyNotFound`,
never return `None`; deliver each key at most once; no key bytes in messages.
Pass the instance as `KeyManager(pqc_provider=...)`.

### Real PQC (P4 integration)

P4's `PQCKeyProvider` (`backend/app/security/pqc_provider.py`) is
endpoint-local: one provider per endpoint, each with its own `SessionManager`
and ML-DSA identity. `KeyManager` takes one provider, so `security/pqc_bridge.py`
adds:

- `InMemoryHandshakeRouter`: P5's lab `SessionTransport`; delivers handshake
  messages in-process to the `SessionManager` registered per endpoint. No network.
- `EndpointRoutedPQCProvider`: a `KeyProvider` that dispatches `get_key` /
  `get_key_by_id` to the provider of `requester_id`. `is_available(link)` needs
  both endpoints. Holds no key bytes; its repr lists endpoint ids only.
- `build_lab_pqc(links, ttl_seconds=..., clock=...)`: builds the whole lab from
  `{link_id: (endpoint_a, endpoint_b)}`. Each endpoint trusts only the public keys
  of its peers on those links. Use it as a context manager or call `close()`.
- `pqc_available()`: True if P4 imports and liboqs loads (never raises).

```python
links = {c.link_id: (c.endpoint_a, c.endpoint_b) for c in DEMO_LINKS}
with build_lab_pqc(links) as pqc:
    km = build_demo_manager(pqc)
```

This needs liboqs (ML-KEM-768, ML-DSA-65) and `liboqs-python`. Without
OpenSSL:

```
cmake -DOQS_USE_OPENSSL=OFF -DBUILD_SHARED_LIBS=ON -DOQS_BUILD_ONLY_LIB=ON \
      -DCMAKE_INSTALL_PREFIX=$HOME/_oqs ..
```

Without liboqs, `build_lab_pqc` raises `KeyUnavailable("PQC provider unavailable")`,
the liboqs tests skip and the demo prints the PLACEHOLDER banner.

**P6 (AES-256-GCM)**

```python
sid = km.open_session("QKD-GW-FRA", "GW-FRA", SecurityPolicy.QKD_PREFERRED)
key, decision = km.request_key(sid, "GW-FRA")        # initiator
peer = km.peer_key("QKD-GW-FRA", key.key_id, "QKD-SAT-LEO1", key.source, key.handshake)
aes = AESGCM(key.key)                               # 32 bytes; peer.key is identical
```

Send `key.key_id`, `key.source` and `key.handshake` in clear; never the key.
Use `key.metadata()` for anything shown or logged. `KeyMaterial` hides `key`
from repr, `model_dump` and JSON, and cannot be pickled or copied. Check
`decision.requires_new_session` and re-key when it is true.

## Limitations and honest claims

- Emulation only: no photons, no hardware, no device security. Real QKD needs
  certified hardware.
- Key bits come from the Mersenne Twister (`random.Random`), which is not
  cryptographically secure; its 64-bit seed also drives public values (the PA
  seed), so keys are not unpredictable in principle. Do not use these keys to
  protect real data.
- The classical channel uses HMAC-SHA3-256 with a pre-shared bootstrap key
  (computationally secure), not information-theoretic Wegman-Carter.
- No finite-key analysis; the key length is the asymptotic formula. A true QBER
  near 0.10 can still deliver a key when the sampled QBER comes out low.
- The disclosed sample is bounded by the sample fraction, and the number of
  simulated detections is capped for speed (the rest is projected).
- Eavesdropper model: full intercept-resend only; no photon-number splitting,
  no decoy states, no dead time or afterpulsing; the BLAKE2b EC tag is a PRF,
  not a proven universal hash.
- Channel hardware values (apertures, losses, detector efficiency, dark counts)
  are assumptions, not EAGLE-1 specifications.
- Link ids and endpoint names (`QKD-GW-FRA`, `GW-FRA`, `QKD-SAT-LEO1`, ...) are
  aligned with P2's `topology_demo.json` (v1). `QKD-SAT-LEO1` is the emulated
  EAGLE-1-like QKD satellite, modelled as a trusted node. `security/qkd_topology.py`
  builds links, clients and a KeyManager from that format (one `QKD-GW-*` link per
  gateway; a client uses the first gateway with a QKD link on its terminal's satellite).
- Endpoint ids are trusted identifiers in the lab; endpoint authentication is
  P4's responsibility (ML-DSA-65 in the PQC handshake). The demo script uses the
  real P4 PQC when liboqs is available, else a clearly labelled placeholder
  (random bytes, not ML-KEM). See "Real PQC (P4 integration)".
