# Classical vs Post-Quantum Cryptographic Performance Benchmark

This feature measures a classical authenticated profile against the project's
post-quantum profile under the same local conditions. It is a laboratory
performance comparison, not a security proof, certification, or production
readiness assessment.

## What is compared

| Layer | Classical profile | PQC profile |
| --- | --- | --- |
| Key establishment | X25519 | ML-KEM-768 (FIPS 203) |
| Authentication | Ed25519 | ML-DSA-65 (FIPS 204) |
| Key derivation | HKDF-SHA256 | HKDF-SHA256 |
| Payload protection | AES-256-GCM | AES-256-GCM |
| Provider | PyCA `cryptography` 50.0.2 | liboqs-python 0.16.0.2 / native liboqs 0.16.0 |

Both profiles execute the same two-message exchange shape:

1. The initiator sends an ephemeral key-establishment public value and a signed
   offer.
2. The responder verifies the offer, returns its key-establishment response and
   a signed reply.
3. Both endpoints derive the same 256-bit key with HKDF-SHA256. The salt is the
   SHA-256 transcript hash and the info field binds the profile and session.
4. Both endpoints encrypt and decrypt a short authenticated payload with
   AES-256-GCM.

The production P4/P6 handshake is not modified. The benchmark profiles are
isolated local instances that reuse the existing P4 ML-KEM/ML-DSA providers and
the same PyCA HKDF/AES primitives. No cryptographic primitive is implemented in
the benchmark package.

## Measurement method

- `time.perf_counter_ns()` measures each operation in milliseconds.
- A configurable warm-up runs before the measured iterations.
- The median is the primary value. p95 is computed with the nearest-rank method:
  sorted index `ceil(0.95 * n) - 1`.
- p99 is reported only when there are at least 100 measured samples. It is not
  extrapolated from a smaller run.
- Failed handshake iterations are counted separately and never replaced with a
  synthetic value. If every measured iteration fails, the handshake result is
  marked false and no payload timings are produced.
- Authentication identity key generation is warmed up, then measured over up
  to five key pairs (bounded by `measured_iterations`), because a single first
  call includes provider/OpenSSL initialization.
- CPU time is the `process_time` delta around the profile. Peak traced memory is
  from `tracemalloc`; both are coarse indicators.
- Serialized handshake bytes are the actual UTF-8 lengths of the canonical JSON
  offer and response, including base64-encoded public values and signatures.
  Raw key-establishment and signature byte counts are recorded separately.
- Payload results use the actual AES-GCM ciphertext length. The tag is 16 bytes;
  the encrypted overhead is the difference from the plaintext length.
- A handshake sample records two ephemeral key pairs, two signatures, two
  signature verifications, and two HKDF derivations (one per endpoint). PQC
  encapsulation and decapsulation are recorded separately.
- Network results are a separate model: measured cryptographic latency plus
  one sequential round trip plus one-way serialization at a configured
  bandwidth. Packet loss, jitter, retransmission, queueing, and CPU frequency
  scaling are not modeled and are not reported as measured network data.

Configuration limits are enforced by the API model: at most 1,000 measured
iterations, 100 warm-up iterations, and 4 MiB per payload entry. A synchronous
service lock rejects a second concurrent run.

## API

Run a benchmark with the defaults or an explicit configuration:

```bash
curl -fsS -X POST http://127.0.0.1:8000/api/security/benchmarks \
  -H 'Content-Type: application/json' \
  -d '{
    "warmup_iterations": 20,
    "measured_iterations": 200,
    "payload_sizes": [64, 1024, 16384, 65536, 1048576]
  }'
```

Retrieve and export saved results:

- `POST /api/security/benchmarks` — run and persist one benchmark (`201`).
  A concurrent run returns `409`; an unavailable PQC provider returns `503`.
- `GET /api/security/benchmarks?limit=20` — newest-first summaries.
- `GET /api/security/benchmarks/{benchmark_id}` — full result.
- `GET /api/security/benchmarks/{benchmark_id}/export/json` — full JSON.
- `GET /api/security/benchmarks/{benchmark_id}/export/csv` — tidy CSV with
  `section`, `profile`, `metric`, values, min/median/mean/p95/p99, samples, and
  notes.
- `GET /api/security/reports/{report_id}` and the JSON/PDF exports include a
  `benchmark_evidence` summary when a benchmark exists.

The result is persisted in the `crypto_benchmarks` SQLite table. It is
independent of simulation runs and contains only timings, sizes, flags,
provider metadata, and limitations.

## CLI

The CLI does not need the dashboard or a running backend:

```bash
python -m crypto_benchmark \
  --iterations 200 \
  --warmup 20 \
  --json benchmarks/results/crypto_benchmark_2026-11-28.json \
  --csv benchmarks/results/crypto_benchmark_2026-11-28.csv
```

Useful options:

```text
--iterations N                  measured iterations (default 200, max 1000)
--warmup N                      warm-up iterations (default 20, max 100)
--payload-size BYTES            repeatable; replaces the default payload set
--scenario NAME:BANDWIDTH:RTT   repeatable; replaces the default network scenarios
--include-raw-samples           export every measured timing
--max-additional-handshake-ms   optional demonstration threshold
--max-handshake-bytes           optional demonstration threshold
--database PATH                 also persist to SQLite
```

The CLI prints the full JSON to stdout when `--json` is omitted. It exits `3`
when the native PQC provider is unavailable and `2` for invalid configuration.

## Example measured run

These values came from an actual run on 2026-11-28. They are single-machine,
in-process measurements and are not universal performance claims.

- Benchmark: `bench-82a04175938649218d45052ae87967d3`
- Recorded at: `2026-11-28T18:55:00.416957Z`
- Git commit at execution: `18075ebeac5855d657763f6ab6697ebb0735cc39`
- Host: Windows 11 build 10.0.26300, Intel64 Family 6, 12 logical CPUs
- Python: CPython 3.12.8; `cryptography` 50.0.2; liboqs 0.16.0;
  liboqs-python 0.16.0.2
- Config: 20 warm-up, 200 measured iterations; payload sizes 64 B, 1 KiB,
  16 KiB, 64 KiB, 1 MiB; three illustrative network scenarios
- Raw evidence: [JSON](../benchmarks/results/crypto_benchmark_2026-11-28.json) ·
  [CSV](../benchmarks/results/crypto_benchmark_2026-11-28.csv)

### Handshake comparison

| Metric | Classical | PQC | PQC / classical |
| --- | ---: | ---: | ---: |
| Handshake median | 0.816 ms | 2.247 ms | 2.75× |
| Handshake p95 | 1.289 ms | 3.462 ms | 2.69× |
| Handshake p99 | 1.501 ms | 4.034 ms | 2.69× |
| Authentication key-pair generation median | 0.091 ms | 1.227 ms | 13.5× |
| Key-establishment key-pair generation median | 0.103 ms | 0.145 ms | 1.40× |
| Signature generation median | 0.095 ms | 0.955 ms | 10.1× |
| Signature verification median | 0.265 ms | 0.405 ms | 1.53× |
| HKDF-SHA256 derivation median | 0.038 ms | 0.065 ms | 1.73× |
| Serialized handshake | 532 B | 12,104 B | 22.8× |
| Raw key-establishment bytes | 64 B | 2,272 B | 35.5× |
| Raw signature bytes | 128 B | 6,618 B | 51.7× |
| Key-establishment public key | 32 B | 1,184 B | 37× |
| Key-establishment private key | 32 B | 2,400 B | 75× |
| Authentication public key | 32 B | 1,952 B | 61× |
| Authentication private key | 32 B | 4,032 B | 126× |
| Signature | 64 B | 3,309 B | 51.7× |

The PQC handshake added 1.431 ms and 11,572 serialized bytes in this run. The
large relative percentages are measured against the very small classical
message and are not a prediction for another host or implementation.

The PQC profile's actual operation medians were: ML-KEM-768 encapsulation
0.199 ms, decapsulation 0.079 ms, ML-DSA-65 signing 0.955 ms, verification
0.405 ms, and HKDF 0.065 ms. The classical profile's X25519 agreement median was
0.101 ms. These are per-operation medians from 200 samples, not the complete
handshake.

### Payload comparison

| Payload | Classical enc / dec | PQC enc / dec | Ciphertext | Overhead |
| ---: | ---: | ---: | ---: | ---: |
| 64 B | 0.0073 / 0.0067 ms | 0.0062 / 0.0058 ms | 80 B | 16 B |
| 1 KiB | 0.0116 / 0.0104 ms | 0.0066 / 0.0061 ms | 1,040 B | 16 B |
| 16 KiB | 0.0124 / 0.0113 ms | 0.0162 / 0.0145 ms | 16,400 B | 16 B |
| 64 KiB | 0.0257 / 0.0233 ms | 0.0335 / 0.0299 ms | 65,552 B | 16 B |
| 1 MiB | 1.0585 / 0.6549 ms | 1.0085 / 0.6273 ms | 1,048,592 B | 16 B |

Both profiles use the same AES-256-GCM implementation, so the small differences
are ordinary run-to-run noise. The handshake size, not steady-state bulk
encryption, is where the two profiles differ materially.

### Illustrative network model

| Scenario | Classical modeled latency | PQC modeled latency | Classical transmission | PQC transmission |
| --- | ---: | ---: | ---: | ---: |
| `leo-20mbps-40ms` | 41.03 ms | 47.09 ms | 0.213 ms | 4.842 ms |
| `geo-5mbps-600ms` | 601.67 ms | 621.61 ms | 0.851 ms | 19.366 ms |
| `constrained-1mbps-800ms` | 805.07 ms | 899.08 ms | 4.256 ms | 96.832 ms |

The model adds the measured handshake median, serialization time, and one
round-trip propagation value. It does not claim to be a measured satellite link.
At the constrained bandwidth, the larger PQC handshake costs about 92.6 ms of
additional serialization, which is a meaningful migration consideration even
when the crypto itself is fast.

### Migration assessment

With no thresholds configured, the outcome is `informational`. The API also
accepts `max_additional_handshake_ms` and `max_handshake_bytes` for a
demonstration-only assessment. A result of `within_threshold` or
`exceeds_threshold` is not a production-readiness decision, security claim, or
certification.

## Dashboard

The dashboard adds a **Classical vs post-quantum** panel below the security
evidence report. It provides:

- Measured handshake median/p95 and serialized-size tiles.
- A measured-latency bar chart and an illustrative-network grouped bar chart.
- A payload comparison table and a table view for every chart.
- JSON/CSV export actions and the newest saved run selector.
- Configuration controls for iterations, warm-up, payload sizes, optional
  thresholds, and raw-sample export.
- Loading, unavailable-provider, empty, error, and running states.

The chart category colors were validated against the dark panel surface for
contrast and color-vision separation. The two profiles also carry direct
labels, a legend, and table views, so identity is never encoded by color alone.

## P4-14 security evidence integration

When a security evidence report is generated and a saved benchmark exists, the
report includes a non-sensitive summary from the newest benchmark:
`benchmark_id`, timestamp, classical/PQC handshake medians and serialized
bytes, iteration counts, and migration outcome. The security report's own
PASS/FAIL/PARTIAL status is not changed by benchmark speed. The benchmark is
performance evidence, not a security validation result.

## Security and privacy properties

- No private key, raw QKD key, shared secret, session key, plaintext payload,
  credential, or authentication token is returned, logged, or persisted.
- The benchmark stores only operation timings, byte counts, boolean outcomes,
  provider versions, configuration, and limitations.
- The handshake uses real keys internally to establish and confirm the session.
  Those keys are discarded after the sample and never serialized.
- No production security control is weakened for benchmarking.

## Limitations

- Results are single-machine, in-process, and subject to CPU frequency scaling,
  background load, and provider initialization.
- The profile handshake is deliberately simplified compared with the production
  P4/P6 state machine, validation, and audit work.
- Network values are illustrative models. Packet loss, jitter, retransmission,
  queueing, and contention are not simulated.
- CPU and memory indicators are coarse; no dedicated memory profiler is used.
- p99 is omitted for fewer than 100 measured samples rather than estimated.
- Benchmark performance does not establish production readiness, FIPS
  certification, protocol security, or quantum safety.
- QKD is not part of this comparison. QKD elsewhere in the project is emulated
  and is never physical quantum key distribution.

## Reproduce

From the repository root with the P4 native liboqs setup installed:

```bash
python -m crypto_benchmark --iterations 200 --warmup 20 \
  --json benchmarks/results/crypto_benchmark_$(date +%F).json \
  --csv benchmarks/results/crypto_benchmark_$(date +%F).csv
python -m pytest tests/crypto_benchmark -q
cd p7-dashboard && npm run build
```

The command records the host, provider versions, configuration, and Git commit
in the JSON, so a later run can be compared without treating this run as a
universal baseline.
