"""P4-06 acceptance tests for authenticated key establishment.

All functional tests use real ML-KEM-768, ML-DSA-65, and HKDF-SHA256
operations. Synthetic identities and contexts stay in this process;
derived keys are never printed or persisted.
"""

from __future__ import annotations

import json
import logging

import pytest

from app.security.authentication import (
    MLDSASigningKey,
    SignatureVerificationError,
    TrustStore,
    UnknownIdentityError,
)
from app.security.handshake import (
    AlgorithmDowngradeError,
    AuthenticatedSession,
    ConfirmationError,
    HandshakeEndpoint,
    HandshakeStateError,
    InvalidHandshakeMessageError,
    PendingSession,
    ReplayDetectedError,
    SessionConfirmation,
    SignedOffer,
    SignedResponse,
    TranscriptMismatchError,
    UnexpectedIdentityError,
)
from app.security.pqc import MLKEMProvider


def _canonical(payload: dict) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("ascii")


def _payload(message: SignedOffer | SignedResponse) -> dict:
    return json.loads(message.payload)


@pytest.fixture()
def pki():
    """Two endpoints with ML-DSA-65 keys and out-of-band trust."""
    with MLDSASigningKey.generate() as alice_key, (
        MLDSASigningKey.generate()
    ) as bob_key:
        alice = HandshakeEndpoint(
            "alice",
            alice_key,
            TrustStore({"bob": bob_key.public_key}),
        )
        bob = HandshakeEndpoint(
            "bob",
            bob_key,
            TrustStore({"alice": alice_key.public_key}),
        )
        try:
            yield alice, bob, alice_key, bob_key
        finally:
            alice.close()
            bob.close()


def _run_handshake(
    alice: HandshakeEndpoint,
    bob: HandshakeEndpoint,
    session_id: str = "session-001",
):
    offer = alice.create_offer(session_id, "bob")
    response = bob.accept_offer(offer)
    pending = alice.finalize_handshake(response)
    confirmation = pending.confirmation
    alice_session = pending.activate()
    bob_session = bob.confirm_session(confirmation)
    return alice_session, bob_session, offer, response, pending


def test_genuine_authenticated_handshake_succeeds(pki) -> None:
    """Acceptance 1: a genuine handshake produces active sessions."""
    alice, bob, _, _ = pki
    alice_session, bob_session, _, _, _ = _run_handshake(alice, bob)

    assert isinstance(alice_session, AuthenticatedSession)
    assert isinstance(bob_session, AuthenticatedSession)
    assert alice_session.session_id == "session-001"
    assert bob_session.session_id == "session-001"
    assert alice_session.peer_id == "bob"
    assert bob_session.peer_id == "alice"
    assert alice_session.is_initiator is True
    assert bob_session.is_initiator is False
    assert alice_session.transcript_hash == bob_session.transcript_hash


def test_directional_keys_match(pki) -> None:
    """Acceptance 2: directional keys agree across endpoints."""
    alice, bob, _, _ = pki
    alice_session, bob_session, _, _, _ = _run_handshake(alice, bob)

    alice_tx, alice_rx = alice_session.local_keys()
    bob_tx, bob_rx = bob_session.local_keys()

    assert alice_tx.matches(bob_rx)
    assert alice_rx.matches(bob_tx)
    assert not alice_tx.matches(alice_rx)
    assert alice_session.keys.initiator_to_responder.matches(
        bob_session.keys.initiator_to_responder
    )
    assert alice_session.keys.responder_to_initiator.matches(
        bob_session.keys.responder_to_initiator
    )


def test_unknown_identity_rejected(pki) -> None:
    """Acceptance 3a: identities absent from the trust store are rejected."""
    alice, bob, alice_key, _ = pki
    offer = alice.create_offer("session-unknown", "bob")

    payload = _payload(offer)
    payload["initiator_id"] = "mallory"
    tampered_payload = _canonical(payload)
    tampered = SignedOffer(
        tampered_payload, alice_key.sign(tampered_payload)
    )

    with pytest.raises(UnknownIdentityError):
        bob.accept_offer(tampered)


def test_substituted_public_key_rejected(pki) -> None:
    """Acceptance 3b: substituting the KEM public key breaks the signature."""
    alice, bob, _, _ = pki
    offer = alice.create_offer("session-pk", "bob")

    payload = _payload(offer)
    payload["kem_public_key"] = bytes(1184).hex()
    tampered = SignedOffer(_canonical(payload), offer.signature)

    with pytest.raises(SignatureVerificationError):
        bob.accept_offer(tampered)


def test_modified_offer_signature_rejected(pki) -> None:
    """Acceptance 4a: a modified ML-DSA signature is rejected."""
    alice, bob, _, _ = pki
    offer = alice.create_offer("session-sig", "bob")

    signature = bytearray(offer.signature)
    signature[0] ^= 0x01
    tampered = SignedOffer(offer.payload, bytes(signature))

    with pytest.raises(SignatureVerificationError):
        bob.accept_offer(tampered)


def test_modified_response_signature_rejected(pki) -> None:
    """Acceptance 4b: a modified response signature is rejected."""
    alice, bob, _, _ = pki
    offer = alice.create_offer("session-rsig", "bob")
    response = bob.accept_offer(offer)

    signature = bytearray(response.signature)
    signature[0] ^= 0x01
    tampered = SignedResponse(
        response.payload, bytes(signature), response.confirmation
    )

    with pytest.raises(SignatureVerificationError):
        alice.finalize_handshake(tampered)


def test_modified_ciphertext_rejected(pki) -> None:
    """Acceptance 4c: a re-signed modified ciphertext fails confirmation."""
    alice, bob, _, bob_key = pki
    offer = alice.create_offer("session-ct", "bob")
    response = bob.accept_offer(offer)

    payload = _payload(response)
    ciphertext = bytearray(bytes.fromhex(payload["kem_ciphertext"]))
    ciphertext[0] ^= 0x01
    payload["kem_ciphertext"] = bytes(ciphertext).hex()
    tampered_payload = _canonical(payload)
    tampered = SignedResponse(
        tampered_payload,
        bob_key.sign(tampered_payload),
        response.confirmation,
    )

    # The changed response payload changes the transcript hash, so the
    # original confirmation no longer binds and is rejected.
    with pytest.raises(TranscriptMismatchError):
        alice.finalize_handshake(tampered)


def test_ciphertext_for_wrong_receiver_rejected(pki) -> None:
    """Acceptance 5: a ciphertext for another KEM receiver fails binding."""
    alice, bob, _, bob_key = pki
    offer = alice.create_offer("session-wrong-receiver", "bob")
    response = bob.accept_offer(offer)

    provider = MLKEMProvider()
    with provider.create_receiver() as other:
        other_public = other.generate_keypair()
    encapsulated = provider.encapsulate(other_public)

    payload = _payload(response)
    payload["kem_ciphertext"] = encapsulated.ciphertext.hex()
    tampered_payload = _canonical(payload)
    tampered = SignedResponse(
        tampered_payload,
        bob_key.sign(tampered_payload),
        response.confirmation,
    )

    # The responder's confirmation was bound to the original transcript;
    # the wrong-receiver ciphertext cannot pass key confirmation.
    with pytest.raises((TranscriptMismatchError, ConfirmationError)):
        alice.finalize_handshake(tampered)


def test_modified_confirmation_rejected(pki) -> None:
    """Acceptance 4d: a modified confirmation MAC is rejected."""
    alice, bob, _, _ = pki
    offer = alice.create_offer("session-conf", "bob")
    response = bob.accept_offer(offer)

    mac = bytearray(response.confirmation.mac)
    mac[0] ^= 0x01
    tampered_confirmation = SessionConfirmation(
        response.confirmation.session_id,
        response.confirmation.sender_id,
        response.confirmation.direction,
        response.confirmation.transcript_hash,
        bytes(mac),
    )
    tampered = SignedResponse(
        response.payload, response.signature, tampered_confirmation
    )

    with pytest.raises(ConfirmationError):
        alice.finalize_handshake(tampered)


def test_modified_transcript_confirmation_rejected(pki) -> None:
    """Acceptance 4e: a confirmation bound to another transcript is rejected."""
    alice, bob, _, _ = pki
    offer = alice.create_offer("session-tr", "bob")
    response = bob.accept_offer(offer)

    tampered_confirmation = SessionConfirmation(
        response.confirmation.session_id,
        response.confirmation.sender_id,
        response.confirmation.direction,
        bytes(32),
        response.confirmation.mac,
    )
    tampered = SignedResponse(
        response.payload, response.signature, tampered_confirmation
    )

    with pytest.raises(TranscriptMismatchError):
        alice.finalize_handshake(tampered)


def test_replayed_offer_rejected(pki) -> None:
    """Acceptance 5a: replaying an accepted offer is rejected."""
    alice, bob, _, _ = pki
    offer = alice.create_offer("session-replay-offer", "bob")
    bob.accept_offer(offer)

    with pytest.raises(ReplayDetectedError):
        bob.accept_offer(offer)


def test_replayed_response_and_confirmation_rejected(pki) -> None:
    """Acceptance 5b: replayed response/confirmation messages are rejected."""
    alice, bob, _, _ = pki
    offer = alice.create_offer("session-replay-msg", "bob")
    response = bob.accept_offer(offer)
    pending = alice.finalize_handshake(response)

    with pytest.raises(HandshakeStateError):
        alice.finalize_handshake(response)

    bob.confirm_session(pending.confirmation)
    with pytest.raises(HandshakeStateError):
        bob.confirm_session(pending.confirmation)


def test_algorithm_downgrade_rejected(pki) -> None:
    """Acceptance 5c: a validly signed downgraded offer is rejected."""
    alice, bob, alice_key, _ = pki
    offer = alice.create_offer("session-downgrade", "bob")

    payload = _payload(offer)
    payload["algorithm_suite"]["kem"] = "Kyber768"
    tampered_payload = _canonical(payload)
    tampered = SignedOffer(
        tampered_payload, alice_key.sign(tampered_payload)
    )

    with pytest.raises(AlgorithmDowngradeError):
        bob.accept_offer(tampered)


def test_response_algorithm_downgrade_rejected(pki) -> None:
    """Acceptance 5d: a validly signed downgraded response is rejected."""
    alice, bob, _, bob_key = pki
    offer = alice.create_offer("session-rdowngrade", "bob")
    response = bob.accept_offer(offer)

    payload = _payload(response)
    payload["algorithm_suite"]["signature"] = "RSA-2048"
    tampered_payload = _canonical(payload)
    tampered = SignedResponse(
        tampered_payload,
        bob_key.sign(tampered_payload),
        response.confirmation,
    )

    with pytest.raises(AlgorithmDowngradeError):
        alice.finalize_handshake(tampered)


def test_invalid_confirmation_prevents_activation(pki) -> None:
    """Acceptance 6: a bad confirmation prevents responder activation."""
    alice, bob, _, _ = pki
    offer = alice.create_offer("session-badconf", "bob")
    response = bob.accept_offer(offer)
    pending = alice.finalize_handshake(response)

    mac = bytearray(pending.confirmation.mac)
    mac[0] ^= 0x01
    tampered = SessionConfirmation(
        pending.confirmation.session_id,
        pending.confirmation.sender_id,
        pending.confirmation.direction,
        pending.confirmation.transcript_hash,
        bytes(mac),
    )

    with pytest.raises(ConfirmationError):
        bob.confirm_session(tampered)

    # The failed attempt consumed responder state: no retry with valid MAC.
    with pytest.raises(HandshakeStateError):
        bob.confirm_session(pending.confirmation)


def test_wrong_responder_rejected(pki) -> None:
    """An offer addressed to another responder is rejected."""
    alice, bob, alice_key, _ = pki
    offer = alice.create_offer("session-wrong", "bob")

    payload = _payload(offer)
    payload["responder_id"] = "carol"
    tampered_payload = _canonical(payload)
    tampered = SignedOffer(
        tampered_payload, alice_key.sign(tampered_payload)
    )
    with pytest.raises(UnexpectedIdentityError):
        bob.accept_offer(tampered)


def test_pending_keys_sealed_until_activation(pki) -> None:
    """PendingSession exposes no application keys before activate()."""
    alice, bob, _, _ = pki
    offer = alice.create_offer("session-pending", "bob")
    response = bob.accept_offer(offer)
    pending = alice.finalize_handshake(response)

    assert isinstance(pending, PendingSession)
    assert not hasattr(pending, "keys")
    alice_session = pending.activate()
    assert isinstance(alice_session, AuthenticatedSession)
    with pytest.raises(HandshakeStateError):
        pending.activate()


def test_secret_disclosure_prevention(pki, caplog) -> None:
    """Representations and logs do not expose session keys or MACs."""
    alice, bob, _, _ = pki
    with caplog.at_level(logging.DEBUG):
        alice_session, _, offer, response, pending = _run_handshake(
            alice, bob, "session-secrets"
        )

    tx_key, _ = alice_session.local_keys()
    key_hex = tx_key.reveal().hex()
    assert key_hex not in repr(alice_session)
    assert key_hex not in repr(pending)
    assert key_hex not in repr(response)
    assert key_hex not in repr(response.confirmation)
    assert key_hex not in repr(offer)
    assert key_hex not in caplog.text
    assert "<redacted>" in repr(response.confirmation)


def test_closed_endpoint_rejects_operations(pki) -> None:
    """Closed endpoints fail closed."""
    alice, _, _, _ = pki
    alice.close()
    with pytest.raises(HandshakeStateError):
        alice.create_offer("session-closed", "bob")


def test_invalid_payload_rejected(pki) -> None:
    """Non-canonical or malformed payloads are rejected before trust use."""
    _, bob, _, _ = pki
    with pytest.raises(InvalidHandshakeMessageError):
        bob.accept_offer(SignedOffer(b"{}", bytes(3309)))


def test_untrusted_trust_store_lookup() -> None:
    """TrustStore rejects unknown identities explicitly."""
    store = TrustStore()
    with pytest.raises(UnknownIdentityError):
        store.verification_key("mallory")
