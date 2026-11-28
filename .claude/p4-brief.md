# P4 Brief — OrbitalShield C3-ORBIT

## Repo / environment
- Branch: `feature/pqc-security`; remote at `e75f7ce` plus uncommitted P4-07 work.
- Windows 11 x64, Python 3.12.8 in `.venv`.
- liboqs-python 0.16.0.2 / native liboqs 0.16.0; cryptography 50.0.2; pytest 9.2.0.
- Pyright 1.1.414 installed in `.venv`; run from `backend/` with `--pythonpath ../.venv/Scripts/python.exe`.
- Baseline before P4-07: 93 tests; after P4-07: 104 tests.

## Implemented (verified)
- `backend/app/security/pqc.py`: ML-KEM-768 provider (`MLKEMProvider`, `MLKEMReceiver`, `SharedSecret`).
- `backend/app/security/key_derivation.py`: HKDF-SHA256 directional `SessionKey`s, `SessionContext`, `derive_confirmation_key`.
- `backend/app/security/authentication.py`: ML-DSA-65 signing/verification + `TrustStore`.
- `backend/app/security/handshake.py`: signed offer/response, transcript binding, HMAC key confirmation.
- `backend/app/security/session.py`: PENDING/ACTIVE/EXPIRED/CLOSED/FAILED lifecycle, TTL, rotation, concurrency-safe key access.
- Tests: `test_pqc.py` (28), `test_key_derivation.py` (38), `test_ml_kem_smoke.py` (7), `test_handshake.py` (20), `test_session.py` (11).
- `docs/PQC.md` documents P4-01 through P4-07.
- `scripts/check_pqc_environment.py`, `scripts/ml_kem_smoke_test.py`.

## Not implemented
- P4-08 is not started.
- No QKD integration, AES-GCM payload encryption, nonce/AAD handling, network transport, persistence, or session resumption.

## Conventions
- Exceptions derive from `PQCError`; secrets wrapped with redacted `repr` and `matches()`.
- Context managers for native contexts; fail closed; no custom primitives.
- Canonical JSON: sorted keys, no whitespace, ASCII.
- Synthetic identities/data only. Never print keys, secrets, MACs, or derived material.

## Current task rule
- P4-07 allowed files: `session.py`, minimal `handshake.py` compatibility, `test_session.py`, `docs/PQC.md`.
- No commits, pushes, or merges. Do not start P4-08.
