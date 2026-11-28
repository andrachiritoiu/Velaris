#!/usr/bin/env python3
"""Verify the P4 (post-quantum cryptography) development environment.

This script performs capability checks only. It does not generate, store,
or print private keys or shared secrets, and it does not implement any
cryptographic algorithm itself.

Checks:
    - Python version (>= 3.10, the liboqs-python requirement)
    - import of the official Open Quantum Safe Python bindings (oqs)
    - ML-KEM-768 (FIPS 203) availability
    - ML-DSA-65 (FIPS 204) availability
    - HKDF-SHA256 (RFC 5869) availability via cryptography
    - AES-256-GCM availability via cryptography
    - pytest availability

Algorithm names are discovered through liboqs' documented mechanism
lists, not by assuming a package name or private API.

Exit codes:
    0  all checks pass                                  -> READY
    1  a mandatory capability is unavailable            -> NOT READY
    2  only preferred capabilities are unavailable      -> PARTIAL
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass
from typing import Any, Optional, Tuple

MIN_PYTHON = (3, 10)

# Exact identifiers used by liboqs.
ML_KEM_768 = "ML-KEM-768"
ML_DSA_65 = "ML-DSA-65"


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single environment capability check."""

    label: str
    required: bool
    passed: bool
    detail: str = ""


def _check_python() -> CheckResult:
    version = platform.python_version()
    ok = sys.version_info[:2] >= MIN_PYTHON
    kind = "venv" if sys.prefix != sys.base_prefix else "system interpreter"
    return CheckResult(
        label="Python environment",
        required=True,
        passed=ok,
        detail=(
            f"Python {version} on {platform.system()} {platform.machine()} "
            f"({kind}); requires >= {MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
        ),
    )


def _check_pqc_import() -> Tuple[CheckResult, Optional[Any]]:
    try:
        import oqs  # type: ignore[import-not-found]
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - report the real failure
        # liboqs-python raises SystemExit(1) when its first-run native
        # build fails, so SystemExit is reported as an import failure too.
        return (
            CheckResult(
                label="PQC library import",
                required=True,
                passed=False,
                detail=f"{type(exc).__name__}: {exc}",
            ),
            None,
        )

    detail = (
        f"liboqs-python {oqs.oqs_python_version()}, "
        f"native liboqs {oqs.oqs_version()}"
    )
    return CheckResult("PQC library import", True, True, detail), oqs


def _check_ml_kem(oqs: Optional[Any]) -> CheckResult:
    label = f"{ML_KEM_768} available"
    if oqs is None:
        return CheckResult(label, True, False, "PQC library unavailable")
    try:
        enabled = ML_KEM_768 in oqs.get_enabled_kem_mechanisms()
        detail = (
            "listed by oqs.get_enabled_kem_mechanisms()"
            if enabled
            else "not listed by oqs.get_enabled_kem_mechanisms()"
        )
        return CheckResult(label, True, enabled, detail)
    except Exception as exc:  # noqa: BLE001
        return CheckResult(label, True, False, f"{type(exc).__name__}: {exc}")


def _check_ml_dsa(oqs: Optional[Any]) -> CheckResult:
    label = f"{ML_DSA_65} available"
    if oqs is None:
        return CheckResult(label, False, False, "PQC library unavailable")
    try:
        enabled = ML_DSA_65 in oqs.get_enabled_sig_mechanisms()
        detail = (
            "listed by oqs.get_enabled_sig_mechanisms()"
            if enabled
            else "not listed by oqs.get_enabled_sig_mechanisms()"
        )
        return CheckResult(label, False, enabled, detail)
    except Exception as exc:  # noqa: BLE001
        return CheckResult(label, False, False, f"{type(exc).__name__}: {exc}")


def _check_hkdf_sha256() -> CheckResult:
    label = "HKDF-SHA256 available"
    try:
        import cryptography
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        derived = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b"p4-01-synthetic-salt",
            info=b"p4-01-verification",
        ).derive(b"p4-01-synthetic-ikm")
        ok = len(derived) == 32
        detail = (
            f"cryptography {cryptography.__version__}; "
            "RFC 5869 derivation returned 32 bytes"
        )
        return CheckResult(label, True, ok, detail)
    except Exception as exc:  # noqa: BLE001
        return CheckResult(label, True, False, f"{type(exc).__name__}: {exc}")


def _check_aes_256_gcm() -> CheckResult:
    label = "AES-GCM available"
    try:
        import cryptography
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        key = AESGCM.generate_key(bit_length=256)
        cipher = AESGCM(key)
        nonce = bytes(12)
        aad = b"p4-01-verification"
        plaintext = b"p4-01-synthetic-plaintext"
        ciphertext = cipher.encrypt(nonce, plaintext, aad)
        ok = cipher.decrypt(nonce, ciphertext, aad) == plaintext
        detail = (
            f"cryptography {cryptography.__version__}; "
            "AES-256-GCM encrypt/decrypt roundtrip succeeded"
        )
        return CheckResult(label, True, ok, detail)
    except Exception as exc:  # noqa: BLE001
        return CheckResult(label, True, False, f"{type(exc).__name__}: {exc}")


def _check_pytest() -> CheckResult:
    label = "pytest available"
    try:
        import pytest

        return CheckResult(label, True, True, f"pytest {pytest.__version__}")
    except Exception as exc:  # noqa: BLE001
        return CheckResult(label, True, False, f"{type(exc).__name__}: {exc}")


def main() -> int:
    pqc_import, oqs = _check_pqc_import()
    results = [
        _check_python(),
        pqc_import,
        _check_ml_kem(oqs),
        _check_ml_dsa(oqs),
        _check_hkdf_sha256(),
        _check_aes_256_gcm(),
        _check_pytest(),
    ]

    for result in results:
        if result.passed:
            status = "PASS"
        elif result.required:
            status = "FAIL"
        else:
            status = "WARN"
        print(f"[{status}] {result.label}: {result.detail}")

    mandatory_failures = [r for r in results if r.required and not r.passed]
    preferred_failures = [r for r in results if not r.required and not r.passed]

    if mandatory_failures:
        print("\nP4 environment validation: NOT READY")
        return 1
    if preferred_failures:
        print("\nP4 environment validation: PARTIAL")
        return 2

    print("\nP4 environment validation: READY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
