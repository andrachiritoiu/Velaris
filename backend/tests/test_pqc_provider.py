"""P4-08 tests for the P5 KeyProvider integration.

These tests import P5's real contract and KeyManager and drive them with
the real ML-KEM-768, ML-DSA-65, HKDF, handshake, and session stack via a
synthetic in-memory transport. Keys stay inside this process and are
never printed.
"""

from __future__ import annotations

import hmac
import json
import logging

import pytest

from app.security.authentication import MLDSASigningKey, TrustStore
from app.security.handshake import (
    HandshakeEndpoint,
    SessionConfirmation,
    SignedOffer,
)
from app.security.key_derivation import CommunicationDirection
from app.security.pqc_provider import (
    DirectionalKeyMaterial,
    PQCKeyProvider,
    PQCLink,
)
from app.security.session import SessionManager, SessionState
from security.key_manager import KeyManager
from security.key_provider import (
    KeyMaterial,
    KeyNotFound,
    KeyProvider,
    KeySource,
    KeyUnavailable,
)
from security.policies import SecurityPolicy
from security.qkd_emulator import QKDLinkConfig

LINK = PQCLink("link-1", "alice", "bob")
I2R = CommunicationDirection.INITIATOR_TO_RESPONDER
R2I = CommunicationDirection.RESPONDER_TO_INITIATOR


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


@pytest.fixture(
    params=[
        PQCLink("link-2", "alice", "bob"),
        PQCLink("link-2", "bob", "alice"),
    ]
)
def two_link_cluster(request):
    """Two links sharing the same endpoint pair (also covers reversed pairs)."""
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
            alice_endpoint, router, ttl_seconds=10.0, clock=clock
        )
        bob_manager = SessionManager(
            bob_endpoint, router, ttl_seconds=10.0, clock=clock
        )
        router.register(alice_manager)
        router.register(bob_manager)
        links = [LINK, request.param]
        alice_provider = PQCKeyProvider("alice", alice_manager, links)
        bob_provider = PQCKeyProvider("bob", bob_manager, links)
        try:
            yield alice_provider, bob_provider
        finally:
            alice_endpoint.close()
            bob_endpoint.close()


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
            alice_endpoint, router, ttl_seconds=10.0, clock=clock
        )
        bob_manager = SessionManager(
            bob_endpoint, router, ttl_seconds=10.0, clock=clock
        )
        router.register(alice_manager)
        router.register(bob_manager)
        alice_provider = PQCKeyProvider("alice", alice_manager, [LINK])
        bob_provider = PQCKeyProvider("bob", bob_manager, [LINK])
        try:
            yield (
                alice_provider,
                bob_provider,
                alice_manager,
                bob_manager,
                clock,
                alice_endpoint,
                bob_endpoint,
            )
        finally:
            alice_endpoint.close()
            bob_endpoint.close()


def test_provider_satisfies_p5_contract(cluster) -> None:
    """Acceptance 1: structural compatibility with P5's KeyProvider."""
    alice, bob, _, _, _, _, _ = cluster

    assert isinstance(alice, KeyProvider)
    assert isinstance(bob, KeyProvider)
    assert alice.source is KeySource.PQC
    assert bob.source is KeySource.PQC
    assert alice.is_available("link-1") is True
    assert alice.is_available("unknown-link") is False


def test_authenticated_session_establishment(cluster) -> None:
    """Acceptance 2: get_key runs a real authenticated handshake."""
    alice, bob, _, _, _, _, _ = cluster
    key = alice.get_key("link-1", "alice")

    assert isinstance(key, KeyMaterial)
    assert key.source is KeySource.PQC
    assert key.link_id == "link-1"
    assert len(key.key) == 32
    assert key.expires_at is not None and key.expires_at > key.created_at

    peer_key = bob.get_key_by_id(
        "link-1", key.key_id, "bob", handshake=key.handshake
    )
    assert hmac.compare_digest(key.key, peer_key.key)
    assert peer_key.metadata().source is KeySource.PQC


def test_directional_key_access(cluster) -> None:
    """Acceptance 3: both directions are available once per participant."""
    alice, bob, _, _, _, _, _ = cluster
    key = alice.get_key("link-1", "alice")
    peer_key = bob.get_key_by_id("link-1", key.key_id, "bob")
    assert hmac.compare_digest(key.key, peer_key.key)

    initiator_r2i = alice.get_directional_key(
        "link-1", key.key_id, "alice", R2I
    )
    responder_r2i = bob.get_directional_key(
        "link-1", key.key_id, "bob", "responder-to-initiator"
    )

    assert isinstance(initiator_r2i, DirectionalKeyMaterial)
    assert initiator_r2i.direction is R2I
    assert hmac.compare_digest(
        initiator_r2i.material.key, responder_r2i.material.key
    )
    assert not hmac.compare_digest(key.key, initiator_r2i.material.key)

    # Each requester receives each direction at most once.
    with pytest.raises(KeyNotFound):
        alice.get_directional_key("link-1", key.key_id, "alice", I2R)
    with pytest.raises(KeyNotFound):
        bob.get_directional_key("link-1", key.key_id, "bob", I2R)

    with pytest.raises(ValueError):
        alice.get_directional_key("link-1", key.key_id, "alice", "sideways")


def test_pqc_source_metadata(cluster) -> None:
    """Acceptance 4: P5 metadata identifies PQC and hides key bytes."""
    alice, _, _, _, _, _, _ = cluster
    key = alice.get_key("link-1", "alice")
    metadata = key.metadata()

    assert metadata.source is KeySource.PQC
    assert metadata.link_id == "link-1"
    assert metadata.size_bytes == 32
    assert "key" not in type(metadata).model_fields

    provider_metadata = alice.provider_metadata()
    assert provider_metadata["source"] == "PQC"
    assert provider_metadata["endpoint_id"] == "alice"
    assert provider_metadata["links"] == ["link-1"]


def test_expired_sessions_reject_access(cluster) -> None:
    """Acceptance 5a: TTL expiry blocks provider key retrieval."""
    alice, bob, _, _, clock, _, _ = cluster
    key = alice.get_key("link-1", "alice")

    clock.advance(10.0)
    with pytest.raises(KeyNotFound):
        bob.get_key_by_id("link-1", key.key_id, "bob")
    with pytest.raises(KeyNotFound):
        alice.get_directional_key("link-1", key.key_id, "alice", R2I)


def test_closed_sessions_reject_access(cluster) -> None:
    """Acceptance 5b: invalidation blocks subsequent key retrieval."""
    alice, bob, _, _, _, _, _ = cluster
    key = alice.get_key("link-1", "alice")

    bob.invalidate_session("link-1", key.key_id, "bob")
    with pytest.raises(KeyNotFound):
        bob.get_key_by_id("link-1", key.key_id, "bob")
    with pytest.raises(KeyNotFound):
        bob.get_directional_key("link-1", key.key_id, "bob", R2I)

    alice.invalidate_session("link-1", key.key_id, "alice")
    with pytest.raises(KeyNotFound):
        alice.get_directional_key("link-1", key.key_id, "alice", R2I)


def test_rotation_establishes_fresh_keys(cluster) -> None:
    """Acceptance 6a: rotation creates a fresh session and retires the old."""
    alice, bob, _, _, _, _, _ = cluster
    old_key = alice.get_key("link-1", "alice")
    new_metadata = alice.rotate_session(
        "link-1", old_key.key_id, "alice"
    )

    assert new_metadata.session_id != old_key.key_id
    assert new_metadata.state is SessionState.ACTIVE
    assert alice.get_session_metadata(
        "link-1", old_key.key_id, "alice"
    ).state is SessionState.CLOSED
    with pytest.raises(KeyNotFound):
        alice.get_directional_key("link-1", old_key.key_id, "alice", R2I)

    new_i2r = alice.get_directional_key(
        "link-1", new_metadata.session_id, "alice", I2R
    )
    peer_new = bob.get_key_by_id(
        "link-1", new_metadata.session_id, "bob"
    )
    assert hmac.compare_digest(new_i2r.material.key, peer_new.key)
    assert not hmac.compare_digest(old_key.key, peer_new.key)


def test_invalidation_is_idempotent(cluster) -> None:
    """Acceptance 6b: repeated invalidation is safe."""
    alice, _, _, _, _, _, _ = cluster
    key = alice.get_key("link-1", "alice")
    alice.invalidate_session("link-1", key.key_id, "alice")
    alice.invalidate_session("link-1", key.key_id, "alice")
    assert alice.get_session_metadata(
        "link-1", key.key_id, "alice"
    ).state is SessionState.CLOSED


def test_provider_errors_propagate(cluster) -> None:
    """Acceptance 7: contract errors are raised, never fake success."""
    alice, bob, _, _, _, _, _ = cluster
    key = alice.get_key("link-1", "alice")

    with pytest.raises(KeyUnavailable):
        alice.get_key("unknown-link", "alice")
    with pytest.raises(KeyNotFound):
        alice.get_key("link-1", "bob")
    with pytest.raises(KeyNotFound):
        bob.get_key_by_id("link-1", key.key_id, "alice")
    bob.get_key_by_id("link-1", key.key_id, "bob")
    with pytest.raises(KeyNotFound):
        bob.get_key_by_id("link-1", key.key_id, "bob")


def test_establishment_failure_propagates() -> None:
    """Acceptance 7b: a failed handshake raises KeyUnavailable."""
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
                ttl_seconds=10.0,
                clock=FakeClock(),
            )
            provider = PQCKeyProvider("alice", manager, [LINK])
            with pytest.raises(KeyUnavailable):
                provider.get_key("link-1", "alice")
            sessions = manager.list_sessions()
            assert len(sessions) == 1
            assert sessions[0].state is SessionState.FAILED
        finally:
            endpoint.close()


def test_public_metadata_contains_no_secrets(cluster, caplog) -> None:
    """Acceptance 8: metadata, dumps, repr and logs hide the key."""
    alice, _, _, _, _, _, _ = cluster
    with caplog.at_level(logging.DEBUG):
        key = alice.get_key("link-1", "alice")
        session_metadata = alice.get_session_metadata(
            "link-1", key.key_id, "alice"
        )

    key_hex = key.key.hex()
    for text in (
        repr(key),
        str(key),
        key.model_dump_json(),
        key.metadata().model_dump_json(),
        repr(session_metadata),
        session_metadata.as_dict().__repr__(),
        json.dumps(alice.provider_metadata(), sort_keys=True),
        caplog.text,
    ):
        assert key_hex not in text
    assert "key" not in key.model_dump()


def test_p5_key_manager_integration(cluster) -> None:
    """Acceptance 1/2: actual P5 KeyManager consumes the provider."""
    alice, bob, _, _, _, _, _ = cluster
    alice_manager = KeyManager(alice)
    bob_manager = KeyManager(bob)
    config = QKDLinkConfig(
        link_id="link-1", endpoint_a="alice", endpoint_b="bob", seed=7
    )
    alice_manager.register_link(config)
    bob_manager.register_link(config)

    session_id = alice_manager.open_session(
        "link-1", "alice", SecurityPolicy.QKD_PREFERRED
    )
    key, decision = alice_manager.request_key(session_id, "alice")

    assert key.source is KeySource.PQC
    assert decision.is_fallback is True
    peer_key = bob_manager.peer_key(
        "link-1", key.key_id, "bob", KeySource.PQC, key.handshake
    )
    assert hmac.compare_digest(key.key, peer_key.key)


def test_cross_link_retrieval_rejected(two_link_cluster) -> None:
    """Cross-link key retrieval is rejected, including reversed pairs."""
    alice, bob = two_link_cluster
    key = alice.get_key("link-1", "alice")
    peer = bob.get_key_by_id("link-1", key.key_id, "bob")
    assert hmac.compare_digest(key.key, peer.key)

    with pytest.raises(KeyNotFound):
        bob.get_key_by_id("link-2", key.key_id, "bob")
    with pytest.raises(KeyNotFound):
        bob.get_directional_key("link-2", key.key_id, "bob", R2I)


def test_links_sharing_endpoints_use_distinct_sessions(two_link_cluster) -> None:
    """Links sharing endpoints get independent, non-cross-retrievable keys."""
    alice, bob = two_link_cluster
    first = alice.get_key("link-1", "alice")
    second = alice.get_key("link-2", "alice")

    assert first.key_id != second.key_id
    assert not hmac.compare_digest(first.key, second.key)

    first_peer = bob.get_key_by_id("link-1", first.key_id, "bob")
    second_peer = bob.get_key_by_id("link-2", second.key_id, "bob")
    assert hmac.compare_digest(first.key, first_peer.key)
    assert hmac.compare_digest(second.key, second_peer.key)

    with pytest.raises(KeyNotFound):
        bob.get_key_by_id("link-2", first.key_id, "bob")
    with pytest.raises(KeyNotFound):
        bob.get_key_by_id("link-1", second.key_id, "bob")


def test_unbound_session_rejected(cluster) -> None:
    """A session without link binding is never accepted by the provider."""
    alice, bob, alice_manager, _, _, _, _ = cluster
    metadata = alice_manager.establish("bob")

    with pytest.raises(KeyNotFound):
        alice.get_session_metadata(
            "link-1", metadata.session_id, "alice"
        )
    with pytest.raises(KeyNotFound):
        bob.get_key_by_id("link-1", metadata.session_id, "bob")


def test_rotation_preserves_link_binding(two_link_cluster) -> None:
    """Rotated sessions remain bound to their original link."""
    alice, bob = two_link_cluster
    first = alice.get_key("link-1", "alice")
    rotated = alice.rotate_session("link-1", first.key_id, "alice")

    assert rotated.link_id == "link-1"
    new_key = alice.get_directional_key(
        "link-1", rotated.session_id, "alice", I2R
    )
    peer = bob.get_key_by_id("link-1", rotated.session_id, "bob")
    assert hmac.compare_digest(new_key.material.key, peer.key)

    with pytest.raises(KeyNotFound):
        bob.get_key_by_id("link-2", rotated.session_id, "bob")


def test_constructor_validation(cluster) -> None:
    """Mismatched endpoints and duplicate link IDs are rejected."""
    _, _, alice_manager, _, _, _, _ = cluster
    with pytest.raises(ValueError):
        PQCKeyProvider("bob", alice_manager, [LINK])
    with pytest.raises(ValueError):
        PQCKeyProvider("alice", alice_manager, [LINK, LINK])
