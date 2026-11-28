"""P4-04 automated tests for HKDF-SHA256 session key derivation.

Functional tests use real HKDF operations from ``cryptography`` and real
ML-KEM-768 operations through the P4-03 provider. Derived keys stay
inside this test process and are never printed or persisted.
"""

from __future__ import annotations

import hashlib
import json
import logging

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.security.key_derivation import (
    CommunicationDirection,
    DirectionalSessionKeys,
    InvalidSaltError,
    InvalidSessionContextError,
    InvalidSharedSecretError,
    SALT_BYTES,
    SESSION_KEY_BYTES,
    SessionContext,
    SessionKey,
    UnsupportedDirectionError,
    UnsupportedPurposeError,
    compute_transcript_salt,
    derive_directional_session_keys,
    derive_session_key,
)
from app.security.pqc import MLKEMProvider, SharedSecret

IKM = bytes(range(32))
OTHER_IKM = bytes(range(1, 33))

TRANSCRIPT = (
    b'{"protocol":"C3-ORBIT","version":"v1","session_id":"session-001"}'
)
SALT = hashlib.sha256(TRANSCRIPT).digest()
OTHER_SALT = hashlib.sha256(b"other synthetic session transcript").digest()

CONTEXT = SessionContext(
    session_id="session-001",
    initiator_id="satellite-a",
    responder_id="ground-station-b",
)

INITIATOR_TO_RESPONDER = CommunicationDirection.INITIATOR_TO_RESPONDER


def test_tc01_successful_key_derivation() -> None:
    """TC-01: valid inputs derive exactly 32 bytes."""
    key = derive_session_key(IKM, SALT, CONTEXT, INITIATOR_TO_RESPONDER)
    assert isinstance(key, SessionKey)
    assert len(key) == SESSION_KEY_BYTES == 32

    # The provider's SharedSecret wrapper is accepted directly.
    wrapped = derive_session_key(
        SharedSecret(IKM), SALT, CONTEXT, "initiator-to-responder"
    )
    assert key.matches(wrapped)


def test_tc02_deterministic_derivation() -> None:
    """TC-02: identical inputs produce identical keys."""
    first = derive_session_key(IKM, SALT, CONTEXT, INITIATOR_TO_RESPONDER)
    second = derive_session_key(IKM, SALT, CONTEXT, INITIATOR_TO_RESPONDER)
    assert first.matches(second)


def test_tc03_different_shared_secrets() -> None:
    """TC-03: different shared secrets produce different keys."""
    first = derive_session_key(IKM, SALT, CONTEXT, INITIATOR_TO_RESPONDER)
    second = derive_session_key(OTHER_IKM, SALT, CONTEXT, INITIATOR_TO_RESPONDER)
    assert not first.matches(second)


def test_tc04_different_salts() -> None:
    """TC-04: different salts produce different keys."""
    first = derive_session_key(IKM, SALT, CONTEXT, INITIATOR_TO_RESPONDER)
    second = derive_session_key(IKM, OTHER_SALT, CONTEXT, INITIATOR_TO_RESPONDER)
    assert not first.matches(second)


def test_tc05_different_contexts() -> None:
    """TC-05: different session contexts produce different keys."""
    other_context = SessionContext(
        session_id="session-001",
        initiator_id="satellite-a",
        responder_id="ground-station-c",
    )
    first = derive_session_key(IKM, SALT, CONTEXT, INITIATOR_TO_RESPONDER)
    second = derive_session_key(IKM, SALT, other_context, INITIATOR_TO_RESPONDER)
    assert not first.matches(second)


def test_tc06_different_session_identifiers() -> None:
    """TC-06: different session identifiers produce different keys."""
    other_context = SessionContext(
        session_id="session-002",
        initiator_id="satellite-a",
        responder_id="ground-station-b",
    )
    first = derive_session_key(IKM, SALT, CONTEXT, INITIATOR_TO_RESPONDER)
    second = derive_session_key(IKM, SALT, other_context, INITIATOR_TO_RESPONDER)
    assert not first.matches(second)


def test_tc07_directional_key_separation() -> None:
    """TC-07: both directional keys are 32 bytes and differ."""
    keys = derive_directional_session_keys(IKM, SALT, CONTEXT)
    assert isinstance(keys, DirectionalSessionKeys)
    assert len(keys.initiator_to_responder) == SESSION_KEY_BYTES
    assert len(keys.responder_to_initiator) == SESSION_KEY_BYTES
    assert not keys.initiator_to_responder.matches(
        keys.responder_to_initiator
    )


def test_tc08_endpoint_direction_compatibility() -> None:
    """TC-08: initiator TX = responder RX and vice versa."""
    initiator_keys = derive_directional_session_keys(IKM, SALT, CONTEXT)
    responder_keys = derive_directional_session_keys(IKM, SALT, CONTEXT)

    initiator_tx, initiator_rx = initiator_keys.local_keys(is_initiator=True)
    responder_tx, responder_rx = responder_keys.local_keys(is_initiator=False)

    assert initiator_tx.matches(responder_rx)
    assert initiator_rx.matches(responder_tx)
    assert not initiator_tx.matches(initiator_rx)


def test_tc09_context_serialization() -> None:
    """TC-09: serialization is deterministic and unambiguous."""
    same_context = SessionContext(
        session_id="session-001",
        initiator_id="satellite-a",
        responder_id="ground-station-b",
    )
    assert CONTEXT.serialize() == same_context.serialize()
    assert isinstance(CONTEXT.serialize(), bytes)
    assert json.loads(CONTEXT.serialize()) == CONTEXT.as_dict()
    assert b'"application_id":"C3-ORBIT"' in CONTEXT.serialize()

    # Values that collide under naive concatenation serialize differently.
    first_split = SessionContext("ab", "c", "d")
    second_split = SessionContext("a", "bc", "d")
    assert first_split.serialize() != second_split.serialize()


@pytest.mark.parametrize(
    "invalid_secret",
    [
        None,
        "not-bytes",
        123,
        b"",
        b"\x00" * (SESSION_KEY_BYTES - 1),
        b"\x00" * (SESSION_KEY_BYTES + 1),
        bytearray(SESSION_KEY_BYTES),
    ],
)
def test_tc10_invalid_shared_secret_rejected(invalid_secret: object) -> None:
    """TC-10: invalid shared-secret types and lengths are rejected."""
    with pytest.raises(InvalidSharedSecretError):
        derive_session_key(  # type: ignore[arg-type]
            invalid_secret, SALT, CONTEXT, INITIATOR_TO_RESPONDER
        )


@pytest.mark.parametrize(
    "invalid_salt",
    [
        None,
        "not-bytes",
        123,
        b"",
        b"\x00" * (SALT_BYTES - 1),
        b"\x00" * (SALT_BYTES + 1),
        bytearray(SALT_BYTES),
    ],
)
def test_tc11_invalid_salt_rejected(invalid_salt: object) -> None:
    """TC-11: invalid salt types and lengths are rejected."""
    with pytest.raises(InvalidSaltError):
        derive_session_key(  # type: ignore[arg-type]
            IKM, invalid_salt, CONTEXT, INITIATOR_TO_RESPONDER
        )


@pytest.mark.parametrize("invalid_context", [None, "context", {}])
def test_tc11_invalid_context_type_rejected(invalid_context: object) -> None:
    """TC-11: non-SessionContext values are rejected."""
    with pytest.raises(InvalidSessionContextError):
        derive_session_key(  # type: ignore[arg-type]
            IKM, SALT, invalid_context, INITIATOR_TO_RESPONDER
        )


@pytest.mark.parametrize(
    "args",
    [
        ("", "initiator", "responder"),
        ("session", "", "responder"),
        ("session", "initiator", ""),
        ("session", "same", "same"),
        ("bad\nsession", "initiator", "responder"),
        (123, "initiator", "responder"),
    ],
)
def test_tc11_invalid_context_fields_rejected(args: tuple) -> None:
    """TC-11: missing/ambiguous context identifiers are rejected."""
    with pytest.raises(InvalidSessionContextError):
        SessionContext(*args)


def test_tc12_unsupported_direction_or_purpose_rejected() -> None:
    """TC-12: unsupported labels are rejected, never silently mapped."""
    with pytest.raises(UnsupportedDirectionError):
        derive_session_key(IKM, SALT, CONTEXT, "sideways")
    with pytest.raises(UnsupportedDirectionError):
        derive_session_key(IKM, SALT, CONTEXT, 123)  # type: ignore[arg-type]
    with pytest.raises(UnsupportedDirectionError):
        derive_session_key(IKM, SALT, CONTEXT, "INITIATOR_TO_RESPONDER")
    with pytest.raises(UnsupportedPurposeError):
        derive_session_key(
            IKM,
            SALT,
            CONTEXT,
            INITIATOR_TO_RESPONDER,
            "handshake-confirmation",
        )


def test_tc13_secret_disclosure_prevention(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """TC-13: representations, logs, and errors never expose secrets."""
    with caplog.at_level(logging.DEBUG):
        key = derive_session_key(IKM, SALT, CONTEXT, INITIATOR_TO_RESPONDER)
        keys = derive_directional_session_keys(IKM, SALT, CONTEXT)

    key_hex = key.reveal().hex()
    assert key_hex not in repr(key)
    assert key_hex not in str(key)
    assert key_hex not in repr(keys)
    assert key_hex not in caplog.text
    assert "<redacted>" in repr(key)
    assert "<redacted>" in repr(keys)
    assert key_hex not in repr(CONTEXT)

    with pytest.raises(InvalidSharedSecretError) as excinfo:
        derive_session_key(
            b"\xAA" * (SESSION_KEY_BYTES - 1),
            SALT,
            CONTEXT,
            INITIATOR_TO_RESPONDER,
        )
    assert "\\xaa" not in repr(str(excinfo.value))


def test_tc14_rfc5869_appendix_a1_known_answer() -> None:
    """TC-14: cryptography's HKDF-SHA256 matches RFC 5869 Appendix A.1."""
    ikm = bytes.fromhex("0b" * 22)
    salt = bytes.fromhex("000102030405060708090a0b0c")
    info = bytes.fromhex("f0f1f2f3f4f5f6f7f8f9")
    expected_okm = bytes.fromhex(
        "3cb25f25faacd57a90434f64d0362f2a"
        "2d2d0a90cf1a5a4c5db02d56ecc4c5bf"
        "34007208d5b887185865"
    )

    okm = HKDF(
        algorithm=hashes.SHA256(),
        length=42,
        salt=salt,
        info=info,
    ).derive(ikm)

    assert okm == expected_okm


def test_compute_transcript_salt() -> None:
    """The optional transcript-salt helper is deterministic and strict."""
    assert compute_transcript_salt(TRANSCRIPT) == SALT
    assert len(compute_transcript_salt(b"transcript")) == SALT_BYTES
    assert compute_transcript_salt(b"a") != compute_transcript_salt(b"b")
    with pytest.raises(InvalidSaltError):
        compute_transcript_salt("not-bytes")  # type: ignore[arg-type]
    with pytest.raises(InvalidSaltError):
        compute_transcript_salt(b"")


def test_tc15_ml_kem_to_hkdf_integration() -> None:
    """TC-15: both ML-KEM endpoints derive matching directional keys."""
    provider = MLKEMProvider()

    with provider.create_receiver() as receiver:
        public_key = receiver.generate_keypair()
        encapsulated = provider.encapsulate(public_key)
        receiver_secret = receiver.decapsulate(encapsulated.ciphertext)

        sender_keys = derive_directional_session_keys(
            encapsulated.shared_secret, SALT, CONTEXT
        )
        receiver_keys = derive_directional_session_keys(
            receiver_secret, SALT, CONTEXT
        )

        initiator_tx, initiator_rx = sender_keys.local_keys(is_initiator=True)
        responder_tx, responder_rx = receiver_keys.local_keys(is_initiator=False)

        assert initiator_tx.matches(responder_rx)
        assert initiator_rx.matches(responder_tx)
        assert not initiator_tx.matches(initiator_rx)


def test_tc16_independent_session_integration() -> None:
    """TC-16: independent ML-KEM+HKDF sessions derive matching, unique keys."""
    provider = MLKEMProvider()
    per_session_keys: list[SessionKey] = []

    for index in range(5):
        context = SessionContext(
            session_id=f"session-{index:03d}",
            initiator_id="satellite-a",
            responder_id="ground-station-b",
        )
        with provider.create_receiver() as receiver:
            public_key = receiver.generate_keypair()
            encapsulated = provider.encapsulate(public_key)
            receiver_secret = receiver.decapsulate(encapsulated.ciphertext)

            sender_keys = derive_directional_session_keys(
                encapsulated.shared_secret, SALT, context
            )
            receiver_keys = derive_directional_session_keys(
                receiver_secret, SALT, context
            )

            assert sender_keys.initiator_to_responder.matches(
                receiver_keys.initiator_to_responder
            )
            assert sender_keys.responder_to_initiator.matches(
                receiver_keys.responder_to_initiator
            )
            per_session_keys.append(sender_keys.initiator_to_responder)

    for index, key in enumerate(per_session_keys):
        for other in per_session_keys[index + 1:]:
            assert not key.matches(other)
