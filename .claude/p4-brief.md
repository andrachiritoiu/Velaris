# P4 Brief — OrbitalShield C3-ORBIT

## Repo / environment
- Branch: `feature/pqc-security` (remote `c326e67`); working tree has uncommitted P4-04 work at time of writing.
- Windows 11 x64, Python 3.12.8 in `.venv`.
- liboqs-python 0.16.0.2 / native liboqs 0.16.0; cryptography 50.0.2; pytest 9.2.0.
- Baseline before P4-06: 73 tests passing.

## Implemented (verified)
- `backend/app/security/pqc.py`: ML-KEM-768 provider (`MLKEMProvider`, `MLKEMReceiver`, `SharedSecret`).
- `backend/app/security/key_derivation.py`: HKDF-SHA256 directional `SessionKey`s, `SessionContext`, canonical JSON, salt = SHA-256 transcript.
- `backend/tests/test_pqc.py` (28) and `test_key_derivation.py` (38); P4-02 tests (7).
- `scripts/check_pqc_environment.py`, `scripts/ml_kem_smoke_test.py`.
- `docs/PQC.md` documents P4-01 through P4-04.

## Not implemented
- P4-05 ML-DSA provider was skipped; ML-DSA-65 must be added in `authentication.py` for P4-06.
- No `handshake.py`, no session manager, no AES-GCM payload encryption, no QKD integration.
- Pyright is not installed; pytest is the executable validation.

## Conventions
- Exceptions derive from `PQCError`; secrets wrapped with redacted `repr` and `matches()`.
- Receiver/signing contexts use context managers; fail closed; no custom primitives.
- Canonical JSON: sorted keys, no whitespace, ASCII.
- Synthetic identities/data only. Never print keys or shared secrets.

## P4-06 scope
- Allowed: `authentication.py`, `handshake.py`, `key_derivation.py`, `test_handshake.py`, `docs/PQC.md`.
- Authenticated ML-KEM + ML-DSA handshake with transcript binding, directional HKDF keys, HMAC key confirmation, replay/downgrade rejection.
- Do not start P4-07. No commits, pushes, or merges.
