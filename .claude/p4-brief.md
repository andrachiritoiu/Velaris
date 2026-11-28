# P4 Brief — OrbitalShield C3-ORBIT

## Repo / environment
- Branch: `feature/pqc-security`; local merge of `origin/master` at `f79f8ce` plus uncommitted P4-10 work.
- Windows 11 x64, Python 3.12.8 in `.venv`.
- liboqs-python 0.16.0.2 / native liboqs 0.16.0; cryptography 50.0.2; pytest 9.2.0.
- `requirements.txt` now pins pydantic/fastapi/httpx for P5.
- Pyright 1.1.414 in `.venv`; use a temporary root config with `extraPaths: ["backend"]`.
- Baseline before P4-10: 124; after P4-10 + merge: 134 tests.

## Implemented (verified)
- `backend/app/security/pqc.py`: ML-KEM-768 provider.
- `key_derivation.py`: HKDF-SHA256 directional + confirmation keys.
- `authentication.py`: ML-DSA-65 + `TrustStore`.
- `handshake.py`: authenticated offer/response, transcript binding, HMAC confirmation.
- `session.py`: PENDING/ACTIVE/EXPIRED/CLOSED/FAILED lifecycle, TTL, rotation.
- `pqc_provider.py`: P5 `KeyProvider` (`KeySource.PQC`), directional/rotate/invalidate extensions, `PQCKeyEvent` evidence log.
- `communication_adapter.py`: endpoint-local TX/RX key access.
- Tests: `test_pqc.py` (28), `test_key_derivation.py` (38), `test_ml_kem_smoke.py` (7), `test_handshake.py` (20), `test_session.py` (11), `test_pqc_provider.py` (13), `test_pqc_communication.py` (7), `test_pqc_fallback.py` (9).
- `docs/PQC.md` documents P4-01 through P4-10.

## Cross-team integration (now present)
- P5 `security/pqc_bridge.py` routes one KeyManager to endpoint-local P4 providers; bridge/integration/demo tests: 18 passing.
- P6 real modules: `security/encryption.py` (AES-GCM, replay window) and `backend/app/security/p6_transport.py`; `backend/tests/test_p4_p6_lab.py` passes.
- P4-10 post-fallback traffic uses real P6 `Traffic`; P4-09 stub remains only in its isolated tests.
- Measured fallback + P6 frame recovery: median 2.13 ms, max 3.86 ms (5 in-process runs).

## Not implemented
- P4-11 is not started.
- No production network transport, persistence, or remote session-close notification.

## Conventions
- Exceptions derive from `PQCError` or P5 `KeyManagementError` at the boundary.
- Secrets wrapped/redacted; never printed, persisted, or in metadata.
- Raw keys stay endpoint-local; canonical JSON; fail closed; no custom primitives.
- Synthetic identities/data only; QKD emulated by P5.

## Current task rule
- P4-10 allowed files: `pqc_provider.py`, `session.py`, `communication_adapter.py`, `test_pqc_fallback.py`, `docs/PQC.md`.
- No commits/pushes/merges unless the user asks. Do not start P4-11.
