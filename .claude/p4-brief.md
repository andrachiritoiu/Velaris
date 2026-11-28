# P4 Brief — OrbitalShield C3-ORBIT

## Repo / environment
- Branch: `feature/pqc-security`; remote at `9cda84b` plus uncommitted P4-10 work.
- PR #25 is open for P4-09.
- Windows 11 x64, Python 3.12.8 in `.venv`.
- liboqs-python 0.16.0.2 / native liboqs 0.16.0; cryptography 50.0.2; pytest 9.2.0.
- pydantic 2.14.4 installed locally for P5; **not in `requirements.txt`**.
- Pyright 1.1.414 in `.venv`; use a temporary root config with `extraPaths: ["backend"]`.
- Baseline before P4-10: 124 tests; after P4-10: 132 tests.

## Implemented (verified)
- `backend/app/security/pqc.py`: ML-KEM-768 provider.
- `key_derivation.py`: HKDF-SHA256 directional + confirmation keys.
- `authentication.py`: ML-DSA-65 + `TrustStore`.
- `handshake.py`: authenticated offer/response, transcript binding, HMAC confirmation.
- `session.py`: PENDING/ACTIVE/EXPIRED/CLOSED/FAILED lifecycle, TTL, rotation.
- `pqc_provider.py`: P5 `KeyProvider` (`KeySource.PQC`), directional/rotate/invalidate extensions, `PQCKeyEvent` evidence log (session ID, source, duration).
- `communication_adapter.py`: endpoint-local TX/RX key access.
- Tests: `test_pqc.py` (28), `test_key_derivation.py` (38), `test_ml_kem_smoke.py` (7), `test_handshake.py` (20), `test_session.py` (11), `test_pqc_provider.py` (13), `test_pqc_communication.py` (7), `test_pqc_fallback.py` (8).
- `docs/PQC.md` documents P4-01 through P4-10.

## P4-10 fallback facts
- P5 real `KeyManager`/policies/emulated QKD drive fallback; P4 never selects sources.
- QKD unavailable/exhaustion → PQC fallback; `QKD_ONLY` blocks; failed PQC auth blocks.
- Coordinated retirement done by test/orchestrator across both endpoint providers; no remote-close message.
- Measured local recovery: median 1.73 ms, max 2.89 ms (5 runs, in-process lab).

## P6 status
- **P6 is absent**; AES-GCM/nonce/AAD/anti-replay use a test-only `StubAESGCMChannel`. Stub-based, not real integration.

## P5 integration gap
- P5's `tests/security/test_qkd_p4_integration.py` expects `app.security.pqc_key_provider.PQCKeyProvider(links=...)`; P4 exposes `app.security.pqc_provider.PQCKeyProvider`, so 2 tests skip.
- `pydantic` missing from `requirements.txt`.

## Not implemented
- P4-11 is not started.
- No real P6/AES-GCM/transport, network transport, persistence, QKD policy, or remote session-close.

## Conventions
- Exceptions derive from `PQCError` or P5 `KeyManagementError` at the boundary.
- Secrets wrapped/redacted; never printed, persisted, or in metadata.
- Raw keys stay endpoint-local; canonical JSON; fail closed; no custom primitives.

## Current task rule
- P4-10 allowed files: `pqc_provider.py`, `session.py`, `communication_adapter.py`, `test_pqc_fallback.py`, `docs/PQC.md`.
- No commits/pushes/merges unless the user asks. Do not start P4-11.
