#!/usr/bin/env python3
"""P4-02 ML-KEM-768 key-establishment smoke test.

This script demonstrates genuine ML-KEM-768 (FIPS 203) key establishment
between two logical endpoints in one local process:

    1. The receiver generates a key pair and exposes only its public key.
    2. The sender encapsulates a fresh shared secret with that public key
       and obtains a KEM ciphertext.
    3. Only the KEM ciphertext is given to the receiver.
    4. The receiver decapsulates it with its private key.
    5. Both secrets are compared inside this process.

ML-KEM is a Key Encapsulation Mechanism, not a payload encryption scheme.
Its output is a shared symmetric key plus a KEM ciphertext; encrypting
application data is the job of an AEAD such as AES-256-GCM.

Secrets and private keys are never printed, returned, or persisted. The
private-key size is read from liboqs algorithm metadata, so the key is not
exported. This is a functional smoke test, not a formal cryptographic
validation or an authenticated protocol.

Exit codes:
    0  all checks passed
    1  a mandatory check failed
"""

from __future__ import annotations

import hmac
import platform
import sys
from dataclasses import dataclass
from typing import Dict, Tuple

ALGORITHM = "ML-KEM-768"

# Standardized object sizes from NIST FIPS 203 for ML-KEM-768.
EXPECTED_PUBLIC_KEY_BYTES = 1184
EXPECTED_SECRET_KEY_BYTES = 2400
EXPECTED_CIPHERTEXT_BYTES = 1088
EXPECTED_SHARED_SECRET_BYTES = 32
EXPECTED_NIST_LEVEL = 3

INDEPENDENT_SESSIONS = 3
REPEATED_ROUND_TRIPS = 20

try:
    import oqs  # type: ignore[import-not-found]
except (Exception, SystemExit) as exc:  # noqa: BLE001 - report the real failure
    oqs = None  # type: ignore[assignment]
    OQS_IMPORT_ERROR = exc
else:
    OQS_IMPORT_ERROR = None


class SmokeTestError(RuntimeError):
    """A mandatory smoke-test phase failed."""

    def __init__(self, phase: str, cause: BaseException) -> None:
        super().__init__(f"{phase} failed: {type(cause).__name__}: {cause}")
        self.phase = phase


@dataclass(frozen=True)
class RoundTripResult:
    """Metadata from one key-establishment round trip (no secret material)."""

    public_key_bytes: int
    secret_key_bytes: int
    ciphertext_bytes: int
    sender_secret_bytes: int
    receiver_secret_bytes: int
    secrets_match: bool


def _new_context(role: str):
    """Create an independent liboqs KEM context for one logical endpoint."""
    try:
        return oqs.KeyEncapsulation(ALGORITHM)
    except Exception as exc:  # noqa: BLE001
        raise SmokeTestError(f"{role} context initialization", exc) from exc


def _algorithm_metadata() -> Dict[str, int]:
    """Read standardized sizes from liboqs metadata (no key material)."""
    with _new_context("Algorithm metadata") as kem:
        details = dict(kem.details)

    expected = {
        "length_public_key": EXPECTED_PUBLIC_KEY_BYTES,
        "length_secret_key": EXPECTED_SECRET_KEY_BYTES,
        "length_ciphertext": EXPECTED_CIPHERTEXT_BYTES,
        "length_shared_secret": EXPECTED_SHARED_SECRET_BYTES,
    }
    for field, expected_value in expected.items():
        observed = details.get(field)
        if observed != expected_value:
            raise SmokeTestError(
                f"Algorithm metadata ({field})",
                ValueError(f"expected {expected_value} bytes, observed {observed}"),
            )
    if details.get("claimed_nist_level") != EXPECTED_NIST_LEVEL:
        raise SmokeTestError(
            "Algorithm metadata (claimed NIST level)",
            ValueError(
                f"expected {EXPECTED_NIST_LEVEL}, "
                f"observed {details.get('claimed_nist_level')}"
            ),
        )
    return {
        "public_key": details["length_public_key"],
        "secret_key": details["length_secret_key"],
        "ciphertext": details["length_ciphertext"],
        "shared_secret": details["length_shared_secret"],
    }


def _round_trip() -> Tuple[RoundTripResult, bytes, bytes]:
    """Run one full ML-KEM-768 exchange.

    The secrets are returned only to the local caller for the equality
    assertion; they are never printed or persisted.
    """
    with _new_context("Receiver") as receiver, _new_context("Sender") as sender:
        try:
            public_key = receiver.generate_keypair()
        except Exception as exc:  # noqa: BLE001
            raise SmokeTestError("Receiver key generation", exc) from exc
        if len(public_key) != EXPECTED_PUBLIC_KEY_BYTES:
            raise SmokeTestError(
                "Public key size validation",
                ValueError(
                    f"expected {EXPECTED_PUBLIC_KEY_BYTES} bytes, "
                    f"observed {len(public_key)}"
                ),
            )

        try:
            ciphertext, sender_secret = sender.encap_secret(public_key)
        except Exception as exc:  # noqa: BLE001
            raise SmokeTestError("Sender encapsulation", exc) from exc
        if len(ciphertext) != EXPECTED_CIPHERTEXT_BYTES:
            raise SmokeTestError(
                "KEM ciphertext size validation",
                ValueError(
                    f"expected {EXPECTED_CIPHERTEXT_BYTES} bytes, "
                    f"observed {len(ciphertext)}"
                ),
            )
        if len(sender_secret) != EXPECTED_SHARED_SECRET_BYTES:
            raise SmokeTestError(
                "Sender shared secret size validation",
                ValueError(
                    f"expected {EXPECTED_SHARED_SECRET_BYTES} bytes, "
                    f"observed {len(sender_secret)}"
                ),
            )

        # Only the KEM ciphertext crosses this boundary.
        try:
            receiver_secret = receiver.decap_secret(ciphertext)
        except Exception as exc:  # noqa: BLE001
            raise SmokeTestError("Receiver decapsulation", exc) from exc
        if len(receiver_secret) != EXPECTED_SHARED_SECRET_BYTES:
            raise SmokeTestError(
                "Receiver shared secret size validation",
                ValueError(
                    f"expected {EXPECTED_SHARED_SECRET_BYTES} bytes, "
                    f"observed {len(receiver_secret)}"
                ),
            )

        matched = hmac.compare_digest(sender_secret, receiver_secret)
        result = RoundTripResult(
            public_key_bytes=len(public_key),
            secret_key_bytes=receiver.details["length_secret_key"],
            ciphertext_bytes=len(ciphertext),
            sender_secret_bytes=len(sender_secret),
            receiver_secret_bytes=len(receiver_secret),
            secrets_match=matched,
        )
        return result, sender_secret, receiver_secret


def main() -> int:
    print("========================================")
    print("OrbitalShield - C3-ORBIT")
    print("P4-02 | ML-KEM-768 Smoke Test")
    print("========================================")
    print()

    if oqs is None:
        print(
            "[FAIL] PQC library import: "
            f"{type(OQS_IMPORT_ERROR).__name__}: {OQS_IMPORT_ERROR}"
        )
        print("\nFinal result: FAILED")
        return 1

    print(f"Algorithm: {ALGORITHM}")
    print("PQC library: liboqs-python (Open Quantum Safe)")
    print(
        f"Library version: {oqs.oqs_python_version()} "
        f"(native liboqs {oqs.oqs_version()})"
    )
    print(f"Python: {platform.python_version()} on {platform.system()} {platform.machine()}")
    print()

    try:
        if not oqs.is_kem_enabled(ALGORITHM):
            print(f"[FAIL] {ALGORITHM} availability: mechanism is not enabled")
            print("\nFinal result: FAILED")
            return 1
        print(f"[PASS] {ALGORITHM} availability")

        metadata = _algorithm_metadata()
        print("[PASS] Standardized object sizes (FIPS 203 metadata)")
        print(f"       Encapsulation key: {metadata['public_key']} bytes")
        print(f"       Decapsulation key: {metadata['secret_key']} bytes")
        print(f"       KEM ciphertext: {metadata['ciphertext']} bytes")
        print(f"       Shared secret: {metadata['shared_secret']} bytes")
        print()

        result, sender_secret, receiver_secret = _round_trip()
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
            print("[FAIL] Shared secrets match")
            print("\nFinal result: FAILED")
            return 1
        print("[PASS] Shared secrets match")
        print()

        # Independent sessions: every session must match internally, and
        # fresh sessions must not reuse the same shared secret. A handful
        # of sessions does not prove RNG quality; it only catches obvious
        # reuse bugs in this wiring.
        sessions = [_round_trip() for _ in range(INDEPENDENT_SESSIONS)]
        session_matches = sum(1 for r, _, _ in sessions if r.secrets_match)
        distinct_secrets = len({receiver_secret for _, _, receiver_secret in sessions})
        if session_matches != INDEPENDENT_SESSIONS:
            print(
                "[FAIL] Independent session checks: "
                f"{session_matches}/{INDEPENDENT_SESSIONS} matching"
            )
            print("\nFinal result: FAILED")
            return 1
        if distinct_secrets != INDEPENDENT_SESSIONS:
            print(
                "[FAIL] Independent session checks: "
                f"only {distinct_secrets}/{INDEPENDENT_SESSIONS} distinct secrets"
            )
            print("\nFinal result: FAILED")
            return 1
        print(
            "[PASS] Independent session checks: "
            f"{session_matches}/{INDEPENDENT_SESSIONS} matching, "
            f"{distinct_secrets}/{INDEPENDENT_SESSIONS} distinct secrets"
        )

        round_trips = [_round_trip() for _ in range(REPEATED_ROUND_TRIPS)]
        successful = sum(1 for r, _, _ in round_trips if r.secrets_match)
        if successful != REPEATED_ROUND_TRIPS:
            print(
                f"[FAIL] Repeated execution: "
                f"{successful}/{REPEATED_ROUND_TRIPS}"
            )
            print("\nFinal result: FAILED")
            return 1
        print(f"[PASS] Repeated execution: {successful}/{REPEATED_ROUND_TRIPS}")
        print()
        print("Final result: SUCCESS")
        print("========================================")
        return 0
    except SmokeTestError as exc:
        print(f"[FAIL] {exc.phase}: {exc}")
        print("\nFinal result: FAILED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
