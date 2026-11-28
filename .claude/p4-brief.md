# P4 Brief — OrbitalShield C3-ORBIT

## Repo / environment
- Branch: `feature/pqc-security`; remote at `fa768ed` plus uncommitted P4-09 work.
- PR #21 is open for P4-07/P4-08.
- Windows 11 x64, Python 3.12.8 in `.venv`.
- liboqs-python 0.16.0.2 / native liboqs 0.16.0; cryptography 50.0.2; pytest 9.2.0.
- pydantic 2.14.4 installed locally for P5 contract; **not in `requirements.txt`**.
- Pyright 1.1.414 in `.venv`; run with a temporary root config and `extraPaths: ["backend"]`.
- Baseline before P4-09: 117 tests; after P4-09: 124 tests.

## Implemented (verified)
- `backend/app/security/pqc.py`: ML-KEM-768 provider.
- `key_derivation.py`: HKDF-SHA256 directional keys + confirmation keys.
- `authentication.py`: ML-DSA-65 + `TrustStore`.
- `handshake.py`: authenticated offer/response, transcript binding, HMAC confirmation.
- `session.py`: PENDING/ACTIVE/EXPIRED/CLOSED/FAILED lifecycle, TTL, rotation.
- `pqc_provider.py`: P5 `KeyProvider` (`KeySource.PQC`) + directional/rotate/invalidate extensions.
- `communication_adapter.py`: endpoint-local TX/RX key access for P6.
- Tests: `test_pqc.py` (28), `test_key_derivation.py` (38), `test_ml_kem_smoke.py` (7), `test_handshake.py` (20), `test_session.py` (11), `test_pqc_provider.py` (13), `test_pqc_communication.py` (7).
- `docs/PQC.md` documents P4-01 through P4-09.

## P6 status
- **P6 is absent** from this repo and has no remote branch.
- P4-09 provides only the P4-side key adapter; AES-GCM/nonce/AAD/anti-replay are validated with a test-only `StubAESGCMChannel` using `cryptography`.
- This is stub-based, not completed P6 integration.

## P5 integration gap (post-merge)
- `tests/security/test_qkd_p4_integration.py` expects `app.security.pqc_key_provider.PQCKeyProvider(links=...)` serving both endpoints.
- P4 exposes `app.security.pqc_provider.PQCKeyProvider(endpoint_id, session_manager, links)` (endpoint-local), so the 2 P5 tests skip. Needs P4/P5 coordination.
- `pydantic` remains missing from `requirements.txt`.

## Not implemented
- P4-10 is not started.
- No real AES-GCM/transport, network transport, persistence, QKD policy, or remote session-close notification.

## Conventions
- Exceptions derive from `PQCError` or P5 `KeyManagementError` at the boundary.
- Secrets wrapped/redacted; never printed, persisted, or included in metadata.
- Raw session keys stay endpoint-local; never send them over network APIs.
- Canonical JSON; context managers; fail closed; no custom primitives.
- Synthetic identities/data only.

## Current task rule
- P4-09 allowed files: `pqc_provider.py`, `session.py`, `communication_adapter.py`, `test_pqc_communication.py`, `docs/PQC.md`.
- No commits/pushes/merges unless the user asks. Do not start P4-10.
