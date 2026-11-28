"""P4-03 automated tests for the reusable ML-KEM-768 provider.

Functional acceptance tests use real liboqs operations. Mocks are used
only to simulate an unavailable library. Shared secrets stay inside this
test process and are never printed or persisted.
"""

from __future__ import annotations

import logging

import pytest

from app.security import pqc
from app.security.pqc import (
    ALGORITHM_ML_KEM_768,
    MLKEM768_CIPHERTEXT_BYTES,
    MLKEM768_NIST_LEVEL,
    MLKEM768_PUBLIC_KEY_BYTES,
    MLKEM768_SECRET_KEY_BYTES,
    MLKEM768_SHARED_SECRET_BYTES,
    ContextClosedError,
    EncapsulationResult,
    InvalidCiphertextError,
    InvalidPublicKeyError,
    KeyPairNotGeneratedError,
    MLKEMProvider,
    PQCUnavailableError,
    SharedSecret,
    UnsupportedAlgorithmError,
)

ROUND_TRIPS = 20

INVALID_PUBLIC_KEYS = [
    None,
    "not-bytes",
    123,
    b"",
    b"\x00" * (MLKEM768_PUBLIC_KEY_BYTES - 1),
    b"\x00" * (MLKEM768_PUBLIC_KEY_BYTES + 1),
    bytearray(MLKEM768_PUBLIC_KEY_BYTES),
]

INVALID_CIPHERTEXTS = [
    None,
    "not-bytes",
    123,
    b"",
    b"\x00" * (MLKEM768_CIPHERTEXT_BYTES - 1),
    b"\x00" * (MLKEM768_CIPHERTEXT_BYTES + 1),
    bytearray(MLKEM768_CIPHERTEXT_BYTES),
]


@pytest.fixture()
def provider() -> MLKEMProvider:
    return MLKEMProvider()


def test_tc01_provider_initialization(provider: MLKEMProvider) -> None:
    """TC-01: the provider initializes and supports ML-KEM-768."""
    assert provider.ALGORITHM == ALGORITHM_ML_KEM_768
    assert MLKEMProvider.is_available() is True
    assert provider.metadata().available is True


def test_tc02_algorithm_metadata(provider: MLKEMProvider) -> None:
    """TC-02: metadata is correct, complete, and free of secret material."""
    metadata = provider.metadata()
    assert metadata.algorithm == ALGORITHM_ML_KEM_768
    assert metadata.library == "liboqs-python"
    assert metadata.algorithm_version == "FIPS203"
    assert metadata.available is True
    assert metadata.nist_level == MLKEM768_NIST_LEVEL
    assert metadata.public_key_bytes == MLKEM768_PUBLIC_KEY_BYTES
    assert metadata.secret_key_bytes == MLKEM768_SECRET_KEY_BYTES
    assert metadata.ciphertext_bytes == MLKEM768_CIPHERTEXT_BYTES
    assert metadata.shared_secret_bytes == MLKEM768_SHARED_SECRET_BYTES

    public_metadata = metadata.as_dict()
    assert set(public_metadata) == {
        "algorithm",
        "library",
        "library_version",
        "native_library_version",
        "algorithm_version",
        "available",
        "nist_level",
        "public_key_bytes",
        "secret_key_bytes",
        "ciphertext_bytes",
        "shared_secret_bytes",
    }
    for value in public_metadata.values():
        assert not isinstance(value, (bytes, bytearray, SharedSecret))


def test_tc03_receiver_key_generation(provider: MLKEMProvider) -> None:
    """TC-03: key generation succeeds and yields a 1184-byte public key."""
    with provider.create_receiver() as receiver:
        public_key = receiver.generate_keypair()
        assert isinstance(public_key, bytes)
        assert len(public_key) == MLKEM768_PUBLIC_KEY_BYTES
        assert receiver.public_key == public_key


def test_tc04_independent_receiver_contexts(provider: MLKEMProvider) -> None:
    """TC-04: receivers are independent and use separate key material."""
    first = provider.create_receiver()
    second = provider.create_receiver()
    try:
        first_public = first.generate_keypair()
        second_public = second.generate_keypair()
        assert first_public != second_public

        # Closing one receiver must not invalidate the other.
        first.close()
        result = provider.encapsulate(second_public)
        assert result.shared_secret.matches(second.decapsulate(result.ciphertext))
    finally:
        first.close()
        second.close()


def test_tc05_successful_encapsulation(provider: MLKEMProvider) -> None:
    """TC-05: encapsulation returns a 1088-byte ciphertext and 32-byte secret."""
    with provider.create_receiver() as receiver:
        public_key = receiver.generate_keypair()
        result = provider.encapsulate(public_key)
        assert isinstance(result, EncapsulationResult)
        assert len(result.ciphertext) == MLKEM768_CIPHERTEXT_BYTES
        assert len(result.shared_secret) == MLKEM768_SHARED_SECRET_BYTES


def test_tc06_successful_decapsulation(provider: MLKEMProvider) -> None:
    """TC-06: decapsulation returns a 32-byte shared secret."""
    with provider.create_receiver() as receiver:
        public_key = receiver.generate_keypair()
        result = provider.encapsulate(public_key)
        receiver_secret = receiver.decapsulate(result.ciphertext)
        assert isinstance(receiver_secret, SharedSecret)
        assert len(receiver_secret) == MLKEM768_SHARED_SECRET_BYTES


def test_tc07_complete_provider_round_trip(provider: MLKEMProvider) -> None:
    """TC-07: provider round trip establishes matching secrets."""
    with provider.create_receiver() as receiver:
        public_key = receiver.generate_keypair()
        result = provider.encapsulate(public_key)
        receiver_secret = receiver.decapsulate(result.ciphertext)
        assert result.shared_secret.matches(receiver_secret)


@pytest.mark.parametrize("invalid_public_key", INVALID_PUBLIC_KEYS)
def test_tc08_invalid_public_key_rejected(
    provider: MLKEMProvider, invalid_public_key: object
) -> None:
    """TC-08: invalid public-key types and lengths are rejected."""
    with pytest.raises(InvalidPublicKeyError):
        provider.encapsulate(invalid_public_key)  # type: ignore[arg-type]


@pytest.mark.parametrize("invalid_ciphertext", INVALID_CIPHERTEXTS)
def test_tc09_invalid_ciphertext_rejected(
    provider: MLKEMProvider, invalid_ciphertext: object
) -> None:
    """TC-09: invalid ciphertext types and lengths are rejected."""
    with provider.create_receiver() as receiver:
        receiver.generate_keypair()
        with pytest.raises(InvalidCiphertextError):
            receiver.decapsulate(invalid_ciphertext)  # type: ignore[arg-type]


def test_tc10_wrong_receiver_does_not_recover_secret(
    provider: MLKEMProvider,
) -> None:
    """TC-10: an unrelated receiver does not obtain the sender's secret."""
    with provider.create_receiver() as alice, provider.create_receiver() as bob:
        alice_public = alice.generate_keypair()
        bob.generate_keypair()

        result = provider.encapsulate(alice_public)
        bob_secret = bob.decapsulate(result.ciphertext)

        # ML-KEM implicit rejection normally returns a different secret
        # rather than raising for a well-formed ciphertext.
        assert len(bob_secret) == MLKEM768_SHARED_SECRET_BYTES
        assert not result.shared_secret.matches(bob_secret)


def test_tc11_modified_ciphertext_does_not_recover_secret(
    provider: MLKEMProvider,
) -> None:
    """TC-11: a modified ciphertext does not yield the original secret."""
    with provider.create_receiver() as receiver:
        public_key = receiver.generate_keypair()
        result = provider.encapsulate(public_key)

        tampered = bytearray(result.ciphertext)
        tampered[0] ^= 0x01
        modified_secret = receiver.decapsulate(bytes(tampered))

        assert len(modified_secret) == MLKEM768_SHARED_SECRET_BYTES
        assert not result.shared_secret.matches(modified_secret)


def test_tc12_closed_context_rejects_operations(
    provider: MLKEMProvider,
) -> None:
    """TC-12: a closed receiver cannot perform cryptographic operations."""
    receiver = provider.create_receiver()
    public_key = receiver.generate_keypair()
    result = provider.encapsulate(public_key)

    receiver.close()

    with pytest.raises(ContextClosedError):
        receiver.decapsulate(result.ciphertext)
    with pytest.raises(ContextClosedError):
        receiver.generate_keypair()
    with pytest.raises(ContextClosedError):
        with receiver:
            pass

    receiver.close()  # Closing more than once is safe.
    assert len(receiver.public_key) == MLKEM768_PUBLIC_KEY_BYTES


def test_tc13_repeated_independent_round_trips(provider: MLKEMProvider) -> None:
    """TC-13: 20 independent round trips match and release their contexts."""
    for iteration in range(ROUND_TRIPS):
        with provider.create_receiver() as receiver:
            public_key = receiver.generate_keypair()
            result = provider.encapsulate(public_key)
            receiver_secret = receiver.decapsulate(result.ciphertext)
            assert result.shared_secret.matches(receiver_secret), (
                f"round trip {iteration} did not establish a matching secret"
            )
            closed_receiver = receiver

        with pytest.raises(ContextClosedError):
            closed_receiver.generate_keypair()


def test_tc14_invalid_operations_raise_clear_errors(
    provider: MLKEMProvider,
) -> None:
    """TC-14: invalid operations fail visibly, never silently."""
    with pytest.raises(UnsupportedAlgorithmError):
        MLKEMProvider("RSA-2048")
    with pytest.raises(UnsupportedAlgorithmError):
        pqc.MLKEMReceiver("ML-KEM-512")

    with provider.create_receiver() as receiver:
        with pytest.raises(KeyPairNotGeneratedError):
            _ = receiver.public_key
        with pytest.raises(KeyPairNotGeneratedError):
            receiver.decapsulate(b"\x00" * MLKEM768_CIPHERTEXT_BYTES)


def test_tc14_unavailable_library_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-14: an unavailable PQC library produces a clear failure."""
    monkeypatch.setattr(pqc, "oqs", None)
    assert MLKEMProvider.is_available() is False
    with pytest.raises(PQCUnavailableError):
        MLKEMProvider()


def test_tc15_secret_disclosure_prevention(
    provider: MLKEMProvider, caplog: pytest.LogCaptureFixture
) -> None:
    """TC-15: metadata, representations, and logs never expose secrets."""
    with caplog.at_level(logging.DEBUG):
        with provider.create_receiver() as receiver:
            public_key = receiver.generate_keypair()
            result = provider.encapsulate(public_key)
            receiver_secret = receiver.decapsulate(result.ciphertext)
            assert result.shared_secret.matches(receiver_secret)

    secret_hex = receiver_secret.reveal().hex()
    assert secret_hex not in repr(result.shared_secret)
    assert secret_hex not in str(result.shared_secret)
    assert secret_hex not in repr(result)
    assert secret_hex not in repr(receiver)
    assert secret_hex not in caplog.text
    assert "SharedSecret(<redacted>" in repr(result.shared_secret)
    assert "<redacted>" in repr(result)

    metadata_text = repr(provider.metadata()) + repr(provider.metadata().as_dict())
    assert secret_hex not in metadata_text
