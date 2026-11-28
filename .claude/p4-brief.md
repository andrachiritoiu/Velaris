# P4 Brief — OrbitalShield C3-ORBIT

## Repo / environment
- Branch: `feature/pqc-security`; remote at `9f8879c` plus uncommitted P4-11.1 work.
- Windows 11 x64, Python 3.12.8 in `.venv`.
- liboqs-python 0.16.0.2 / native liboqs 0.16.0; cryptography 50.0.2; pytest 9.2.0.
- requirements pins P5 pydantic/fastapi/httpx; all installed for combined tests.
- Pyright 1.1.414 installed; use a temporary root config with `extraPaths: ["backend"]`.
- pytest-cov is not installed; coverage unavailable.
- Baseline before P4-11.1: 149 P4 tests; after: 156. Combined P4+P5 security: 409.

## Implemented (verified)
- `pqc.py`, `key_derivation.py`, `authentication.py`, `handshake.py`, `session.py`, `pqc_provider.py`, `communication_adapter.py`.
- Tests: `test_pqc.py` (28), `test_key_derivation.py` (38), `test_ml_kem_smoke.py` (7), `test_handshake.py` (21), `test_session.py` (12), `test_pqc_provider.py` (20), `test_pqc_communication.py` (9), `test_pqc_fallback.py` (10), `test_authentication.py` (10).
- `docs/PQC.md` documents P4-01 through P4-11.1.

## P4-11.1 link-binding fix
- Vulnerability reproduced pre-fix: `_session_for_link` checked only `peer_id`; cross-link retrieval succeeded for duplicate and reversed endpoint pairs.
- Fix: optional `link_id` in signed offer/response payloads, transcript hash, HKDF salt, session metadata; provider enforces equality in `get_key`, `get_key_by_id`, `_session_for_link`, rotation.
- Unbound/mismatched sessions fail closed. Duplicate unordered endpoint pairs now get independent link-bound sessions.
- Tests: same-link succeeds; cross-link/reversed rejected; distinct sessions; unbound rejected; rotation retains link.

## Integration / docs verification
- P5 `security/pqc_bridge.py` routes KeyManager to endpoint-local providers; 18 bridge/integration/demo tests pass.
- P6 real `security/encryption.py` + `p6_transport.py`; P4↔P6 lab passes.
- PR #27's 368-test claim verified at head `437cdc7`: 368 passed, 1 warning, 0 skipped. Merge `5875e36`: 376; current combined: 409.

## Not implemented
- P4-12 not started.
- No production network transport, persistence, or remote session-close.

## Conventions
- Exceptions derive from `PQCError` or P5 `KeyManagementError` at the boundary.
- Secrets wrapped/redacted; never printed/persisted; synthetic data only.
- Raw keys stay endpoint-local; P5/P6 modules read-only.

## Current task rule
- P4-11.1 allowed files: `pqc_provider.py`, `session.py`, `handshake.py`, P4 tests, `docs/PQC.md`, `.claude/p4-brief.md`.
- User requested commit/push/PR after validation. Do not start P4-12.
