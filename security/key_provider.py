"""Key provider contract shared by P4 (PQC), P5 (QKD/KMS) and P6 (AES-GCM).

Every key source (emulated QKD, ML-KEM based PQC) implements ``KeyProvider``.
The initiator endpoint calls ``get_key``; the designated peer endpoint
retrieves the same key with ``get_key_by_id`` (ETSI GS QKD 014 style). Key IDs
and the optional public ``handshake`` (e.g. an ML-KEM ciphertext) may travel in
clear; key bytes never do.

Secret key bytes are never part of repr/str/model_dump/JSON/validation errors
and cannot be pickled or copied. Use ``KeyMaterial.metadata()`` whenever
something has to be shown, logged or sent to the UI/API.
Do not build ``KeyMaterial`` with ``model_construct`` (it skips validation).
"""

from __future__ import annotations

import hmac
import math
from enum import Enum
from typing import Any, NoReturn, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

KEY_SIZE_BYTES = 32  # 256-bit keys, sized for AES-256-GCM


class KeySource(str, Enum):
    """Origin of the key material."""

    QKD = "QKD"  # emulated quantum key distribution (not real QKD hardware)
    PQC = "PQC"  # post-quantum key establishment (ML-KEM-768 + HKDF, owned by P4)


class KeyManagementError(Exception):
    """Base class for key management errors. Messages never contain key bytes."""


class InvalidKeyMaterial(KeyManagementError):
    """KeyMaterial was built with a malformed key or lifetime."""


class KeyUnavailable(KeyManagementError):
    """The source cannot deliver keys on this link (offline, unknown link)."""


class KeyExhausted(KeyManagementError):
    """The source is up but has no unused key left for this link."""


class KeyNotFound(KeyManagementError):
    """Unknown, expired, already used, wrong link or wrong requester.

    Deliberately does not say which, so key IDs cannot be probed.
    """


class PolicyViolation(KeyManagementError):
    """The requested key source is not allowed by the security policy."""


class DowngradeBlocked(PolicyViolation):
    """A switch to a weaker or unauthorized key source was refused."""


class KeyMetadata(BaseModel):
    """Public, non-secret description of a key. Safe for logs, API and UI."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    key_id: str
    source: KeySource
    link_id: str
    size_bytes: int
    created_at: float
    expires_at: float | None = None
    handshake: bytes | None = None


class KeyMaterial(BaseModel):
    """A secret key plus its metadata. One-time use: never copy or cache it."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False, hide_input_in_errors=True)

    key_id: str
    source: KeySource
    link_id: str
    created_at: float
    expires_at: float | None = None
    # Public data the peer needs to derive the same key (e.g. ML-KEM ciphertext).
    handshake: bytes | None = None
    # repr=False hides the bytes from repr/str; exclude=True drops them from
    # model_dump()/model_dump_json() so they cannot leak through an API.
    key: bytes = Field(repr=False, exclude=True)

    @model_validator(mode="before")
    @classmethod
    def _check_secret_fields(cls, data: Any) -> Any:
        # Runs before pydantic: raising a non-pydantic error here means the raw
        # input (key included) is never attached to a ValidationError.
        if not isinstance(data, dict):
            raise InvalidKeyMaterial("KeyMaterial must be built from keyword arguments")
        key = data.get("key")
        if type(key) is not bytes:
            raise InvalidKeyMaterial("key must be bytes")
        if len(key) != KEY_SIZE_BYTES:
            raise InvalidKeyMaterial(f"key must be {KEY_SIZE_BYTES} bytes, got {len(key)}")
        created, expires = data.get("created_at"), data.get("expires_at")
        if expires is not None:
            if not isinstance(expires, (int, float)) or not math.isfinite(expires):
                raise InvalidKeyMaterial("expires_at must be a finite number")
            if isinstance(created, (int, float)) and expires <= created:
                raise InvalidKeyMaterial("expires_at must be after created_at")
        return data

    def metadata(self) -> KeyMetadata:
        return KeyMetadata(
            key_id=self.key_id,
            source=self.source,
            link_id=self.link_id,
            size_bytes=len(self.key),
            created_at=self.created_at,
            expires_at=self.expires_at,
            handshake=self.handshake,
        )

    def is_expired(self, now: float) -> bool:
        return self.expires_at is not None and now >= self.expires_at

    # Constant-time equality; hash never depends on the secret.
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, KeyMaterial):
            return NotImplemented
        same_meta = self.metadata() == other.metadata()
        return hmac.compare_digest(self.key, other.key) and same_meta

    def __hash__(self) -> int:
        return hash((self.key_id, self.link_id, self.source))

    # One-time keys must not be duplicated into caches, queues or pickles.
    def __reduce__(self) -> NoReturn:
        raise TypeError("KeyMaterial cannot be pickled")

    def __copy__(self) -> NoReturn:
        raise TypeError("KeyMaterial cannot be copied")

    def __deepcopy__(self, memo: dict[int, Any] | None = None) -> NoReturn:
        raise TypeError("KeyMaterial cannot be copied")


@runtime_checkable
class KeyProvider(Protocol):
    """Contract every key source implements.

    - A key is bound at ``get_key`` time to (link_id, initiator, peer); the peer
      is the other endpoint of the link.
    - ``get_key`` and ``get_key_by_id`` each deliver a given key at most once.
    - Any mismatch (unknown/used/expired key, wrong link, wrong requester)
      raises ``KeyNotFound`` without saying which.
    - ``is_available`` is advisory; ``get_key`` must still raise on failure.
    - Errors are raised, never ``None`` returned; messages hold no key bytes.
    - In the lab, endpoint IDs are trusted identifiers (no real endpoint
      authentication); P4's authentication layer is responsible for that.
    """

    @property
    def source(self) -> KeySource: ...

    def is_available(self, link_id: str) -> bool:
        """True if a new key can probably be delivered on ``link_id`` now."""
        ...

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        """Initiator side: deliver a fresh key for ``requester_id``'s peer."""
        ...

    def get_key_by_id(
        self,
        link_id: str,
        key_id: str,
        requester_id: str,
        handshake: bytes | None = None,
    ) -> KeyMaterial:
        """Peer side: deliver the initiator's key once, only to the designated peer."""
        ...
