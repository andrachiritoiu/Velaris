"""Reusable HKDF-SHA256 session key derivation for OrbitalShield.

Transforms the 32-byte ML-KEM-768 shared secret into 32-byte AES-256-GCM
session keys bound to an agreed session context and communication
direction:

    ML-KEM-768 -> SharedSecret -> HKDF-SHA256 -> SessionKey -> AES-256-GCM

Design properties:

* Genuine HKDF-SHA256 from the maintained ``cryptography`` library; a new
  ``HKDF`` object is created for every derivation.
* Explicit salt (32 bytes, normally SHA-256 of the agreed canonical
  transcript) and explicit application-specific ``info``.
* The context is serialized as canonical JSON (sorted keys, no
  whitespace, ASCII escapes) to avoid ambiguous concatenation.
* Globally agreed communication directions are used for domain
  separation, then mapped to local TX/RX roles.
* Derived keys are wrapped in :class:`SessionKey`, whose representation
  is redacted. Authorized internal consumers call ``reveal()``.

Out of scope: AES-256-GCM payload encryption, ML-DSA signatures,
authenticated handshakes, key confirmation, session management, QKD
policy, and transport. HKDF adds no entropy and does not authenticate
either endpoint.

Python cannot guarantee secure zeroization of immutable ``bytes``
copies; this module documents that limitation but does not solve it.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Mapping, Tuple, Union

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.security.pqc import MLKEM768_SHARED_SECRET_BYTES, PQCError, SharedSecret

APPLICATION_ID = "C3-ORBIT"
PROTOCOL_VERSION = "v1"
KEM_ALGORITHM = "ML-KEM-768"
KDF_ALGORITHM = "HKDF-SHA256"
ENCRYPTION_ALGORITHM = "AES-256-GCM"
KEY_PURPOSE_AES_256_GCM = "aes-256-gcm"
KEY_PURPOSE_HANDSHAKE_CONFIRMATION = "handshake-confirmation"

SHARED_SECRET_BYTES = MLKEM768_SHARED_SECRET_BYTES
SESSION_KEY_BYTES = 32

# The salt is a 32-byte SHA-256 digest of the agreed canonical session
# transcript. It is public, must be identical at both endpoints, and is
# not an AES-GCM nonce.
SALT_BYTES = 32

__all__ = [
    "APPLICATION_ID",
    "CommunicationDirection",
    "DerivationFailureError",
    "DirectionalSessionKeys",
    "ENCRYPTION_ALGORITHM",
    "InvalidSaltError",
    "InvalidSessionContextError",
    "InvalidSharedSecretError",
    "KDF_ALGORITHM",
    "KEM_ALGORITHM",
    "KEY_PURPOSE_AES_256_GCM",
    "KEY_PURPOSE_HANDSHAKE_CONFIRMATION",
    "KeyDerivationError",
    "PROTOCOL_VERSION",
    "SALT_BYTES",
    "SESSION_KEY_BYTES",
    "SHARED_SECRET_BYTES",
    "SessionContext",
    "SessionKey",
    "UnexpectedKeyLengthError",
    "UnsupportedDirectionError",
    "UnsupportedPurposeError",
    "build_domain_separation_label",
    "build_hkdf_info",
    "compute_transcript_salt",
    "derive_confirmation_key",
    "derive_directional_session_keys",
    "derive_session_key",
]


class KeyDerivationError(PQCError):
    """Base class for P4-04 key-derivation errors."""


class InvalidSharedSecretError(KeyDerivationError, ValueError):
    """Input keying material is not bytes or not 32 bytes long."""


class InvalidSaltError(KeyDerivationError, ValueError):
    """The HKDF salt violates the documented contract."""


class InvalidSessionContextError(KeyDerivationError, ValueError):
    """The session context is invalid or has missing identifiers."""


class UnsupportedDirectionError(KeyDerivationError, ValueError):
    """The requested communication direction is not supported."""


class UnsupportedPurposeError(KeyDerivationError, ValueError):
    """The requested key purpose is not supported by P4-04."""


class DerivationFailureError(KeyDerivationError):
    """The cryptographic library failed during HKDF derivation."""


class UnexpectedKeyLengthError(KeyDerivationError):
    """HKDF returned a key whose length is not 32 bytes."""


class CommunicationDirection(str, Enum):
    """Globally agreed communication directions for domain separation.

    These labels do not change meaning depending on which endpoint
    executes the derivation. Local TX/RX roles are mapped from them with
    :meth:`DirectionalSessionKeys.local_keys`.
    """

    INITIATOR_TO_RESPONDER = "initiator-to-responder"
    RESPONDER_TO_INITIATOR = "responder-to-initiator"


class SessionKey:
    """Opaque wrapper for a derived 32-byte session key.

    The representation never includes key bytes. Authorized internal
    consumers (for example P6's AES-256-GCM layer) call :meth:`reveal`.
    Equality is intentionally not implemented; use :meth:`matches` so the
    comparison is constant-time and the key is not exposed.
    """

    __slots__ = ("_value",)

    def __init__(self, value: bytes) -> None:
        if not isinstance(value, bytes):
            raise TypeError("SessionKey value must be bytes")
        self._value = value

    def __len__(self) -> int:
        return len(self._value)

    def reveal(self) -> bytes:
        """Return the raw key bytes for an authorized internal consumer."""
        return self._value

    def matches(self, other: "SessionKey") -> bool:
        """Compare two session keys in constant time without revealing them."""
        if not isinstance(other, SessionKey):
            raise TypeError("Can only compare SessionKey with SessionKey")
        return hmac.compare_digest(self._value, other._value)

    def __repr__(self) -> str:
        return f"SessionKey(<redacted>, {len(self._value)} bytes)"

    __str__ = __repr__


def _canonical_json(payload: Mapping[str, Any]) -> bytes:
    """Serialize a mapping deterministically as canonical ASCII JSON.

    Keys are sorted, separators contain no whitespace, and non-ASCII
    characters are escaped. This makes the encoding unambiguous and
    reproducible across endpoints and Python versions.
    """
    return json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("ascii")


@dataclass(frozen=True)
class SessionContext:
    """Agreed, deterministic session metadata bound into derived keys.

    Only the session and endpoint identifiers are caller-provided. The
    application, protocol, KEM, KDF, and encryption identifiers are fixed
    by this module so a caller cannot silently change the domain
    separation contract.
    """

    session_id: str
    initiator_id: str
    responder_id: str
    application_id: str = field(default=APPLICATION_ID, init=False)
    protocol_version: str = field(default=PROTOCOL_VERSION, init=False)
    kem_algorithm: str = field(default=KEM_ALGORITHM, init=False)
    kdf_algorithm: str = field(default=KDF_ALGORITHM, init=False)
    encryption_algorithm: str = field(default=ENCRYPTION_ALGORITHM, init=False)

    def __post_init__(self) -> None:
        for name in ("session_id", "initiator_id", "responder_id"):
            value = getattr(self, name)
            if not isinstance(value, str):
                raise InvalidSessionContextError(
                    f"{name} must be a string, got {type(value).__name__}"
                )
            if not value:
                raise InvalidSessionContextError(f"{name} must not be empty")
            if any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
                raise InvalidSessionContextError(
                    f"{name} must not contain control characters"
                )
        if self.initiator_id == self.responder_id:
            raise InvalidSessionContextError(
                "initiator_id and responder_id must be different"
            )

    def as_dict(self) -> Dict[str, str]:
        """Return the context as a deterministic, non-secret mapping."""
        return {
            "application_id": self.application_id,
            "protocol_version": self.protocol_version,
            "session_id": self.session_id,
            "initiator_id": self.initiator_id,
            "responder_id": self.responder_id,
            "kem_algorithm": self.kem_algorithm,
            "kdf_algorithm": self.kdf_algorithm,
            "encryption_algorithm": self.encryption_algorithm,
        }

    def serialize(self) -> bytes:
        """Return the canonical JSON byte representation of this context."""
        return _canonical_json(self.as_dict())


def build_domain_separation_label(
    purpose: str,
    direction: CommunicationDirection,
) -> str:
    """Build the documented domain-separation label for one purpose.

    Example: ``C3-ORBIT/v1/aes-256-gcm/initiator-to-responder``.
    """
    return (
        f"{APPLICATION_ID}/{PROTOCOL_VERSION}/{purpose}/{direction.value}"
    )


def build_hkdf_info(
    context: SessionContext,
    direction: CommunicationDirection,
    purpose: str = KEY_PURPOSE_AES_256_GCM,
) -> bytes:
    """Build the canonical HKDF ``info`` value for one derivation.

    The info payload is canonical JSON with these fields:

    * ``context``: the serialized session-context mapping
    * ``direction``: the globally agreed direction
    * ``label``: the documented domain-separation label
    * ``purpose``: the key purpose (only ``aes-256-gcm`` in P4-04)

    Future purposes must add a new label and must not reuse the AES key.
    """
    return _canonical_json(
        {
            "context": context.as_dict(),
            "direction": direction.value,
            "label": build_domain_separation_label(purpose, direction),
            "purpose": purpose,
        }
    )


def compute_transcript_salt(transcript: bytes) -> bytes:
    """Return ``SHA-256(transcript)`` as the 32-byte HKDF salt.

    The transcript is public, agreed session metadata. Both endpoints must
    hash the identical canonical transcript bytes.
    """
    if not isinstance(transcript, bytes):
        raise InvalidSaltError(
            f"Transcript must be bytes, got {type(transcript).__name__}"
        )
    if not transcript:
        raise InvalidSaltError("Transcript must not be empty")
    return hashlib.sha256(transcript).digest()


def _extract_shared_secret(
    shared_secret: Union[bytes, SharedSecret],
) -> bytes:
    if isinstance(shared_secret, SharedSecret):
        raw = shared_secret.reveal()
    elif isinstance(shared_secret, bytes):
        raw = shared_secret
    else:
        raise InvalidSharedSecretError(
            "Shared secret must be bytes or SharedSecret, "
            f"got {type(shared_secret).__name__}"
        )
    if len(raw) != SHARED_SECRET_BYTES:
        raise InvalidSharedSecretError(
            f"ML-KEM-768 shared secret must be {SHARED_SECRET_BYTES} bytes, "
            f"got {len(raw)}"
        )
    return raw


def _validate_salt(salt: bytes) -> None:
    if not isinstance(salt, bytes):
        raise InvalidSaltError(
            f"Salt must be bytes, got {type(salt).__name__}"
        )
    if len(salt) != SALT_BYTES:
        raise InvalidSaltError(
            f"Salt must be {SALT_BYTES} bytes, got {len(salt)}"
        )


def _validate_context(context: SessionContext) -> None:
    if not isinstance(context, SessionContext):
        raise InvalidSessionContextError(
            f"Context must be a SessionContext, got {type(context).__name__}"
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
            supported = ", ".join(item.value for item in CommunicationDirection)
            raise UnsupportedDirectionError(
                f"Unsupported communication direction {direction!r}; "
                f"supported: {supported}"
            ) from exc
    raise UnsupportedDirectionError(
        "Communication direction must be a string or CommunicationDirection, "
        f"got {type(direction).__name__}"
    )


def _validate_purpose(purpose: str) -> str:
    if not isinstance(purpose, str):
        raise UnsupportedPurposeError(
            f"Key purpose must be a string, got {type(purpose).__name__}"
        )
    if purpose != KEY_PURPOSE_AES_256_GCM:
        raise UnsupportedPurposeError(
            f"Unsupported key purpose {purpose!r}; P4-04 supports "
            f"{KEY_PURPOSE_AES_256_GCM!r} only"
        )
    return purpose


def _derive_key_bytes(ikm: bytes, salt: bytes, info: bytes) -> bytes:
    """Run one HKDF-SHA256 derivation and validate the output length."""
    try:
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=SESSION_KEY_BYTES,
            salt=salt,
            info=info,
        )
        key_bytes = hkdf.derive(ikm)
    except Exception as exc:  # noqa: BLE001
        raise DerivationFailureError(
            "HKDF-SHA256 key derivation failed"
        ) from exc

    if len(key_bytes) != SESSION_KEY_BYTES:
        raise UnexpectedKeyLengthError(
            "Derived key length mismatch: expected "
            f"{SESSION_KEY_BYTES}, observed {len(key_bytes)}"
        )
    return key_bytes


def derive_session_key(
    shared_secret: Union[bytes, SharedSecret],
    salt: bytes,
    context: SessionContext,
    direction: Union[CommunicationDirection, str],
    purpose: str = KEY_PURPOSE_AES_256_GCM,
) -> SessionKey:
    """Derive one 32-byte AES-256-GCM session key with HKDF-SHA256.

    :param shared_secret: 32-byte ML-KEM-768 secret, either raw bytes or
        the provider's :class:`SharedSecret` wrapper.
    :param salt: explicit 32-byte salt, identical at both endpoints.
    :param context: agreed :class:`SessionContext`.
    :param direction: globally agreed communication direction.
    :param purpose: key purpose; only ``aes-256-gcm`` is supported.
    :returns: a wrapped 32-byte :class:`SessionKey`.
    """
    ikm = _extract_shared_secret(shared_secret)
    _validate_salt(salt)
    _validate_context(context)
    direction_value = _coerce_direction(direction)
    purpose_value = _validate_purpose(purpose)

    info = build_hkdf_info(context, direction_value, purpose_value)
    return SessionKey(_derive_key_bytes(ikm, salt, info))


def derive_confirmation_key(
    shared_secret: Union[bytes, SharedSecret],
    salt: bytes,
    context: SessionContext,
    direction: Union[CommunicationDirection, str],
) -> SessionKey:
    """Derive a 32-byte HMAC key for one handshake-confirmation direction.

    Confirmation keys use the ``handshake-confirmation`` purpose label,
    not ``aes-256-gcm``; they must never be reused as AES keys. The same
    salt (transcript hash) and context bind confirmation to the session.
    """
    ikm = _extract_shared_secret(shared_secret)
    _validate_salt(salt)
    _validate_context(context)
    direction_value = _coerce_direction(direction)

    info = build_hkdf_info(
        context,
        direction_value,
        KEY_PURPOSE_HANDSHAKE_CONFIRMATION,
    )
    return SessionKey(_derive_key_bytes(ikm, salt, info))


@dataclass(frozen=True)
class DirectionalSessionKeys:
    """Both direction-specific keys derived for one session.

    ``initiator_to_responder`` is the key the initiator uses to send and
    the responder uses to receive; ``responder_to_initiator`` is the
    opposite. Use :meth:`local_keys` rather than assuming a local order.
    """

    initiator_to_responder: SessionKey = field(repr=False)
    responder_to_initiator: SessionKey = field(repr=False)

    def local_keys(self, *, is_initiator: bool) -> Tuple[SessionKey, SessionKey]:
        """Return ``(tx_key, rx_key)`` for the local endpoint role."""
        if not isinstance(is_initiator, bool):
            raise TypeError("is_initiator must be a bool")
        if is_initiator:
            return self.initiator_to_responder, self.responder_to_initiator
        return self.responder_to_initiator, self.initiator_to_responder

    def __repr__(self) -> str:
        return (
            "DirectionalSessionKeys("
            "initiator_to_responder=<redacted>, "
            "responder_to_initiator=<redacted>)"
        )


def derive_directional_session_keys(
    shared_secret: Union[bytes, SharedSecret],
    salt: bytes,
    context: SessionContext,
    purpose: str = KEY_PURPOSE_AES_256_GCM,
) -> DirectionalSessionKeys:
    """Derive both direction-specific 32-byte session keys.

    A distinct HKDF ``info`` value is used for each direction; the shared
    secret, salt, and context are identical. Both endpoints compute the
    same pair and map it to local TX/RX roles with
    :meth:`DirectionalSessionKeys.local_keys`.
    """
    return DirectionalSessionKeys(
        initiator_to_responder=derive_session_key(
            shared_secret,
            salt,
            context,
            CommunicationDirection.INITIATOR_TO_RESPONDER,
            purpose,
        ),
        responder_to_initiator=derive_session_key(
            shared_secret,
            salt,
            context,
            CommunicationDirection.RESPONDER_TO_INITIATOR,
            purpose,
        ),
    )
