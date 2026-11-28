#!/usr/bin/env python3
"""P4-02/P4-03 ML-KEM-768 key-establishment smoke test.

This script demonstrates genuine ML-KEM-768 (FIPS 203) key establishment
between two logical endpoints through the reusable provider interface in
``backend/app/security/pqc.py``:

    1. The receiver generates a key pair and exposes only its public key.
    2. The sender encapsulates a fresh shared secret with that public key
       and obtains a KEM ciphertext.
    3. Only the KEM ciphertext is given to the receiver.
    4. The receiver decapsulates it with its private key.
    5. Both secrets are compared inside this process.

This is the application-level demonstration. Low-level coverage of the
liboqs binding itself remains in ``backend/tests/test_ml_kem_smoke.py``;
provider-level coverage is in ``backend/tests/test_pqc.py``.

ML-KEM is a Key Encapsulation Mechanism, not a payload encryption scheme.
Its output is a shared symmetric key plus a KEM ciphertext; encrypting
application data is the job of an AEAD such as AES-256-GCM.

Secrets and private keys are never printed, returned, or persisted. This
is a functional smoke test, not a formal cryptographic validation or an
authenticated protocol.

Exit codes:
    0  all checks passed
    1  a mandatory check failed
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.security.pqc import (  # noqa: E402 - path setup must run first
    MLKEM768_CIPHERTEXT_BYTES,
    MLKEM768_PUBLIC_KEY_BYTES,
    MLKEM768_SHARED_SECRET_BYTES,
    MLKEMProvider,
    PQCError,
    SharedSecret,
)

INDEPENDENT_SESSIONS = 3
REPEATED_ROUND_TRIPS = 20


class SmokeTestError(RuntimeError):
    """A mandatory smoke-test check failed."""


@dataclass(frozen=True)
class RoundTripResult:
    """Metadata from one key-establishment round trip (no secret material)."""

    public_key_bytes: int
    ciphertext_bytes: int
    sender_secret_bytes: int
    receiver_secret_bytes: int
    secrets_match: bool


def _round_trip(
    provider: MLKEMProvider,
) -> Tuple[RoundTripResult, SharedSecret, SharedSecret]:
    """Run one full exchange through the provider public interface.

    The secrets are returned only to this local process for the equality
    assertion; they are never printed or persisted.
    """
    with provider.create_receiver() as receiver:
        public_key = receiver.generate_keypair()
        encapsulated = provider.encapsulate(public_key)
        receiver_secret = receiver.decapsulate(encapsulated.ciphertext)

    if len(public_key) != MLKEM768_PUBLIC_KEY_BYTES:
        raise SmokeTestError(
            "Public key size mismatch: expected "
            f"{MLKEM768_PUBLIC_KEY_BYTES}, observed {len(public_key)}"
        )
    if len(encapsulated.ciphertext) != MLKEM768_CIPHERTEXT_BYTES:
        raise SmokeTestError(
            "KEM ciphertext size mismatch: expected "
            f"{MLKEM768_CIPHERTEXT_BYTES}, observed "
            f"{len(encapsulated.ciphertext)}"
        )
    if len(encapsulated.shared_secret) != MLKEM768_SHARED_SECRET_BYTES:
        raise SmokeTestError(
            "Sender shared secret size mismatch: expected "
            f"{MLKEM768_SHARED_SECRET_BYTES}, observed "
            f"{len(encapsulated.shared_secret)}"
        )
    if len(receiver_secret) != MLKEM768_SHARED_SECRET_BYTES:
        raise SmokeTestError(
            "Receiver shared secret size mismatch: expected "
            f"{MLKEM768_SHARED_SECRET_BYTES}, observed {len(receiver_secret)}"
        )

    matched = encapsulated.shared_secret.matches(receiver_secret)
    result = RoundTripResult(
        public_key_bytes=len(public_key),
        ciphertext_bytes=len(encapsulated.ciphertext),
        sender_secret_bytes=len(encapsulated.shared_secret),
        receiver_secret_bytes=len(receiver_secret),
        secrets_match=matched,
    )
    return result, encapsulated.shared_secret, receiver_secret


def _fail(message: str) -> int:
    print(f"[FAIL] {message}")
    print("\nFinal result: FAILED")
    return 1


def main() -> int:
    print("========================================")
    print("OrbitalShield - C3-ORBIT")
    print("P4-02/P4-03 | ML-KEM-768 Smoke Test")
    print("========================================")
    print()

    try:
        provider = MLKEMProvider()
        metadata = provider.metadata()
    except PQCError as exc:
        return _fail(f"Provider initialization: {exc}")

    print(f"Algorithm: {metadata.algorithm}")
    print("PQC library: liboqs-python (Open Quantum Safe)")
    print(
        f"Library version: {metadata.library_version} "
        f"(native liboqs {metadata.native_library_version})"
    )
    print(
        f"Python: {platform.python_version()} on "
        f"{platform.system()} {platform.machine()}"
    )
    print()

    print(f"[PASS] {metadata.algorithm} availability")
    print("[PASS] Standardized object sizes (FIPS 203 metadata)")
    print(f"       Encapsulation key: {metadata.public_key_bytes} bytes")
    print(f"       Decapsulation key: {metadata.secret_key_bytes} bytes")
    print(f"       KEM ciphertext: {metadata.ciphertext_bytes} bytes")
    print(f"       Shared secret: {metadata.shared_secret_bytes} bytes")
    print()

    try:
        result, sender_secret, receiver_secret = _round_trip(provider)
    except (PQCError, SmokeTestError) as exc:
        return _fail(f"Key establishment: {exc}")

    print("[PASS] Receiver key generation")
    print(f"       Public key size: {result.public_key_bytes} bytes")
    print()
    print("[PASS] Sender encapsulation")
    print(f"       KEM ciphertext size: {result.ciphertext_bytes} bytes")
    print(f"       Sender shared secret size: {result.sender_secret_bytes} bytes")
    print()
    print("[PASS] Receiver decapsulation")
    print(f"       Receiver shared secret size: {result.receiver_secret_bytes} bytes")
    print()
    if not result.secrets_match:
        return _fail("Shared secrets match")
    print("[PASS] Shared secrets match")
    print()

    # Independent sessions: every session must match internally, and
    # fresh sessions must not reuse the same shared secret. A handful of
    # sessions does not prove RNG quality; it only catches obvious reuse
    # bugs in this wiring.
    try:
        sessions = [
            _round_trip(provider) for _ in range(INDEPENDENT_SESSIONS)
        ]
    except (PQCError, SmokeTestError) as exc:
        return _fail(f"Independent session checks: {exc}")

    session_matches = sum(1 for r, _, _ in sessions if r.secrets_match)
    distinct_secrets = len(
        {receiver_secret.reveal() for _, _, receiver_secret in sessions}
    )
    if session_matches != INDEPENDENT_SESSIONS:
        return _fail(
            "Independent session checks: "
            f"{session_matches}/{INDEPENDENT_SESSIONS} matching"
        )
    if distinct_secrets != INDEPENDENT_SESSIONS:
        return _fail(
            "Independent session checks: "
            f"only {distinct_secrets}/{INDEPENDENT_SESSIONS} distinct secrets"
        )
    print(
        "[PASS] Independent session checks: "
        f"{session_matches}/{INDEPENDENT_SESSIONS} matching, "
        f"{distinct_secrets}/{INDEPENDENT_SESSIONS} distinct secrets"
    )

    try:
        round_trips = [
            _round_trip(provider) for _ in range(REPEATED_ROUND_TRIPS)
        ]
    except (PQCError, SmokeTestError) as exc:
        return _fail(f"Repeated execution: {exc}")

    successful = sum(1 for r, _, _ in round_trips if r.secrets_match)
    if successful != REPEATED_ROUND_TRIPS:
        return _fail(
            f"Repeated execution: {successful}/{REPEATED_ROUND_TRIPS}"
        )
    print(f"[PASS] Repeated execution: {successful}/{REPEATED_ROUND_TRIPS}")
    print()
    print("Final result: SUCCESS")
    print("========================================")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
