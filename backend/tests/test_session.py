"""P4-07 acceptance tests for the authenticated PQC session manager.

The tests use real ML-KEM-768, ML-DSA-65, and HKDF-SHA256 through the
P4-06 handshake, connected by a synthetic in-memory transport. Session
keys stay inside this process and are never printed.
"""

from __future__ import annotations

import hmac
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.security.authentication import MLDSASigningKey, TrustStore
from app.security.handshake import (
    HandshakeEndpoint,
    SessionConfirmation,
    SignedOffer,
)
from app.security.key_derivation import CommunicationDirection
from app.security.session import (
    InvalidSessionDirectionError,
    SessionBusyError,
    SessionClosedError,
    SessionExpiredError,
    SessionFailedError,
    SessionManager,
    SessionPendingError,
    SessionState,
    UnknownSessionError,
)

I2R = CommunicationDirection.INITIATOR_TO_RESPONDER
R2I = CommunicationDirection.RESPONDER_TO_INITIATOR


class FakeClock:
    """Injectable deterministic monotonic clock."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class InMemoryRouter:
    """Synthetic transport connecting managers in one process."""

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
    """Transport that always fails before any peer handshake."""

    def request_handshake(self, peer_id: str, offer: SignedOffer):
        raise RuntimeError("synthetic transport failure")

    def deliver_confirmation(
        self, peer_id: str, confirmation: SessionConfirmation
    ) -> None:
        raise AssertionError("confirmation must not be delivered")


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
        alice = SessionManager(
            alice_endpoint, router, ttl_seconds=10.0, clock=clock
        )
        bob = SessionManager(
            bob_endpoint, router, ttl_seconds=10.0, clock=clock
        )
        router.register(alice)
        router.register(bob)
        try:
            yield alice, bob, clock, alice_endpoint, bob_endpoint
        finally:
            alice_endpoint.close()
            bob_endpoint.close()


def test_authenticated_session_activation(cluster) -> None:
    """Acceptance 1: both endpoints activate after mutual confirmation."""
    alice, bob, clock, _, _ = cluster
    meta = alice.establish("bob")

    assert meta.state is SessionState.ACTIVE
    assert meta.peer_id == "bob"
    assert meta.is_initiator is True
    assert meta.activated_at == clock.now
    assert meta.expires_at == clock.now + 10.0

    responder_meta = bob.get_session(meta.session_id)
    assert responder_meta.state is SessionState.ACTIVE
    assert responder_meta.peer_id == "alice"
    assert responder_meta.is_initiator is False


def test_unique_session_identifiers(cluster) -> None:
    """Acceptance 2: every establishment gets a unique identifier."""
    alice, _, _, _, _ = cluster
    session_ids = [alice.establish("bob").session_id for _ in range(5)]

    assert len(set(session_ids)) == 5
    assert all(len(session_id) == 32 for session_id in session_ids)


def test_directional_key_access(cluster) -> None:
    """Acceptance 3: matching global directions expose matching keys."""
    alice, bob, _, _, _ = cluster
    session_id = alice.establish("bob").session_id

    initiator_i2r = alice.get_key(session_id, I2R)
    responder_i2r = bob.get_key(session_id, "initiator-to-responder")
    initiator_r2i = alice.get_key(session_id, R2I)
    responder_r2i = bob.get_key(session_id, "responder-to-initiator")

    assert len(initiator_i2r) == len(responder_i2r) == 32
    assert len(initiator_r2i) == len(responder_r2i) == 32
    assert hmac.compare_digest(initiator_i2r, responder_i2r)
    assert hmac.compare_digest(initiator_r2i, responder_r2i)
    assert not hmac.compare_digest(initiator_i2r, initiator_r2i)


def test_invalid_direction_rejected(cluster) -> None:
    """Direction labels outside the agreed set are rejected."""
    alice, _, _, _, _ = cluster
    session_id = alice.establish("bob").session_id

    with pytest.raises(InvalidSessionDirectionError):
        alice.get_key(session_id, "sideways")


def test_failed_handshake_prevents_activation() -> None:
    """Acceptance 4: transport failure yields FAILED, never ACTIVE."""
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
            with pytest.raises(RuntimeError, match="synthetic transport"):
                manager.establish("bob")

            sessions = manager.list_sessions()
            assert len(sessions) == 1
            assert sessions[0].state is SessionState.FAILED
            with pytest.raises(SessionFailedError):
                manager.get_key(sessions[0].session_id, I2R)
        finally:
            endpoint.close()


def test_expiration_with_injectable_clock(cluster) -> None:
    """Acceptance 5: TTL expiry is driven by the injected clock."""
    alice, bob, clock, _, _ = cluster
    meta = alice.establish("bob")

    clock.advance(10.0)
    assert alice.expire_sessions() == 1
    assert alice.get_session(meta.session_id).state is SessionState.EXPIRED
    with pytest.raises(SessionExpiredError):
        alice.get_key(meta.session_id, I2R)

    # The responder independently observes the same TTL expiry.
    assert bob.get_session(meta.session_id).state is SessionState.EXPIRED


def test_closed_and_unknown_sessions_reject_key_access(cluster) -> None:
    """Acceptance 6: closed/unknown sessions cannot release keys."""
    alice, _, _, _, _ = cluster
    meta = alice.establish("bob")

    alice.close(meta.session_id)
    assert alice.get_session(meta.session_id).state is SessionState.CLOSED
    with pytest.raises(SessionClosedError):
        alice.get_key(meta.session_id, I2R)

    alice.close(meta.session_id)  # idempotent

    with pytest.raises(UnknownSessionError):
        alice.get_session("missing-session")
    with pytest.raises(UnknownSessionError):
        alice.get_key("missing-session", I2R)


def test_pending_session_rejects_key_access(cluster) -> None:
    """Unauthenticated PENDING sessions never release application keys."""
    alice, bob, _, alice_endpoint, _ = cluster
    offer = alice_endpoint.create_offer("session-pending", "bob")
    bob.accept_offer(offer)
    session_id = offer.session_id

    assert bob.get_session(session_id).state is SessionState.PENDING
    with pytest.raises(SessionPendingError):
        bob.get_key(session_id, I2R)

    bob.close(session_id)
    assert bob.get_session(session_id).state is SessionState.CLOSED


def test_rotation_establishes_fresh_keys(cluster) -> None:
    """Acceptance 7: rotation creates a new session and retires the old one."""
    alice, bob, _, _, _ = cluster
    old_meta = alice.establish("bob")
    old_key = alice.get_key(old_meta.session_id, I2R)

    new_meta = alice.rotate(old_meta.session_id)

    assert new_meta.session_id != old_meta.session_id
    assert new_meta.state is SessionState.ACTIVE
    assert alice.get_session(old_meta.session_id).state is SessionState.CLOSED
    with pytest.raises(SessionClosedError):
        alice.get_key(old_meta.session_id, I2R)

    new_key = alice.get_key(new_meta.session_id, I2R)
    assert not hmac.compare_digest(old_key, new_key)
    assert hmac.compare_digest(
        new_key, bob.get_key(new_meta.session_id, I2R)
    )
    assert bob.get_session(new_meta.session_id).state is SessionState.ACTIVE


def test_concurrent_operations_preserve_state(cluster) -> None:
    """Acceptance 8: concurrent reads/close keep a consistent state."""
    alice, _, _, _, _ = cluster
    meta = alice.establish("bob")
    expected_key = alice.get_key(meta.session_id, I2R)

    results: list[bytes] = []
    errors: list[BaseException] = []
    start = threading.Event()

    def reader() -> None:
        start.wait()
        try:
            for _ in range(50):
                assert (
                    alice.get_session(meta.session_id).state
                    is SessionState.ACTIVE
                )
                results.append(alice.get_key(meta.session_id, I2R))
        except BaseException as exc:  # noqa: BLE001 - surfaced below
            errors.append(exc)

    threads = [threading.Thread(target=reader) for _ in range(8)]
    for thread in threads:
        thread.start()
    start.set()
    for thread in threads:
        thread.join()

    assert not errors
    assert len(results) == 400
    assert all(
        hmac.compare_digest(expected_key, key) for key in results
    )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(alice.close, [meta.session_id] * 32))
    assert alice.get_session(meta.session_id).state is SessionState.CLOSED


def test_concurrent_rotation_and_invalidation_preserve_state(cluster) -> None:
    """Acceptance 10: concurrent rotate/close leaves consistent state."""
    alice, _, _, _, _ = cluster

    for _ in range(5):
        meta = alice.establish("bob")
        barrier = threading.Barrier(3)
        new_sessions: list = []
        errors: list[BaseException] = []

        def rotate_worker() -> None:
            barrier.wait()
            try:
                new_sessions.append(alice.rotate(meta.session_id))
            except (SessionClosedError, SessionBusyError):
                pass
            except BaseException as exc:  # noqa: BLE001 - surfaced below
                errors.append(exc)

        def invalidate_worker() -> None:
            barrier.wait()
            try:
                alice.close(meta.session_id)
            except BaseException as exc:  # noqa: BLE001 - surfaced below
                errors.append(exc)

        def read_worker() -> None:
            barrier.wait()
            for _ in range(20):
                try:
                    assert len(alice.get_key(meta.session_id, I2R)) == 32
                except (SessionClosedError, SessionBusyError):
                    break
                except BaseException as exc:  # noqa: BLE001 - surfaced below
                    errors.append(exc)
                    break

        workers = [
            threading.Thread(target=rotate_worker),
            threading.Thread(target=invalidate_worker),
            threading.Thread(target=read_worker),
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()

        assert not errors
        assert alice.get_session(meta.session_id).state is SessionState.CLOSED
        if new_sessions:
            new_meta = new_sessions[0]
            assert new_meta.state is SessionState.ACTIVE
            assert new_meta.session_id != meta.session_id
            assert len(alice.get_key(new_meta.session_id, I2R)) == 32
            alice.close(new_meta.session_id)


def test_metadata_contains_no_secrets(cluster, caplog) -> None:
    """Acceptance 9: metadata and representations expose no key material."""
    alice, _, _, _, _ = cluster
    with caplog.at_level(logging.DEBUG):
        meta = alice.establish("bob")
        key = alice.get_key(meta.session_id, I2R)

    key_hex = key.hex()
    data = meta.as_dict()
    for value in data.values():
        assert not isinstance(value, (bytes, bytearray))

    assert key_hex not in repr(meta)
    assert key_hex not in repr(alice)
    assert key_hex not in caplog.text
    assert not hasattr(meta, "keys")
