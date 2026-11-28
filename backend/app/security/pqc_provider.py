"""P5 ``KeyProvider`` integration for authenticated PQC sessions (P4-08).

Implements the existing shared contract in ``security/key_provider.py``:

* ``source`` is always :attr:`KeySource.PQC`.
* ``get_key(link_id, requester_id)`` runs a fresh authenticated ML-KEM /
  ML-DSA / HKDF handshake through :class:`SessionManager` and returns the
  initiator-to-responder key as P5 ``KeyMaterial``.
* ``get_key_by_id(link_id, key_id, requester_id, handshake)`` lets the
  designated peer retrieve the same initiator-to-responder key once.
* ``is_available`` is advisory, as required by the contract.

P4 extensions (not part of the P5 protocol) expose both directional keys,
safe session metadata, rotation, and invalidation. P5's ``KeyMaterial``
is single-key, so directional access needs this explicit extension.

Every session is bound to its ``link_id`` inside the signed handshake
transcript and HKDF salt. A session established for one link cannot be
retrieved through another link, including a link with the same endpoints
in reverse order. Links that share an endpoint pair therefore receive
independent sessions and keys.

One provider instance is endpoint-local: ``requester_id`` must equal the
local endpoint. P5 should instantiate one provider per endpoint, each with
its own :class:`SessionManager` and handshake transport. Raw keys are
never cached here; they are read from the session manager only when a
``KeyMaterial`` is constructed. No QKD policy, fallback selection, or
transport is implemented by this module.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Dict, Iterable, Mapping, Optional, Tuple, Union

from app.security.authentication import AuthenticationError, validate_identity
from app.security.key_derivation import CommunicationDirection
from app.security.session import (
    SessionError,
    SessionManager,
    SessionMetadata,
    SessionNotActiveError,
    UnknownSessionError,
)
from security.key_provider import (
    KeyMaterial,
    KeyNotFound,
    KeySource,
    KeyUnavailable,
)

I2R = CommunicationDirection.INITIATOR_TO_RESPONDER
R2I = CommunicationDirection.RESPONDER_TO_INITIATOR

__all__ = [
    "DirectionalKeyMaterial",
    "PQCKeyEvent",
    "PQCKeyProvider",
    "PQCLink",
]


@dataclass(frozen=True)
class PQCLink:
    """Endpoint pair for one PQC key link."""

    link_id: str
    endpoint_a: str
    endpoint_b: str

    def __post_init__(self) -> None:
        for name in ("link_id", "endpoint_a", "endpoint_b"):
            value = getattr(self, name)
            try:
                validate_identity(value, name)
            except AuthenticationError as exc:
                raise ValueError(str(exc)) from exc
        if self.endpoint_a == self.endpoint_b:
            raise ValueError("link endpoints must be different")

    def endpoints(self) -> Tuple[str, str]:
        return self.endpoint_a, self.endpoint_b

    def peer_of(self, endpoint_id: str) -> str:
        """Return the other endpoint of this link."""
        if endpoint_id == self.endpoint_a:
            return self.endpoint_b
        if endpoint_id == self.endpoint_b:
            return self.endpoint_a
        raise ValueError("endpoint is not part of this link")


@dataclass(frozen=True)
class DirectionalKeyMaterial:
    """P4 extension: one directional key plus its P5-compatible material."""

    direction: CommunicationDirection
    material: KeyMaterial

    def __repr__(self) -> str:
        return (
            "DirectionalKeyMaterial("
            f"direction={self.direction.value!r}, "
            f"key_id={self.material.key_id!r})"
        )


@dataclass(frozen=True)
class PQCKeyEvent:
    """Non-sensitive provider event for fallback/recovery evidence.

    Contains only event type, link/session identifiers, key source, a
    monotonic timestamp, and the operation duration. Never key material.
    """

    event: str
    link_id: str
    session_id: str
    source: str
    occurred_at: float
    duration_seconds: float

    def as_dict(self) -> Dict[str, object]:
        return {
            "event": self.event,
            "link_id": self.link_id,
            "session_id": self.session_id,
            "source": self.source,
            "occurred_at": self.occurred_at,
            "duration_seconds": self.duration_seconds,
        }

    def __repr__(self) -> str:
        return (
            "PQCKeyEvent("
            f"event={self.event!r}, "
            f"link_id={self.link_id!r}, "
            f"session_id={self.session_id!r}, "
            f"source={self.source!r}, "
            f"duration_seconds={self.duration_seconds:.6f})"
        )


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
            raise ValueError(
                f"Unsupported direction {direction!r}; supported: {supported}"
            ) from exc
    raise ValueError(
        "Direction must be a string or CommunicationDirection, "
        f"got {type(direction).__name__}"
    )


class PQCKeyProvider:
    """Endpoint-local P5 ``KeyProvider`` backed by authenticated PQC sessions.

    :param endpoint_id: local endpoint identity (must match the manager).
    :param session_manager: local :class:`SessionManager`.
    :param links: iterable or mapping of :class:`PQCLink` configurations.
    """

    def __init__(
        self,
        endpoint_id: str,
        session_manager: SessionManager,
        links: Union[Iterable[PQCLink], Mapping[str, PQCLink]],
    ) -> None:
        try:
            validate_identity(endpoint_id, "endpoint_id")
        except AuthenticationError as exc:
            raise ValueError(str(exc)) from exc
        if not isinstance(session_manager, SessionManager):
            raise TypeError("session_manager must be a SessionManager")
        if session_manager.local_identity != endpoint_id:
            raise ValueError(
                "endpoint_id must match session_manager.local_identity"
            )

        values = links.values() if isinstance(links, Mapping) else links
        link_map: Dict[str, PQCLink] = {}
        for link in values:
            if not isinstance(link, PQCLink):
                raise TypeError("links must contain PQCLink values")
            if link.link_id in link_map:
                raise ValueError("duplicate link_id")
            link_map[link.link_id] = link

        self._endpoint_id = endpoint_id
        self._manager = session_manager
        self._links = link_map
        self._delivered: set[Tuple[str, str, str, str]] = set()
        self._events: list[PQCKeyEvent] = []
        self._lock = threading.RLock()

    @property
    def source(self) -> KeySource:
        return KeySource.PQC

    def is_available(self, link_id: str) -> bool:
        """Advisory: true when the link exists and includes this endpoint."""
        link = self._links.get(link_id)
        return link is not None and self._endpoint_id in link.endpoints()

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        """Establish a fresh authenticated session and issue one key."""
        link = self._require_link(link_id)
        self._require_local_requester(link, requester_id)
        peer_id = link.peer_of(self._endpoint_id)
        started = time.monotonic()

        try:
            metadata = self._manager.establish(
                peer_id, link_id=link.link_id
            )
        except Exception:
            raise KeyUnavailable("PQC key establishment unavailable") from None

        if metadata.link_id != link.link_id:
            self._safe_close(metadata.session_id)
            raise KeyUnavailable("PQC session link binding failed")

        direction = I2R
        try:
            key = self._manager.get_key(metadata.session_id, direction)
            material = self._make_material(link, metadata, key)
        except Exception:
            self._safe_close(metadata.session_id)
            raise KeyUnavailable("PQC key retrieval failed") from None

        with self._lock:
            delivery = self._delivery_key(
                link.link_id, metadata.session_id, requester_id, direction
            )
            if delivery in self._delivered:
                self._safe_close(metadata.session_id)
                raise KeyNotFound("key not found")
            self._delivered.add(delivery)
            self._record_event_locked(
                "key_issued", link.link_id, metadata.session_id, started
            )
        return material

    def events(self) -> Tuple[PQCKeyEvent, ...]:
        """Return non-sensitive provider events (no keys or secrets)."""
        with self._lock:
            return tuple(self._events)

    def get_key_by_id(
        self,
        link_id: str,
        key_id: str,
        requester_id: str,
        handshake: Optional[bytes] = None,
    ) -> KeyMaterial:
        """Peer side: retrieve the initiator's key once.

        ``handshake`` is accepted for P5 compatibility. The in-process
        handshake transport has already completed the exchange, so no
        public handshake bytes are required here.
        """
        link = self._require_link(link_id)
        self._require_local_requester(link, requester_id)
        return self._issue_existing(
            link, key_id, requester_id, I2R, require_responder=True
        )

    def get_directional_key(
        self,
        link_id: str,
        key_id: str,
        requester_id: str,
        direction: Union[CommunicationDirection, str],
    ) -> DirectionalKeyMaterial:
        """P4 extension: retrieve one directional key once for a participant."""
        link = self._require_link(link_id)
        self._require_local_requester(link, requester_id)
        direction_value = _coerce_direction(direction)
        material = self._issue_existing(
            link,
            key_id,
            requester_id,
            direction_value,
            require_responder=False,
        )
        return DirectionalKeyMaterial(direction_value, material)

    def get_session_metadata(
        self, link_id: str, key_id: str, requester_id: str
    ) -> SessionMetadata:
        """Return safe session metadata for a link participant."""
        link = self._require_link(link_id)
        self._require_local_requester(link, requester_id)
        return self._session_for_link(link, key_id)

    def rotate_session(
        self, link_id: str, key_id: str, requester_id: str
    ) -> SessionMetadata:
        """P4 extension: rekey through a fresh handshake and retire the old session."""
        link = self._require_link(link_id)
        self._require_local_requester(link, requester_id)
        self._session_for_link(link, key_id)
        try:
            rotated = self._manager.rotate(key_id)
        except (UnknownSessionError, SessionNotActiveError):
            raise KeyNotFound("key not found") from None
        except Exception:
            raise KeyUnavailable("PQC session rotation failed") from None
        if rotated.link_id != link.link_id:
            self._safe_close(rotated.session_id)
            raise KeyUnavailable("PQC session link binding failed")
        return rotated

    def invalidate_session(
        self, link_id: str, key_id: str, requester_id: str
    ) -> None:
        """P4 extension: close a session so its keys can no longer be read."""
        link = self._require_link(link_id)
        self._require_local_requester(link, requester_id)
        self._session_for_link(link, key_id)
        try:
            self._manager.close(key_id)
        except UnknownSessionError:
            raise KeyNotFound("key not found") from None
        except Exception:
            raise KeyUnavailable("PQC session invalidation failed") from None

    def provider_metadata(self) -> Dict[str, object]:
        """Public, non-sensitive provider metadata safe for logs/APIs."""
        return {
            "source": self.source.value,
            "endpoint_id": self._endpoint_id,
            "ttl_seconds": self._manager.ttl_seconds,
            "links": sorted(self._links),
        }

    def _issue_existing(
        self,
        link: PQCLink,
        key_id: str,
        requester_id: str,
        direction: CommunicationDirection,
        *,
        require_responder: bool,
    ) -> KeyMaterial:
        if not isinstance(key_id, str) or not key_id:
            raise KeyNotFound("key not found")
        started = time.monotonic()
        with self._lock:
            delivery = self._delivery_key(
                link.link_id, key_id, requester_id, direction
            )
            if delivery in self._delivered:
                raise KeyNotFound("key not found")

            metadata = self._session_for_link(link, key_id)
            if require_responder and metadata.is_initiator:
                raise KeyNotFound("key not found")

            try:
                key = self._manager.get_key(key_id, direction)
                material = self._make_material(link, metadata, key)
            except SessionNotActiveError:
                raise KeyNotFound("key not found") from None
            except SessionError:
                raise KeyNotFound("key not found") from None
            except Exception:
                raise KeyUnavailable("PQC key retrieval failed") from None

            self._delivered.add(delivery)
            self._record_event_locked(
                "key_fetched", link.link_id, key_id, started
            )
            return material

    def _session_for_link(
        self, link: PQCLink, key_id: str
    ) -> SessionMetadata:
        try:
            metadata = self._manager.get_session(key_id)
        except UnknownSessionError:
            raise KeyNotFound("key not found") from None
        except Exception:
            raise KeyUnavailable("PQC session metadata unavailable") from None
        if metadata.link_id != link.link_id:
            raise KeyNotFound("key not found")
        if metadata.peer_id != link.peer_of(self._endpoint_id):
            raise KeyNotFound("key not found")
        return metadata

    def _make_material(
        self, link: PQCLink, metadata: SessionMetadata, key: bytes
    ) -> KeyMaterial:
        if metadata.expires_at is None:
            raise KeyUnavailable("PQC session has no expiry")
        return KeyMaterial(
            key_id=metadata.session_id,
            source=KeySource.PQC,
            link_id=link.link_id,
            created_at=metadata.created_at,
            expires_at=metadata.expires_at,
            handshake=None,
            key=key,
        )

    @staticmethod
    def _delivery_key(
        link_id: str,
        key_id: str,
        requester_id: str,
        direction: CommunicationDirection,
    ) -> Tuple[str, str, str, str]:
        return link_id, key_id, requester_id, direction.value

    def _require_link(self, link_id: str) -> PQCLink:
        if not isinstance(link_id, str):
            raise KeyUnavailable("unknown link")
        link = self._links.get(link_id)
        if link is None or self._endpoint_id not in link.endpoints():
            raise KeyUnavailable("unknown link")
        return link

    def _require_local_requester(
        self, link: PQCLink, requester_id: str
    ) -> None:
        if (
            not isinstance(requester_id, str)
            or requester_id != self._endpoint_id
            or requester_id not in link.endpoints()
        ):
            raise KeyNotFound("key not found")

    def _record_event_locked(
        self,
        event: str,
        link_id: str,
        session_id: str,
        started: float,
    ) -> None:
        self._events.append(
            PQCKeyEvent(
                event=event,
                link_id=link_id,
                session_id=session_id,
                source=self.source.value,
                occurred_at=started,
                duration_seconds=max(0.0, time.monotonic() - started),
            )
        )

    def _safe_close(self, session_id: str) -> None:
        try:
            self._manager.close(session_id)
        except Exception:
            pass

    def __repr__(self) -> str:
        return (
            "PQCKeyProvider("
            f"endpoint_id={self._endpoint_id!r}, "
            f"source={self.source.value!r}, "
            f"links={sorted(self._links)})"
        )
