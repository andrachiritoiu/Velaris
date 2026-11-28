"""Authenticated PQC session lifecycle manager (P4-07).

Owns session identifiers, state transitions, TTL/expiry, rotation, and
directional key access above the P4-06 authenticated handshake.

States::

    PENDING -> ACTIVE -> EXPIRED
       |         |  \\-> CLOSED
       |         \\----> CLOSED
       \\----------> FAILED / EXPIRED / CLOSED

Sessions become ACTIVE only after the authenticated handshake has
verified the peer's ML-DSA-65 signature and key confirmation. Keys are
released only to ACTIVE sessions. Metadata never contains key material,
and no secrets are persisted or logged.

A narrow transport abstraction carries the two handshake messages; this
module deliberately does not implement networking, QKD policy, AES-GCM,
or session resumption. Python cannot guarantee zeroization of immutable
secret bytes, so closing/expiring a session drops references but does not
claim secure erasure.
"""

from __future__ import annotations

import math
import secrets
import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Dict, List, Optional, Protocol, Tuple, Union

from app.security.authentication import AuthenticationError, validate_identity
from app.security.handshake import (
    HandshakeEndpoint,
    SessionConfirmation,
    SignedOffer,
    SignedResponse,
)
from app.security.key_derivation import (
    CommunicationDirection,
    DirectionalSessionKeys,
)
from app.security.pqc import PQCError

DEFAULT_TTL_SECONDS = 300.0
SESSION_ID_BYTES = 16

__all__ = [
    "DEFAULT_TTL_SECONDS",
    "InvalidSessionDirectionError",
    "SESSION_ID_BYTES",
    "SessionBusyError",
    "SessionClosedError",
    "SessionConfigurationError",
    "SessionError",
    "SessionExpiredError",
    "SessionFailedError",
    "SessionManager",
    "SessionMetadata",
    "SessionNotActiveError",
    "SessionPendingError",
    "SessionState",
    "SessionTransport",
    "UnknownSessionError",
]


class SessionError(PQCError):
    """Base class for session-manager errors."""


class SessionConfigurationError(SessionError, ValueError):
    """Invalid manager configuration or peer identifier."""


class UnknownSessionError(SessionError):
    """No session exists for the identifier."""


class SessionNotActiveError(SessionError):
    """The session is not ACTIVE, so key access is refused."""


class SessionPendingError(SessionNotActiveError):
    """The handshake has not completed mutual confirmation yet."""


class SessionExpiredError(SessionNotActiveError):
    """The session TTL elapsed."""


class SessionClosedError(SessionNotActiveError):
    """The session was closed locally."""


class SessionFailedError(SessionNotActiveError):
    """The handshake or confirmation failed."""


class SessionBusyError(SessionError):
    """Another handshake is in progress on this manager."""


class InvalidSessionDirectionError(SessionError, ValueError):
    """The requested communication direction is not supported."""


class SessionState(str, Enum):
    """Lifecycle states for an authenticated PQC session."""

    PENDING = "pending"
    ACTIVE = "active"
    EXPIRED = "expired"
    CLOSED = "closed"
    FAILED = "failed"


@dataclass(frozen=True)
class SessionMetadata:
    """Non-sensitive public session metadata.

    Times are values from the manager's clock (monotonic by default), not
    wall-clock timestamps.
    """

    session_id: str
    peer_id: str
    state: SessionState
    created_at: float
    activated_at: Optional[float]
    expires_at: Optional[float]
    is_initiator: bool
    link_id: Optional[str] = None

    @property
    def is_active(self) -> bool:
        return self.state is SessionState.ACTIVE

    @property
    def is_terminal(self) -> bool:
        return self.state in (
            SessionState.EXPIRED,
            SessionState.CLOSED,
            SessionState.FAILED,
        )

    def as_dict(self) -> Dict[str, object]:
        """Return a plain mapping with no secret material."""
        return {
            "session_id": self.session_id,
            "peer_id": self.peer_id,
            "state": self.state.value,
            "created_at": self.created_at,
            "activated_at": self.activated_at,
            "expires_at": self.expires_at,
            "is_initiator": self.is_initiator,
            "link_id": self.link_id,
        }


class SessionTransport(Protocol):
    """Narrow handshake transport used by :class:`SessionManager`.

    Implementations may use an in-memory router, a local channel, or a
    future network transport. This module does not provide one.
    """

    def request_handshake(
        self, peer_id: str, offer: SignedOffer
    ) -> SignedResponse:
        """Deliver an offer to the peer and return its signed response."""
        ...

    def deliver_confirmation(
        self, peer_id: str, confirmation: SessionConfirmation
    ) -> None:
        """Deliver the initiator's key confirmation to the peer."""
        ...


@dataclass
class _SessionRecord:
    session_id: str
    peer_id: str
    state: SessionState
    created_at: float
    activated_at: Optional[float]
    expires_at: Optional[float]
    is_initiator: bool
    link_id: Optional[str] = None
    keys: Optional[DirectionalSessionKeys] = None


def _coerce_direction(
    direction: Union[CommunicationDirection, str],
) -> CommunicationDirection:
    if isinstance(direction, CommunicationDirection):
        return direction
    if isinstance(direction, str):
        try:
            return CommunicationDirection(direction)
        except ValueError as exc:
            supported = ", ".join(
                item.value for item in CommunicationDirection
            )
            raise InvalidSessionDirectionError(
                f"Unsupported direction {direction!r}; supported: {supported}"
            ) from exc
    raise InvalidSessionDirectionError(
        "Direction must be a string or CommunicationDirection, "
        f"got {type(direction).__name__}"
    )


class SessionManager:
    """Lifecycle manager for authenticated directional-key sessions.

    One manager wraps one :class:`HandshakeEndpoint`. Handshake operations
    are serialized with a non-blocking lock: concurrent attempts to start
    a handshake raise :class:`SessionBusyError` rather than corrupting
    endpoint state. Registry operations are protected by a separate lock.

    :param endpoint: local authenticated-handshake endpoint.
    :param transport: narrow transport used to exchange handshake messages.
    :param ttl_seconds: positive session lifetime in clock seconds.
    :param clock: monotonic clock callable (injectable for tests).
    """

    def __init__(
        self,
        endpoint: HandshakeEndpoint,
        transport: SessionTransport,
        *,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not isinstance(endpoint, HandshakeEndpoint):
            raise SessionConfigurationError(
                "endpoint must be a HandshakeEndpoint"
            )
        if not callable(getattr(transport, "request_handshake", None)):
            raise SessionConfigurationError(
                "transport must implement request_handshake()"
            )
        if not callable(getattr(transport, "deliver_confirmation", None)):
            raise SessionConfigurationError(
                "transport must implement deliver_confirmation()"
            )
        if (
            isinstance(ttl_seconds, bool)
            or not isinstance(ttl_seconds, (int, float))
            or not math.isfinite(float(ttl_seconds))
            or float(ttl_seconds) <= 0
        ):
            raise SessionConfigurationError(
                "ttl_seconds must be a positive finite number"
            )
        if not callable(clock):
            raise SessionConfigurationError("clock must be callable")

        self._endpoint = endpoint
        self._transport = transport
        self._ttl = float(ttl_seconds)
        self._clock = clock

        self._lock = threading.RLock()
        self._handshake_lock = threading.Lock()
        self._sessions: Dict[str, _SessionRecord] = {}
        self._used_session_ids: set[str] = set()

    @property
    def local_identity(self) -> str:
        return self._endpoint.identity

    @property
    def ttl_seconds(self) -> float:
        return self._ttl

    def establish(
        self,
        peer_id: str,
        *,
        link_id: Optional[str] = None,
    ) -> SessionMetadata:
        """Run a fresh authenticated handshake and activate the session.

        ``link_id`` is bound into the signed handshake transcript and the
        derived keys; sessions for different links are cryptographically
        independent even when the endpoint pair is the same.
        """
        try:
            validate_identity(peer_id, "peer_id")
            if link_id is not None:
                validate_identity(link_id, "link_id")
        except AuthenticationError as exc:
            raise SessionConfigurationError(str(exc)) from exc
        if peer_id == self.local_identity:
            raise SessionConfigurationError(
                "peer_id must differ from the local identity"
            )
        if not self._handshake_lock.acquire(blocking=False):
            raise SessionBusyError("Another handshake is in progress")

        try:
            now = self._clock()
            session_id = self._create_record_locked(
                peer_id=peer_id,
                is_initiator=True,
                now=now,
                link_id=link_id,
            )
            try:
                offer = self._endpoint.create_offer(
                    session_id, peer_id, link_id=link_id
                )
                response = self._transport.request_handshake(peer_id, offer)
                pending = self._endpoint.finalize_handshake(response)
                confirmation = pending.confirmation

                with self._lock:
                    record = self._require_record_locked(session_id)
                    self._refresh_locked(record)
                    if record.state is not SessionState.PENDING:
                        raise self._inactive_error(record)

                self._transport.deliver_confirmation(peer_id, confirmation)
                authenticated = pending.activate()

                with self._lock:
                    record = self._require_record_locked(session_id)
                    self._refresh_locked(record)
                    if record.state is not SessionState.PENDING:
                        raise self._inactive_error(record)
                    activated_at = self._clock()
                    record.keys = authenticated.keys
                    record.state = SessionState.ACTIVE
                    record.activated_at = activated_at
                    record.expires_at = activated_at + self._ttl
                    return self._metadata_locked(record)
            except Exception:
                with self._lock:
                    record = self._sessions.get(session_id)
                    if (
                        record is not None
                        and record.state is SessionState.PENDING
                    ):
                        self._terminate_locked(
                            record, SessionState.FAILED
                        )
                self._endpoint.cancel_pending(session_id)
                raise
        finally:
            self._handshake_lock.release()

    def accept_offer(self, offer: SignedOffer) -> SignedResponse:
        """Process an incoming offer and return our signed response.

        The peer session remains PENDING until its confirmation is
        verified through :meth:`receive_confirmation`.
        """
        if not isinstance(offer, SignedOffer):
            raise SessionError("offer must be a SignedOffer")
        if not self._handshake_lock.acquire(blocking=False):
            raise SessionBusyError("Another handshake is in progress")

        session_id: Optional[str] = None
        try:
            response = self._endpoint.accept_offer(offer)
            session_id = offer.session_id
            initiator_id = offer.initiator_id
            link_id = offer.link_id
            now = self._clock()
            with self._lock:
                if session_id in self._sessions:
                    raise SessionError(
                        "Session identifier is already in use"
                    )
                self._record_locked(
                    session_id=session_id,
                    peer_id=initiator_id,
                    is_initiator=False,
                    now=now,
                    link_id=link_id,
                )
            return response
        except Exception:
            if session_id is not None:
                self._endpoint.cancel_pending(session_id)
            raise
        finally:
            self._handshake_lock.release()

    def receive_confirmation(
        self, confirmation: SessionConfirmation
    ) -> SessionMetadata:
        """Verify the initiator's confirmation and activate the session."""
        if not isinstance(confirmation, SessionConfirmation):
            raise SessionError(
                "confirmation must be a SessionConfirmation"
            )
        if not self._handshake_lock.acquire(blocking=False):
            raise SessionBusyError("Another handshake is in progress")

        session_id = confirmation.session_id
        try:
            with self._lock:
                record = self._require_record_locked(session_id)
                self._refresh_locked(record)
                if record.is_initiator:
                    raise SessionError(
                        "Initiator sessions do not receive confirmations"
                    )
                if record.state is not SessionState.PENDING:
                    self._endpoint.cancel_pending(session_id)
                    raise self._inactive_error(record)

            try:
                authenticated = self._endpoint.confirm_session(confirmation)
            except Exception:
                with self._lock:
                    record = self._sessions.get(session_id)
                    if (
                        record is not None
                        and record.state is SessionState.PENDING
                    ):
                        self._terminate_locked(
                            record, SessionState.FAILED
                        )
                raise

            with self._lock:
                record = self._require_record_locked(session_id)
                self._refresh_locked(record)
                if record.state is not SessionState.PENDING:
                    raise self._inactive_error(record)
                activated_at = self._clock()
                record.keys = authenticated.keys
                record.state = SessionState.ACTIVE
                record.activated_at = activated_at
                record.expires_at = activated_at + self._ttl
                return self._metadata_locked(record)
        finally:
            self._handshake_lock.release()

    def get_session(self, session_id: str) -> SessionMetadata:
        """Return public metadata for a known session."""
        expired = False
        with self._lock:
            record = self._require_record_locked(session_id)
            expired = self._refresh_locked(record)
            metadata = self._metadata_locked(record)
        if expired:
            self._cancel_pending_if_possible(session_id)
        return metadata

    def list_sessions(self) -> Tuple[SessionMetadata, ...]:
        """Return metadata for all sessions, ordered by creation."""
        expired_ids: List[str] = []
        with self._lock:
            for record in self._sessions.values():
                if self._refresh_locked(record):
                    expired_ids.append(record.session_id)
            metadata = tuple(
                self._metadata_locked(record)
                for record in sorted(
                    self._sessions.values(),
                    key=lambda item: (item.created_at, item.session_id),
                )
            )
        for session_id in expired_ids:
            self._cancel_pending_if_possible(session_id)
        return metadata

    def get_key(
        self,
        session_id: str,
        direction: Union[CommunicationDirection, str],
    ) -> bytes:
        """Return one directional 32-byte key for an ACTIVE session.

        The returned bytes are sensitive: callers must not log, persist,
        or return them through public APIs. P6 maps these global
        directions to local TX/RX roles using ``is_initiator`` metadata.
        """
        direction_value = _coerce_direction(direction)
        with self._lock:
            record = self._require_record_locked(session_id)
            self._refresh_locked(record)
            if record.state is not SessionState.ACTIVE or record.keys is None:
                raise self._inactive_error(record)
            keys = record.keys
            if direction_value is CommunicationDirection.INITIATOR_TO_RESPONDER:
                return keys.initiator_to_responder.reveal()
            return keys.responder_to_initiator.reveal()

    def rotate(self, session_id: str) -> SessionMetadata:
        """Establish a fresh session for the peer, then retire the old one."""
        with self._lock:
            record = self._require_record_locked(session_id)
            self._refresh_locked(record)
            if record.state is not SessionState.ACTIVE:
                raise self._inactive_error(record)
            peer_id = record.peer_id
            link_id = record.link_id

        new_metadata = self.establish(peer_id, link_id=link_id)
        self.close(session_id)
        return new_metadata

    def close(self, session_id: str) -> None:
        """Close a known session. Closing an already closed session is safe."""
        with self._lock:
            record = self._require_record_locked(session_id)
            if record.state is not SessionState.CLOSED:
                self._terminate_locked(record, SessionState.CLOSED)
        self._cancel_pending_if_possible(session_id)

    def expire_sessions(self) -> int:
        """Mark TTL-elapsed sessions EXPIRED and return how many changed."""
        now = self._clock()
        expired_ids: List[str] = []
        with self._lock:
            for record in self._sessions.values():
                if (
                    record.state in (
                        SessionState.PENDING,
                        SessionState.ACTIVE,
                    )
                    and record.expires_at is not None
                    and now >= record.expires_at
                ):
                    self._terminate_locked(record, SessionState.EXPIRED)
                    expired_ids.append(record.session_id)
        for session_id in expired_ids:
            self._cancel_pending_if_possible(session_id)
        return len(expired_ids)

    def _create_record_locked(
        self,
        peer_id: str,
        is_initiator: bool,
        now: float,
        link_id: Optional[str] = None,
    ) -> str:
        session_id = self._new_session_id_locked()
        self._record_locked(
            session_id=session_id,
            peer_id=peer_id,
            is_initiator=is_initiator,
            now=now,
            link_id=link_id,
        )
        return session_id

    def _record_locked(
        self,
        session_id: str,
        peer_id: str,
        is_initiator: bool,
        now: float,
        link_id: Optional[str] = None,
    ) -> None:
        self._used_session_ids.add(session_id)
        self._sessions[session_id] = _SessionRecord(
            session_id=session_id,
            peer_id=peer_id,
            state=SessionState.PENDING,
            created_at=now,
            activated_at=None,
            expires_at=now + self._ttl,
            is_initiator=is_initiator,
            link_id=link_id,
        )

    def _new_session_id_locked(self) -> str:
        for _ in range(32):
            session_id = secrets.token_hex(SESSION_ID_BYTES)
            if (
                session_id not in self._sessions
                and session_id not in self._used_session_ids
            ):
                return session_id
        raise SessionError(
            "Could not generate a unique session identifier"
        )

    def _require_record_locked(self, session_id: str) -> _SessionRecord:
        if not isinstance(session_id, str):
            raise UnknownSessionError("Session identifier must be a string")
        try:
            return self._sessions[session_id]
        except KeyError as exc:
            raise UnknownSessionError(
                f"Unknown session identifier {session_id!r}"
            ) from exc

    def _refresh_locked(self, record: _SessionRecord) -> bool:
        if (
            record.state in (SessionState.PENDING, SessionState.ACTIVE)
            and record.expires_at is not None
            and self._clock() >= record.expires_at
        ):
            self._terminate_locked(record, SessionState.EXPIRED)
            return True
        return False

    @staticmethod
    def _terminate_locked(
        record: _SessionRecord, state: SessionState
    ) -> None:
        record.state = state
        record.keys = None

    @staticmethod
    def _metadata_locked(record: _SessionRecord) -> SessionMetadata:
        return SessionMetadata(
            session_id=record.session_id,
            peer_id=record.peer_id,
            state=record.state,
            created_at=record.created_at,
            activated_at=record.activated_at,
            expires_at=record.expires_at,
            is_initiator=record.is_initiator,
            link_id=record.link_id,
        )

    @staticmethod
    def _inactive_error(record: _SessionRecord) -> SessionNotActiveError:
        errors = {
            SessionState.PENDING: SessionPendingError,
            SessionState.EXPIRED: SessionExpiredError,
            SessionState.CLOSED: SessionClosedError,
            SessionState.FAILED: SessionFailedError,
        }
        error_type = errors.get(record.state, SessionNotActiveError)
        return error_type(
            f"Session {record.session_id!r} is {record.state.value}, "
            "not active"
        )

    def _cancel_pending_if_possible(self, session_id: str) -> None:
        if self._handshake_lock.acquire(blocking=False):
            try:
                self._endpoint.cancel_pending(session_id)
            finally:
                self._handshake_lock.release()

    def __repr__(self) -> str:
        with self._lock:
            counts: Dict[str, int] = {}
            for record in self._sessions.values():
                key = record.state.value
                counts[key] = counts.get(key, 0) + 1
        return (
            "SessionManager("
            f"identity={self.local_identity!r}, "
            f"sessions={counts})"
        )
