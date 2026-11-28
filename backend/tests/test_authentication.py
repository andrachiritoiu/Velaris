"""P4-11 security tests for the ML-DSA-65 authentication module.

Uses real liboqs ML-DSA-65 operations. Private keys stay inside their
contexts; no key or signature material is printed.
"""

from __future__ import annotations

import json

import pytest

from app.security import authentication as auth_module
from app.security.authentication import (
    ALGORITHM_ML_DSA_65,
    MLDSA65_NIST_LEVEL,
    MLDSA65_PUBLIC_KEY_BYTES,
    MLDSA65_SECRET_KEY_BYTES,
    MLDSA65_SIGNATURE_BYTES,
    AuthenticationError,
    InvalidSignatureEncodingError,
    InvalidVerificationKeyError,
    MLDSASigningKey,
    SignatureContextClosedError,
    TrustStore,
    UnknownIdentityError,
    UnsupportedSignatureAlgorithmError,
    validate_identity,
    verify_signature,
)
from app.security.pqc import PQCUnavailableError

MESSAGE = b"orbital-shield synthetic authentication message"


def test_key_generation_sign_and_verify() -> None:
    with MLDSASigningKey.generate() as key:
        public_key = key.public_key
        assert len(public_key) == MLDSA65_PUBLIC_KEY_BYTES

        metadata = key.metadata()
        assert metadata["algorithm"] == ALGORITHM_ML_DSA_65
        assert metadata["algorithm_version"] == "FIPS204"
        assert metadata["nist_level"] == MLDSA65_NIST_LEVEL
        assert metadata["public_key_bytes"] == MLDSA65_PUBLIC_KEY_BYTES
        assert metadata["secret_key_bytes"] == MLDSA65_SECRET_KEY_BYTES
        assert metadata["signature_bytes"] == MLDSA65_SIGNATURE_BYTES

        signature = key.sign(MESSAGE)
        assert len(signature) == MLDSA65_SIGNATURE_BYTES
        assert verify_signature(public_key, MESSAGE, signature) is True

        # ML-DSA signatures are randomized; both must still verify.
        second = key.sign(MESSAGE)
        assert verify_signature(public_key, MESSAGE, second) is True


def test_tampered_message_signature_and_wrong_key_rejected() -> None:
    with MLDSASigningKey.generate() as key, (
        MLDSASigningKey.generate()
    ) as other:
        signature = key.sign(MESSAGE)

        assert (
            verify_signature(key.public_key, MESSAGE + b"!", signature)
            is False
        )

        tampered = bytearray(signature)
        tampered[0] ^= 0x01
        assert (
            verify_signature(key.public_key, MESSAGE, bytes(tampered))
            is False
        )

        assert (
            verify_signature(other.public_key, MESSAGE, signature) is False
        )


def test_malformed_verification_inputs_rejected() -> None:
    with MLDSASigningKey.generate() as key:
        signature = key.sign(MESSAGE)

        with pytest.raises(InvalidVerificationKeyError):
            verify_signature(b"\x00" * 10, MESSAGE, signature)
        with pytest.raises(InvalidVerificationKeyError):
            verify_signature("not-bytes", MESSAGE, signature)  # type: ignore[arg-type]
        with pytest.raises(InvalidSignatureEncodingError):
            verify_signature(key.public_key, MESSAGE, b"\x00" * 10)
        with pytest.raises(InvalidSignatureEncodingError):
            verify_signature(
                key.public_key, MESSAGE, "not-bytes"  # type: ignore[arg-type]
            )
        with pytest.raises(AuthenticationError):
            verify_signature(
                key.public_key, "not-bytes", signature  # type: ignore[arg-type]
            )


def test_malformed_signature_error_does_not_echo_bytes() -> None:
    with MLDSASigningKey.generate() as key:
        bogus = b"\xab" * (MLDSA65_SIGNATURE_BYTES - 1)
        with pytest.raises(InvalidSignatureEncodingError) as excinfo:
            verify_signature(key.public_key, MESSAGE, bogus)
    assert "\\xab" not in repr(str(excinfo.value))


def test_trust_store_lookup_and_unknown_identity() -> None:
    with MLDSASigningKey.generate() as key:
        store = TrustStore({"alice": key.public_key})
        assert store.verification_key("alice") == key.public_key
        assert "alice" in store
        assert "bob" not in store

        with pytest.raises(UnknownIdentityError):
            store.verification_key("bob")

        with pytest.raises(AuthenticationError):
            store.add("", key.public_key)
        with pytest.raises(InvalidVerificationKeyError):
            store.add("bob", b"\x00" * 10)

        assert "alice" in repr(store)
        assert key.public_key.hex()[:16] not in repr(store)


def test_closed_signing_context_rejects_operations() -> None:
    key = MLDSASigningKey.generate()
    public_key = key.public_key
    key.close()

    with pytest.raises(SignatureContextClosedError):
        key.sign(MESSAGE)
    with pytest.raises(SignatureContextClosedError):
        key.generate_keypair()
    with pytest.raises(SignatureContextClosedError):
        key.metadata()
    with pytest.raises(SignatureContextClosedError):
        with key:
            pass

    key.close()  # idempotent
    assert key.public_key == public_key

    with pytest.raises(SignatureContextClosedError):
        with MLDSASigningKey.generate() as scoped:
            scoped_public = scoped.public_key
        scoped.sign(MESSAGE)
    assert len(scoped_public) == MLDSA65_PUBLIC_KEY_BYTES


def test_unsupported_algorithm_rejected() -> None:
    with pytest.raises(UnsupportedSignatureAlgorithmError):
        MLDSASigningKey("RSA-2048")


def test_unavailable_library_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(auth_module, "oqs", None)

    with pytest.raises(PQCUnavailableError):
        MLDSASigningKey()
    with pytest.raises(PQCUnavailableError):
        verify_signature(
            b"\x00" * MLDSA65_PUBLIC_KEY_BYTES,
            MESSAGE,
            b"\x00" * MLDSA65_SIGNATURE_BYTES,
        )


def test_metadata_and_repr_do_not_expose_private_key() -> None:
    with MLDSASigningKey.generate() as key:
        metadata = key.metadata()
        rendered = json.dumps(metadata, sort_keys=True)
        assert "secret_key" not in metadata
        assert metadata["secret_key_bytes"] == MLDSA65_SECRET_KEY_BYTES
        assert not isinstance(metadata["secret_key_bytes"], bytes)
        assert not hasattr(key, "secret_key")
        assert key.public_key.hex() not in repr(key)

        signature = key.sign(MESSAGE)
        assert signature.hex()[:32] not in repr(key)
        assert signature.hex()[:32] not in rendered


def test_validate_identity_rules() -> None:
    assert validate_identity("alice") == "alice"
    for invalid in ("", "bad\nidentity", "bad\x7fidentity"):
        with pytest.raises(AuthenticationError):
            validate_identity(invalid)
    with pytest.raises(AuthenticationError):
        validate_identity(123)  # type: ignore[arg-type]
