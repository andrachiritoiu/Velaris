"""Endpoint-local TX/RX key adapter for P6 secure communication (P4-09).

P6 is **not present** in this repository snapshot, so this module provides
only the authorized local key-access boundary that P6 will consume. It
does not implement AES-256-GCM, nonce management, AAD, anti-replay, or
transport; those remain P6-owned.

The adapter maps a session's globally agreed directions to local TX/RX
roles using ``SessionMetadata.is_initiator``:

    initiator: TX = initiator-to-responder, RX = responder-to-initiator
    responder: TX = responder-to-initiator, RX = initiator-to-responder

Keys are read from an ACTIVE :class:`SessionManager` session at call time;
nothing is cached. Expired, closed, pending, failed, unknown, or otherwise
inactive sessions are rejected by the session manager. Raw key bytes are
returned only to the local caller and must never be sent over a network
API, logged, or persisted.
"""

from __future__ import annotations

from typing import Tuple

from app.security.key_derivation import CommunicationDirection
from app.security.session import (
    SessionManager,
    SessionMetadata,
)

I2R = CommunicationDirection.INITIATOR_TO_RESPONDER
R2I = CommunicationDirection.RESPONDER_TO_INITIATOR

__all__ = [
    "CommunicationKeyAdapter",
    "SessionCommunicationKeys",
]


class SessionCommunicationKeys:
    """Local TX/RX key access for one authenticated session.

    The object stores only the session ID and local role, never key bytes.
    Each access revalidates session state. Representations expose no keys.
    """

    __slots__ = ("_manager", "_session_id", "_is_initiator")

    def __init__(
        self,
        session_manager: SessionManager,
        session_id: str,
        is_initiator: bool,
    ) -> None:
        if not isinstance(session_manager, SessionManager):
            raise TypeError("session_manager must be a SessionManager")
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("session_id must be a non-empty string")
        if not isinstance(is_initiator, bool):
            raise TypeError("is_initiator must be a bool")
        self._manager = session_manager
        self._session_id = session_id
        self._is_initiator = is_initiator

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def is_initiator(self) -> bool:
        return self._is_initiator

    @property
    def metadata(self) -> SessionMetadata:
        """Safe, non-sensitive session metadata."""
        return self._manager.get_session(self._session_id)

    @property
    def peer_id(self) -> str:
        return self.metadata.peer_id

    def tx_key(self) -> bytes:
        """Return the local transmit key, only for an ACTIVE session."""
        direction = I2R if self._is_initiator else R2I
        return self._manager.get_key(self._session_id, direction)

    def rx_key(self) -> bytes:
        """Return the local receive key, only for an ACTIVE session."""
        direction = R2I if self._is_initiator else I2R
        return self._manager.get_key(self._session_id, direction)

    def local_keys(self) -> Tuple[bytes, bytes]:
        """Return ``(tx_key, rx_key)`` for the local endpoint.

        Raw key bytes stay local; never log, serialize, or transmit them.
        """
        return self.tx_key(), self.rx_key()

    def __repr__(self) -> str:
        return (
            "SessionCommunicationKeys("
            f"session_id={self._session_id!r}, "
            f"is_initiator={self._is_initiator}, "
            "keys=<redacted>)"
        )


class CommunicationKeyAdapter:
    """Factory for endpoint-local TX/RX key views over a session manager."""

    def __init__(self, session_manager: SessionManager) -> None:
        if not isinstance(session_manager, SessionManager):
            raise TypeError("session_manager must be a SessionManager")
        self._manager = session_manager

    @property
    def local_identity(self) -> str:
        return self._manager.local_identity

    def for_session(self, session_id: str) -> SessionCommunicationKeys:
        """Return a key view for a known session.

        Unknown sessions raise ``UnknownSessionError``. The view itself
        stores no keys; key access revalidates state on every call.
        """
        metadata = self._manager.get_session(session_id)
        return SessionCommunicationKeys(
            self._manager, session_id, metadata.is_initiator
        )

    def tx_key(self, session_id: str) -> bytes:
        return self.for_session(session_id).tx_key()

    def rx_key(self, session_id: str) -> bytes:
        return self.for_session(session_id).rx_key()

    def __repr__(self) -> str:
        return (
            "CommunicationKeyAdapter("
            f"local_identity={self.local_identity!r}, "
            "keys=<redacted>)"
        )
