"""P4-09 acceptance tests for the P6 communication key adapter.

P6 is not present in this repository snapshot, so the AES-256-GCM,
nonce/AAD, and anti-replay behaviour below is a **contract-compatible
test stub**, not P6's production implementation. The authenticated PQC
side is real. Keys stay in this process and are never printed.
"""

from __future__ import annotations

import hmac
import logging
import secrets

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.security.authentication import MLDSASigningKey, TrustStore
from app.security.communication_adapter import (
    CommunicationKeyAdapter,
    SessionCommunicationKeys,
)
from app.security.handshake import (
    HandshakeEndpoint,
    SessionConfirmation,
    SignedOffer,
)
from app.security.session import (
    SessionClosedError,
    SessionExpiredError,
    SessionFailedError,
    SessionManager,
    SessionPendingError,
    SessionState,
    UnknownSessionError,
)
from security.encryption import Traffic, frame_header

TTL_SECONDS = 10.0


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class InMemoryRouter:
    def __init__(self) -> None:
        self._managers: dict[str, SessionManager] = {}

    def register(self, manager: SessionManager) -> None:
        self._managers[manager.local_identity] = manager

    def request_handshake(self, peer_id: str, offer: SignedOffer):
        return self._managers[peer_id].accept_offer(offer)

    def deliver_confirmation(
        self, peer_id: str, confirmation: SessionConfirmation
    ) -> None:
        self._managers[peer_id].receive_confirmation(confirmation)


class FailingRouter:
    def request_handshake(self, peer_id: str, offer: SignedOffer):
        raise RuntimeError("synthetic transport failure")

    def deliver_confirmation(
        self, peer_id: str, confirmation: SessionConfirmation
    ) -> None:
        raise AssertionError("confirmation must not be delivered")


class StubReplayError(Exception):
    """Test stub: replayed or out-of-order sequence number."""


class StubAESGCMChannel:
    """TEST-ONLY contract-compatible P6 stub; not production P6 code.

    Models the expected P6 invariants: unique 12-byte nonces, AAD bound to
    session + sequence, and a strict per-direction receive sequence that
    rejects replays/out-of-order packets. Real nonce/AAD/anti-replay
    ownership remains with P6.
    """

    def __init__(self, keys: SessionCommunicationKeys) -> None:
        self._tx_key = keys.tx_key()
        self._rx_key = keys.rx_key()
        self._session_id = keys.session_id
        self._next_rx = 1

    def _aad(self, sequence: int) -> bytes:
        return f"{self._session_id}:{sequence}".encode("ascii")

    def encrypt(self, plaintext: bytes, sequence: int) -> bytes:
        nonce = secrets.token_bytes(12)
        ciphertext = AESGCM(self._tx_key).encrypt(
            nonce, plaintext, self._aad(sequence)
        )
        return nonce + ciphertext

    def decrypt(self, packet: bytes, sequence: int) -> bytes:
        if sequence != self._next_rx:
            raise StubReplayError("replayed or out-of-order packet")
        nonce, ciphertext = packet[:12], packet[12:]
        plaintext = AESGCM(self._rx_key).decrypt(
            nonce, ciphertext, self._aad(sequence)
        )
        self._next_rx += 1
        return plaintext


@pytest.fixture()
def cluster():
    with MLDSASigningKey.generate() as alice_key, (
        MLDSASigningKey.generate()
    ) as bob_key:
        alice_endpoint = HandshakeEndpoint(
            "alice",
            alice_key,
            TrustStore({"bob": bob_key.public_key}),
        )
        bob_endpoint = HandshakeEndpoint(
            "bob",
            bob_key,
            TrustStore({"alice": alice_key.public_key}),
        )
        router = InMemoryRouter()
        clock = FakeClock()
        alice_manager = SessionManager(
            alice_endpoint, router, ttl_seconds=TTL_SECONDS, clock=clock
        )
        bob_manager = SessionManager(
            bob_endpoint, router, ttl_seconds=TTL_SECONDS, clock=clock
        )
        router.register(alice_manager)
        router.register(bob_manager)
        alice_adapter = CommunicationKeyAdapter(alice_manager)
        bob_adapter = CommunicationKeyAdapter(bob_manager)
        try:
            yield (
                alice_manager,
                bob_manager,
                alice_adapter,
                bob_adapter,
                clock,
                alice_endpoint,
            )
        finally:
            alice_endpoint.close()
            bob_endpoint.close()


def test_authenticated_session_established(cluster) -> None:
    """Acceptance 1: only an authenticated ACTIVE session exposes keys."""
    alice, _, alice_adapter, bob_adapter, _, _ = cluster
    metadata = alice.establish("bob")

    alice_view = alice_adapter.for_session(metadata.session_id)
    bob_view = bob_adapter.for_session(metadata.session_id)

    assert metadata.state is SessionState.ACTIVE
    assert alice_view.metadata.state is SessionState.ACTIVE
    assert alice_view.is_initiator is True
    assert bob_view.is_initiator is False
    assert alice_view.peer_id == "bob"
    assert bob_view.peer_id == "alice"


def test_bidirectional_payload_encryption(cluster) -> None:
    """Acceptance 2: initiator TX = responder RX and both directions work."""
    alice, _, alice_adapter, bob_adapter, _, _ = cluster
    session_id = alice.establish("bob").session_id
    alice_view = alice_adapter.for_session(session_id)
    bob_view = bob_adapter.for_session(session_id)

    alice_tx = alice_view.tx_key()
    alice_rx = alice_view.rx_key()
    bob_tx = bob_view.tx_key()
    bob_rx = bob_view.rx_key()

    assert len(alice_tx) == len(alice_rx) == 32
    assert hmac.compare_digest(alice_tx, bob_rx)
    assert hmac.compare_digest(alice_rx, bob_tx)
    assert not hmac.compare_digest(alice_tx, alice_rx)

    alice_channel = StubAESGCMChannel(alice_view)
    bob_channel = StubAESGCMChannel(bob_view)

    packet = alice_channel.encrypt(b"synthetic uplink", 1)
    assert bob_channel.decrypt(packet, 1) == b"synthetic uplink"

    reply = bob_channel.encrypt(b"synthetic downlink", 1)
    assert alice_channel.decrypt(reply, 1) == b"synthetic downlink"


def test_modified_ciphertext_and_wrong_key_rejected(cluster) -> None:
    """Acceptance 3: tampering and a different session key fail closed."""
    alice, _, alice_adapter, bob_adapter, _, _ = cluster
    first = alice.establish("bob")
    second = alice.establish("bob")

    first_view = alice_adapter.for_session(first.session_id)
    first_bob_view = bob_adapter.for_session(first.session_id)
    second_bob_view = bob_adapter.for_session(second.session_id)

    alice_channel = StubAESGCMChannel(first_view)
    bob_channel = StubAESGCMChannel(first_bob_view)
    wrong_key_channel = StubAESGCMChannel(second_bob_view)

    packet = alice_channel.encrypt(b"payload", 1)
    tampered = bytearray(packet)
    tampered[-1] ^= 0x01
    with pytest.raises(InvalidTag):
        bob_channel.decrypt(bytes(tampered), 1)

    tampered_nonce = bytearray(packet)
    tampered_nonce[0] ^= 0x01
    with pytest.raises(InvalidTag):
        bob_channel.decrypt(bytes(tampered_nonce), 1)

    with pytest.raises(InvalidTag):
        wrong_key_channel.decrypt(packet, 1)


def test_invalid_pending_expired_closed_sessions_rejected(cluster) -> None:
    """Acceptance 4: unknown, pending, expired, and closed sessions fail."""
    alice, bob, alice_adapter, bob_adapter, clock, alice_endpoint = cluster

    with pytest.raises(UnknownSessionError):
        alice_adapter.for_session("missing-session")

    offer = alice_endpoint.create_offer("session-pending", "bob")
    bob.accept_offer(offer)
    alice_endpoint.cancel_pending(offer.session_id)
    pending_view = bob_adapter.for_session(offer.session_id)
    with pytest.raises(SessionPendingError):
        pending_view.tx_key()
    bob.close(offer.session_id)

    expired_id = alice.establish("bob").session_id
    expired_view = alice_adapter.for_session(expired_id)
    clock.advance(TTL_SECONDS)
    with pytest.raises(SessionExpiredError):
        expired_view.tx_key()

    closed_id = alice.establish("bob").session_id
    closed_view = alice_adapter.for_session(closed_id)
    alice.close(closed_id)
    with pytest.raises(SessionClosedError):
        closed_view.tx_key()


def test_p6_aad_and_wrong_key_rejected(cluster) -> None:
    """Acceptance 6: real P6 AES-GCM rejects bad AAD, keys, and payloads."""
    alice, _, alice_adapter, bob_adapter, _, _ = cluster
    first = alice.establish("bob")
    second = alice.establish("bob")

    first_alice = alice_adapter.for_session(first.session_id)
    first_bob = bob_adapter.for_session(first.session_id)
    second_alice = alice_adapter.for_session(second.session_id)
    second_bob = bob_adapter.for_session(second.session_id)

    aad_traffic = Traffic.from_traffic_keys(
        second_alice.tx_key(), second_bob.rx_key()
    )
    sequence, body = aad_traffic.sender.seal(
        b"aad-check",
        route_id="route-1",
        probe_id="probe-1",
        session_id=second.session_id,
    )
    wrong_aad = frame_header(
        "route-1", "probe-1", first.session_id, sequence
    )
    with pytest.raises(InvalidTag):
        aad_traffic.receiver.accept(sequence, body, wrong_aad)
    good_aad = frame_header(
        "route-1", "probe-1", second.session_id, sequence
    )
    assert aad_traffic.receiver.accept(sequence, body, good_aad) == b"aad-check"

    key_traffic = Traffic.from_traffic_keys(
        second_alice.tx_key(), second_bob.rx_key()
    )
    sender_traffic = Traffic.from_traffic_keys(
        first_alice.tx_key(), first_bob.rx_key()
    )
    sequence, body = sender_traffic.sender.seal(
        b"wrong-key",
        route_id="route-1",
        probe_id="probe-1",
        session_id=first.session_id,
    )
    aad = frame_header("route-1", "probe-1", first.session_id, sequence)
    with pytest.raises(InvalidTag):
        key_traffic.receiver.accept(sequence, body, aad)

    tamper_traffic = Traffic.from_traffic_keys(
        second_alice.tx_key(), second_bob.rx_key()
    )
    sequence, body = tamper_traffic.sender.seal(
        b"tamper",
        route_id="route-1",
        probe_id="probe-1",
        session_id=second.session_id,
    )
    tampered = bytearray(body)
    tampered[-1] ^= 0x01
    aad = frame_header(
        "route-1", "probe-1", second.session_id, sequence
    )
    with pytest.raises(InvalidTag):
        tamper_traffic.receiver.accept(sequence, bytes(tampered), aad)


def test_failed_session_rejects_adapter_keys() -> None:
    """Acceptance 9: a FAILED handshake can never release keys."""
    with MLDSASigningKey.generate() as alice_key, (
        MLDSASigningKey.generate()
    ) as bob_key:
        endpoint = HandshakeEndpoint(
            "alice",
            alice_key,
            TrustStore({"bob": bob_key.public_key}),
        )
        try:
            manager = SessionManager(
                endpoint,
                FailingRouter(),
                ttl_seconds=TTL_SECONDS,
                clock=FakeClock(),
            )
            with pytest.raises(RuntimeError, match="synthetic transport"):
                manager.establish("bob")

            sessions = manager.list_sessions()
            assert sessions and sessions[0].state is SessionState.FAILED
            adapter = CommunicationKeyAdapter(manager)
            view = adapter.for_session(sessions[0].session_id)
            with pytest.raises(SessionFailedError):
                view.tx_key()
        finally:
            endpoint.close()


def test_rotation_activates_fresh_keys(cluster) -> None:
    """Acceptance 5: rotation retires old keys and activates a fresh pair."""
    alice, _, alice_adapter, bob_adapter, _, _ = cluster
    old_metadata = alice.establish("bob")
    old_view = alice_adapter.for_session(old_metadata.session_id)
    old_key = old_view.tx_key()

    new_metadata = alice.rotate(old_metadata.session_id)
    new_view = alice_adapter.for_session(new_metadata.session_id)
    new_bob_view = bob_adapter.for_session(new_metadata.session_id)

    assert new_metadata.session_id != old_metadata.session_id
    with pytest.raises(SessionClosedError):
        old_view.tx_key()

    new_key = new_view.tx_key()
    assert not hmac.compare_digest(old_key, new_key)
    assert hmac.compare_digest(new_key, new_bob_view.rx_key())

    alice_channel = StubAESGCMChannel(new_view)
    bob_channel = StubAESGCMChannel(new_bob_view)
    packet = alice_channel.encrypt(b"post-rotation", 1)
    assert bob_channel.decrypt(packet, 1) == b"post-rotation"


def test_replay_protection_through_p6_stub(cluster) -> None:
    """Acceptance 6: replayed/out-of-order packets are rejected (stub)."""
    alice, _, alice_adapter, bob_adapter, _, _ = cluster
    session_id = alice.establish("bob").session_id
    alice_channel = StubAESGCMChannel(alice_adapter.for_session(session_id))
    bob_channel = StubAESGCMChannel(bob_adapter.for_session(session_id))

    packet = alice_channel.encrypt(b"once", 1)
    assert bob_channel.decrypt(packet, 1) == b"once"

    with pytest.raises(StubReplayError):
        bob_channel.decrypt(packet, 1)
    with pytest.raises(StubReplayError):
        bob_channel.decrypt(packet, 3)


def test_no_secrets_in_metadata_or_logs(cluster, caplog) -> None:
    """Acceptance 7: adapter representations and logs hide key material."""
    alice, _, alice_adapter, _, _, _ = cluster
    with caplog.at_level(logging.DEBUG):
        session_id = alice.establish("bob").session_id
        view = alice_adapter.for_session(session_id)
        key = view.tx_key()

    key_hex = key.hex()
    metadata = view.metadata
    for text in (
        repr(view),
        repr(alice_adapter),
        repr(metadata),
        repr(metadata.as_dict()),
        caplog.text,
    ):
        assert key_hex not in text
    assert not hasattr(view, "keys")
    assert not hasattr(view, "tx_key_bytes")
