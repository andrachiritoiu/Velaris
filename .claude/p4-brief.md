# P4 Brief — OrbitalShield C3-ORBIT

## Repo / environment
- Branch: `feature/pqc-security`; remote at `5c276ae` plus uncommitted P4-12 work. PR #39 merged into master.
- Windows 11 x64, Python 3.12.8 in `.venv`.
- liboqs-python 0.16.0.2 / native liboqs 0.16.0; cryptography 50.0.2; pytest 9.2.0.
- requirements pins P5 pydantic/fastapi/httpx; all installed.
- Pyright 1.1.414 installed; temporary root config with `extraPaths: ["backend", "benchmarks"]`.
- pytest-cov absent; coverage unavailable.
- Baseline before P4-12: 156 P4; after: 160. Combined P4+P5 security: 413.

## Implemented (verified)
- `pqc.py`, `key_derivation.py`, `authentication.py`, `handshake.py`, `session.py`, `pqc_provider.py`, `communication_adapter.py`.
- Tests: `test_pqc.py` (28), `test_key_derivation.py` (38), `test_ml_kem_smoke.py` (7), `test_handshake.py` (21), `test_session.py` (12), `test_pqc_provider.py` (20), `test_pqc_communication.py` (9), `test_pqc_fallback.py` (10), `test_authentication.py` (10), `test_pqc_benchmark.py` (4).
- `benchmarks/pqc_benchmark.py` + `benchmarks/results/pqc_benchmark.json`; `docs/PQC.md` documents P4-01 through P4-12.

## P4-12 benchmark (100 samples unless noted)
- ML-KEM keygen 89.6 µs, encap 90.05 µs, decap 36.5 µs (median).
- ML-DSA keygen 146.1 µs, sign 299.25 µs, verify 93.4 µs.
- HKDF 8.6 µs; handshake 1.602 ms; session establish 1.674 ms; rotation 1.622 ms.
- QKD→PQC fallback 1.861 ms median (phases: key issue 1.806 ms, peer fetch 31.65 µs, P6 delivery 23.2 µs); 100/100 payloads verified.
- Sizes verified: ML-KEM 1184/2400/1088/32; ML-DSA 1952/4032/3309; HKDF 32/32; handshake 12,151 B total.
- Environment: Windows 11, Intel64 12 CPUs, Python 3.12.8, liboqs 0.16.0.

## Integration / docs
- Real P5 KeyManager/bridge and P6 AES-GCM/replay; P4-09 stub historical only.
- Cross-link isolation via `link_id` binding (P4-11.1).
- QKD emulated by P5; lab in-process results, not operational satellite latency.
- PR #27's 368-test claim verified at head `437cdc7` (368); current combined 413.

## Not implemented
- P4-13 not started.
- No production network transport, persistence, or remote session-close.

## Conventions
- Exceptions derive from `PQCError` or P5 `KeyManagementError` at the boundary.
- Secrets wrapped/redacted; never printed/persisted; synthetic data only.
- Raw keys stay endpoint-local; P5/P6 modules read-only.

## Current task rule
- P4-12 allowed files: benchmark script/results, benchmark test, `docs/PQC.md`, `.claude/p4-brief.md`.
- No commits/pushes unless user asks. Do not start P4-13.
