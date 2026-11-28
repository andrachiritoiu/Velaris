# P4 Brief — OrbitalShield C3-ORBIT

## Repo / environment
- Branch: `feature/pqc-security`; remote at `b43cfea` plus uncommitted P4-08 work.
- Windows 11 x64, Python 3.12.8 in `.venv`.
- liboqs-python 0.16.0.2 / native liboqs 0.16.0; cryptography 50.0.2; pytest 9.2.0.
- pydantic 2.14.4 installed locally for P5 contract; **not in `requirements.txt`**.
- Pyright 1.1.414 in `.venv`; P4-08 run used a temporary root config with `extraPaths: ["backend"]`.
- Baseline before P4-08: 104 tests; after P4-08: 117 tests.

## Implemented (verified)
- `backend/app/security/pqc.py`: ML-KEM-768 provider.
- `key_derivation.py`: HKDF-SHA256 directional keys + confirmation keys.
- `authentication.py`: ML-DSA-65 + `TrustStore`.
- `handshake.py`: authenticated offer/response, transcript binding, HMAC confirmation.
- `session.py`: PENDING/ACTIVE/EXPIRED/CLOSED/FAILED lifecycle, TTL, rotation.
- `pqc_provider.py`: P5 `KeyProvider` implementation (`KeySource.PQC`), plus directional/rotate/invalidate extensions.
- Tests: `test_pqc.py` (28), `test_key_derivation.py` (38), `test_ml_kem_smoke.py` (7), `test_handshake.py` (20), `test_session.py` (11), `test_pqc_provider.py` (13).
- P5 contracts/KeyManager: 48 tests passing with pydantic installed.
- `docs/PQC.md` documents P4-01 through P4-08.

## P5 contract facts
- `security/key_provider.py`: `KeyProvider` Protocol, `KeySource.PQC`, 32-byte `KeyMaterial`, one-time delivery, `get_key`/`get_key_by_id`, `KeyNotFound`/`KeyUnavailable`.
- P5 `KeyManager(pqc_provider=...)` consumes the provider; integration tested for real.
- P5 modules are read-only; P5 owns QKD, pools, policy, fallback.

## Not implemented
- P4-09 is not started.
- No AES-GCM, nonce/AAD, network transport, persistence, QKD policy, or remote session-close notification.

## Conventions
- Exceptions derive from `PQCError` or P5 `KeyManagementError` at the boundary.
- Secrets wrapped/redacted; never printed, persisted, or included in metadata.
- Canonical JSON; context managers; fail closed; no custom primitives.
- Synthetic identities/data only.

## Current task rule
- P4-08 allowed files: `pqc_provider.py`, minimal `session.py`, `test_pqc_provider.py`, `docs/PQC.md`.
- User requested commit, push, and PR after validation. Do not start P4-09.
