"""P4-10 acceptance tests for QKD-to-PQC fallback.

P5's real KeyManager, policies, and emulated QKD drive the fallback
decision. P4 providers establish real authenticated PQC sessions. P6 is
absent, so AES-GCM/nonce/AAD/anti-replay is a contract-compatible test
stub using ``cryptography``. Keys stay in this process and are never
printed.
"""

from __future__ import annotations

import hmac
import json
import logging

import pytest
from cryptography.exceptions import InvalidTag

from app.security.authentication import MLDSASigningKey, TrustStore
from app.security.communication_adapter import CommunicationKeyAdapter
from app.security.handshake import (
    HandshakeEndpoint,
    SessionConfirmation,
    SignedOffer,
)
from app.security.pqc_provider import PQCKeyProvider, PQCLink
from app.security.session import (
    SessionClosedError,
    SessionManager,
    SessionState,
    UnknownSessionError,
)
from security.key_manager import KeyManager
from security.key_provider import (
    DowngradeBlocked,
    KeyNotFound,
    KeySource,
    KeyUnavailable,
    PolicyViolation,
)
from security.encryption import ReplayRejected, Traffic, frame_header
from security.policies import SecurityPolicy
from security.qkd_emulator import QKDLinkConfig

LINK_ID = "link-1"
LINK = PQCLink(LINK_ID, "alice", "bob")
QKD_CONFIG = QKDLinkConfig(
    link_id=LINK_ID, endpoint_a="alice", endpoint_b="bob", seed=7
)
TTL_SECONDS = 10.0


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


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
        raise RuntimeError("synthetic PQC authentication failure")

    def deliver_confirmation(
        self, peer_id: str, confirmation: SessionConfirmation
    ) -> None:
        raise AssertionError("confirmation must not be delivered")


ROUTE_ID = "route-1"
PROBE_ID = "probe-1"


def _p6_traffic(alice_view, bob_view):
    """Build P6 traffic in both directions from matching adapter keys."""
    forward = Traffic.from_traffic_keys(
        alice_view.tx_key(), bob_view.rx_key()
    )
    reverse = Traffic.from_traffic_keys(
        bob_view.tx_key(), alice_view.rx_key()
    )
    return forward, reverse


def _p6_seal(traffic: Traffic, payload: bytes, session_id: str):
    sequence, body = traffic.sender.seal(
        payload,
        route_id=ROUTE_ID,
        probe_id=PROBE_ID,
        session_id=session_id,
    )
    return sequence, body, frame_header(
        ROUTE_ID, PROBE_ID, session_id, sequence
    )


def _p6_round_trip(
    traffic: Traffic, payload: bytes, session_id: str
) -> bytes:
    sequence, body, aad = _p6_seal(traffic, payload, session_id)
    return traffic.receiver.accept(sequence, body, aad)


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
        alice_provider = PQCKeyProvider("alice", alice_manager, [LINK])
        bob_provider = PQCKeyProvider("bob", bob_manager, [LINK])
        alice_key_manager = KeyManager(alice_provider)
        bob_key_manager = KeyManager(bob_provider)
        alice_key_manager.register_link(QKD_CONFIG)
        bob_key_manager.register_link(QKD_CONFIG)
        alice_adapter = CommunicationKeyAdapter(alice_manager)
        bob_adapter = CommunicationKeyAdapter(bob_manager)
        try:
            yield (
                alice_key_manager,
                bob_key_manager,
                alice_provider,
                bob_provider,
                alice_manager,
                bob_manager,
                alice_adapter,
                bob_adapter,
                alice_endpoint,
            )
        finally:
            alice_endpoint.close()
            bob_endpoint.close()


def _fallback_key(key_manager: KeyManager, policy=SecurityPolicy.QKD_PREFERRED):
    session_id = key_manager.open_session(LINK_ID, "alice", policy)
    return key_manager.request_key(session_id, "alice")


def _peer_fetch(bob_key_manager: KeyManager, key):
    return bob_key_manager.peer_key(
        LINK_ID, key.key_id, "bob", KeySource.PQC, key.handshake
    )


def test_qkd_unavailable_fallback_establishes_pqc(cluster) -> None:
    """Acceptance 1: empty QKD pool + QKD_PREFERRED falls back to PQC."""
    alice_km, bob_km, alice_provider, _, _, _, _, _, _ = cluster
    key, decision = _fallback_key(alice_km)

    assert key.source is KeySource.PQC
    assert decision.is_fallback is True
    peer = _peer_fetch(bob_km, key)
    assert hmac.compare_digest(key.key, peer.key)

    issued = [
        event
        for event in alice_provider.events()
        if event.event == "key_issued" and event.session_id == key.key_id
    ]
    assert issued and issued[0].source == "PQC"
    assert issued[0].duration_seconds >= 0.0
    assert issued[0].duration_seconds < 5.0

    audit = [
        event
        for event in alice_km.audit.events()
        if event.event == "key_issued"
    ]
    assert audit[-1].details_dict()["source"] == "PQC"
    assert audit[-1].details_dict()["is_fallback"] is True


def test_qkd_exhaustion_triggers_authorized_fallback(cluster) -> None:
    """Acceptance 2: draining QKD pool changes an authorized session to PQC."""
    alice_km, bob_km, _, _, _, _, _, _, _ = cluster
    alice_km.tick(3)
    session_id = alice_km.open_session(
        LINK_ID, "alice", SecurityPolicy.QKD_PREFERRED
    )
    first, first_decision = alice_km.request_key(session_id, "alice")
    assert first.source is KeySource.QKD
    assert first_decision.is_fallback is False

    alice_km.drain_reserve(LINK_ID)
    second, second_decision = alice_km.request_key(session_id, "alice")

    assert second.source is KeySource.PQC
    assert second_decision.is_fallback is True
    assert second_decision.requires_new_session is True
    peer = _peer_fetch(bob_km, second)
    assert hmac.compare_digest(second.key, peer.key)

    changes = [
        event.details_dict()
        for event in alice_km.audit.events()
        if event.event == "session_source_changed"
    ]
    assert changes and changes[-1]["downgrade"] is True


def test_qkd_only_policy_blocks_fallback(cluster) -> None:
    """Acceptance 3: QKD_ONLY refuses PQC fallback and creates no session."""
    alice_km, _, alice_provider, _, alice_manager, _, _, _, _ = cluster
    session_id = alice_km.open_session(
        LINK_ID, "alice", SecurityPolicy.QKD_ONLY
    )

    with pytest.raises(PolicyViolation):
        alice_km.request_key(session_id, "alice")

    assert alice_provider.events() == ()
    assert all(
        metadata.state is not SessionState.ACTIVE
        for metadata in alice_manager.list_sessions()
    )


def test_qkd_only_blocks_downgrade_after_qkd_exhaustion(cluster) -> None:
    """Acceptance 11: an established QKD session cannot downgrade to PQC."""
    alice_km, _, _, _, _, _, _, _, _ = cluster
    alice_km.tick(3)
    session_id = alice_km.open_session(
        LINK_ID, "alice", SecurityPolicy.QKD_ONLY
    )
    key, _ = alice_km.request_key(session_id, "alice")
    assert key.source is KeySource.QKD

    alice_km.drain_reserve(LINK_ID)
    with pytest.raises(DowngradeBlocked):
        alice_km.request_key(session_id, "alice")


def test_failed_pqc_authentication_blocks_communication() -> None:
    """Acceptance 4: failed ML-DSA/handshake yields no usable session."""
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
            provider = PQCKeyProvider("alice", manager, [LINK])
            key_manager = KeyManager(provider)
            key_manager.register_link(QKD_CONFIG)
            session_id = key_manager.open_session(
                LINK_ID, "alice", SecurityPolicy.QKD_PREFERRED
            )

            with pytest.raises(KeyUnavailable):
                key_manager.request_key(session_id, "alice")

            assert provider.events() == ()
            sessions = manager.list_sessions()
            assert sessions and all(
                metadata.state is not SessionState.ACTIVE
                for metadata in sessions
            )
            adapter = CommunicationKeyAdapter(manager)
            with pytest.raises(UnknownSessionError):
                adapter.for_session("no-session")
        finally:
            endpoint.close()


def test_fresh_directional_keys_and_encrypted_communication(cluster) -> None:
    """Acceptance 5/7: fresh directional keys support AES-GCM both ways."""
    alice_km, bob_km, _, _, _, _, alice_adapter, bob_adapter, _ = cluster
    key, _ = _fallback_key(alice_km)
    peer = _peer_fetch(bob_km, key)
    assert hmac.compare_digest(key.key, peer.key)

    alice_view = alice_adapter.for_session(key.key_id)
    bob_view = bob_adapter.for_session(key.key_id)
    assert hmac.compare_digest(alice_view.tx_key(), bob_view.rx_key())
    assert hmac.compare_digest(alice_view.rx_key(), bob_view.tx_key())
    assert not hmac.compare_digest(
        alice_view.tx_key(), alice_view.rx_key()
    )

    forward, reverse = _p6_traffic(alice_view, bob_view)
    assert _p6_round_trip(
        forward, b"fallback uplink", key.key_id
    ) == b"fallback uplink"
    assert _p6_round_trip(
        reverse, b"fallback downlink", key.key_id
    ) == b"fallback downlink"


def test_p6_replay_and_tamper_rejected_after_fallback(cluster) -> None:
    """P6's real AES-GCM/replay window protects post-fallback traffic."""
    alice_km, _, _, _, _, _, alice_adapter, bob_adapter, _ = cluster
    key, _ = _fallback_key(alice_km)
    alice_view = alice_adapter.for_session(key.key_id)
    bob_view = bob_adapter.for_session(key.key_id)
    forward, _ = _p6_traffic(alice_view, bob_view)

    sequence, body, aad = _p6_seal(forward, b"once", key.key_id)
    assert forward.receiver.accept(sequence, body, aad) == b"once"
    with pytest.raises(ReplayRejected):
        forward.receiver.accept(sequence, body, aad)

    next_sequence, next_body, next_aad = _p6_seal(
        forward, b"tamper", key.key_id
    )
    tampered = bytearray(next_body)
    tampered[-1] ^= 0x01
    with pytest.raises(InvalidTag):
        forward.receiver.accept(
            next_sequence, bytes(tampered), next_aad
        )


def test_previous_session_cannot_be_reused_after_replacement(cluster) -> None:
    """Acceptance 6: replacement retires both endpoints; stale keys fail."""
    (
        alice_km,
        bob_km,
        alice_provider,
        bob_provider,
        _,
        _,
        alice_adapter,
        bob_adapter,
        _,
    ) = cluster

    old_key, _ = _fallback_key(alice_km)
    old_peer = _peer_fetch(bob_km, old_key)
    assert hmac.compare_digest(old_key.key, old_peer.key)
    old_alice_view = alice_adapter.for_session(old_key.key_id)
    old_bob_view = bob_adapter.for_session(old_key.key_id)
    old_key_bytes = old_alice_view.tx_key()

    new_key, _ = _fallback_key(alice_km)
    new_peer = _peer_fetch(bob_km, new_key)
    assert new_key.key_id != old_key.key_id
    assert not hmac.compare_digest(old_key_bytes, new_key.key)

    # The fallback orchestrator coordinates retirement across both endpoints.
    alice_provider.invalidate_session(LINK_ID, old_key.key_id, "alice")
    bob_provider.invalidate_session(LINK_ID, old_key.key_id, "bob")

    with pytest.raises(SessionClosedError):
        old_alice_view.tx_key()
    with pytest.raises(SessionClosedError):
        old_bob_view.tx_key()
    with pytest.raises(KeyNotFound):
        bob_provider.get_key_by_id(LINK_ID, old_key.key_id, "bob")

    new_alice_view = alice_adapter.for_session(new_key.key_id)
    new_bob_view = bob_adapter.for_session(new_key.key_id)
    assert hmac.compare_digest(new_key.key, new_peer.key)

    forward, reverse = _p6_traffic(new_alice_view, new_bob_view)
    assert _p6_round_trip(
        forward, b"new session", new_key.key_id
    ) == b"new session"
    assert _p6_round_trip(
        reverse, b"new reply", new_key.key_id
    ) == b"new reply"


def test_repeated_fallback_preserves_consistency(cluster) -> None:
    """Acceptance 8: repeated fallbacks produce unique, consistent sessions."""
    (
        alice_km,
        bob_km,
        alice_provider,
        bob_provider,
        _,
        _,
        alice_adapter,
        bob_adapter,
        _,
    ) = cluster

    seen_ids: set[str] = set()
    seen_keys: list[bytes] = []
    previous_id: str | None = None

    for iteration in range(3):
        key, decision = _fallback_key(alice_km)
        peer = _peer_fetch(bob_km, key)
        assert decision.is_fallback is True
        assert hmac.compare_digest(key.key, peer.key)
        assert key.key_id not in seen_ids
        seen_ids.add(key.key_id)
        seen_keys.append(key.key)

        alice_view = alice_adapter.for_session(key.key_id)
        bob_view = bob_adapter.for_session(key.key_id)
        forward, reverse = _p6_traffic(alice_view, bob_view)
        payload = f"iteration-{iteration}".encode()
        assert _p6_round_trip(forward, payload, key.key_id) == payload
        assert _p6_round_trip(
            reverse, b"ack", key.key_id
        ) == b"ack"

        if previous_id is not None:
            alice_provider.invalidate_session(LINK_ID, previous_id, "alice")
            bob_provider.invalidate_session(LINK_ID, previous_id, "bob")
        previous_id = key.key_id

    assert len(set(seen_keys)) == 3


def test_no_secret_disclosure(cluster, caplog) -> None:
    """Acceptance 9: events, metadata, audit, and logs hide key bytes."""
    alice_km, bob_km, alice_provider, _, _, _, _, _, _ = cluster
    with caplog.at_level(logging.DEBUG):
        key, _ = _fallback_key(alice_km)
        peer = _peer_fetch(bob_km, key)
        events = alice_provider.events()
        provider_metadata = alice_provider.provider_metadata()
        audit = [event.details_dict() for event in alice_km.audit.events()]

    key_hex = key.key.hex()
    renderings = [
        repr(key),
        key.model_dump_json(),
        repr(peer),
        json.dumps(provider_metadata, sort_keys=True),
        json.dumps([event.as_dict() for event in events], sort_keys=True),
        json.dumps(audit, sort_keys=True),
        caplog.text,
    ]
    for text in renderings:
        assert key_hex not in text
