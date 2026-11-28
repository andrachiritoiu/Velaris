"""Endpoint key establishment, authenticated frames, and receiver freshness."""

from __future__ import annotations

import hmac
import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM768PrivateKey, MLKEM768PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


DATA_CIPHER = "AES-256-GCM"
KEY_DERIVATION = "HKDF-SHA-256"
QKD_ESTABLISHMENT = "QKD emulator provisioned key"
QKD_AUTHENTICATION = "Lab KMS peer provisioning and mutual HMAC-SHA-256 confirmation"
PQC_ESTABLISHMENT = "ML-KEM-768"
PQC_AUTHENTICATION = "Pinned ML-DSA-65 identities and mutual HMAC-SHA-256 confirmation"

_PROTOCOL = "orbitalshield-lab/v1"
_MAX_SEQUENCE = (1 << 32) - 1
_REPLAY_WINDOW = 64
_REPLAY_MASK = (1 << _REPLAY_WINDOW) - 1


class PeerAuthenticationError(Exception):
    """The endpoint could not confirm its peer or the negotiated key."""


class ReplayRejected(Exception):
    """An authenticated sequence was delivered previously or is too old."""


class SequenceExhausted(Exception):
    """Rekey before sending additional frames under this traffic key."""


def context_bytes(*fields: str | int | None) -> bytes:
    return json.dumps((_PROTOCOL, *fields), separators=(",", ":")).encode("ascii")


def frame_header(route_id: str, probe_id: str, session_id: str | None, sequence: int) -> bytes:
    return context_bytes("frame", route_id, probe_id, session_id, sequence)


def _derive(secret: bytes, context: bytes, label: bytes) -> bytes:
    return HKDF(hashes.SHA256(), 32, None, label + b"\0" + context).derive(secret)


class PqcKeyExchange:
    """Lab identities have public keys provisioned independently of the exchange."""

    def __init__(self, peer_ids: Iterable[str]) -> None:
        self._identities = {peer_id: MLDSA65PrivateKey.generate() for peer_id in peer_ids}
        self._trusted = {peer_id: identity.public_key() for peer_id, identity in self._identities.items()}

    def establish(self, sender: str, receiver: str, context: bytes) -> Traffic:
        kem_private = MLKEM768PrivateKey.generate()
        kem_public = kem_private.public_key().public_bytes_raw()

        # The sender verifies the receiver's signed ephemeral public key.
        offer = context + b"\0kem-offer\0" + kem_public
        signature = self._identities[receiver].sign(offer)
        self._trusted[receiver].verify(signature, offer)
        sender_secret, encapsulated = MLKEM768PublicKey.from_public_bytes(kem_public).encapsulate()

        # The receiver verifies who encapsulated the response and its context.
        response = offer + b"\0kem-response\0" + encapsulated
        signature = self._identities[sender].sign(response)
        self._trusted[sender].verify(signature, response)
        receiver_secret = kem_private.decapsulate(encapsulated)
        return Traffic.from_secrets(sender_secret, receiver_secret, response)


class PqcTrafficProvider(Protocol):
    def establish(self, sender: str, receiver: str, context: bytes) -> Traffic:
        """Return a traffic session after authenticating both lab endpoints."""
        ...


class Sender:
    def __init__(self, key: bytes) -> None:
        self._cipher = AESGCM(key)
        self._sequence = 0

    def seal(self, payload: bytes, *, route_id: str, probe_id: str, session_id: str) -> tuple[int, bytes]:
        if self._sequence == _MAX_SEQUENCE:
            raise SequenceExhausted("Traffic sequence exhausted. Establish a fresh session.")
        self._sequence += 1
        aad = frame_header(route_id, probe_id, session_id, self._sequence)
        return self._sequence, self._cipher.encrypt(self._sequence.to_bytes(12, "big"), payload, aad)


class Receiver:
    def __init__(self, key: bytes) -> None:
        self._cipher = AESGCM(key)
        self._highest = 0
        self._seen = 0

    def accept(self, sequence: int, body: bytes, aad: bytes) -> bytes:
        if not 1 <= sequence <= _MAX_SEQUENCE:
            raise ValueError("Invalid traffic sequence")
        payload = self._cipher.decrypt(sequence.to_bytes(12, "big"), body, aad)
        # The engine holds its lock across authentication and the replay update.
        if sequence > self._highest:
            shift = min(sequence - self._highest, _REPLAY_WINDOW)
            self._seen = ((self._seen << shift) | 1) & _REPLAY_MASK
            self._highest = sequence
        else:
            offset = self._highest - sequence
            if offset >= _REPLAY_WINDOW or self._seen & (1 << offset):
                raise ReplayRejected
            self._seen |= 1 << offset
        return payload


@dataclass(slots=True)
class Traffic:
    sender: Sender
    receiver: Receiver

    @classmethod
    def from_traffic_keys(cls, sender_key: bytes, receiver_key: bytes) -> Traffic:
        if len(sender_key) != 32 or len(receiver_key) != 32:
            raise PeerAuthenticationError("Expected 256-bit AES traffic keys")
        if not hmac.compare_digest(sender_key, receiver_key):
            raise PeerAuthenticationError("Endpoint traffic keys do not match")
        return cls(Sender(sender_key), Receiver(receiver_key))

    @classmethod
    def from_secrets(cls, sender_secret: bytes, receiver_secret: bytes, transcript: bytes) -> Traffic:
        sender_confirmation = _derive(sender_secret, transcript, b"key-confirmation")
        receiver_confirmation = _derive(receiver_secret, transcript, b"key-confirmation")
        for direction, sender_key, receiver_key in (
            (b"sender", sender_confirmation, receiver_confirmation),
            (b"receiver", receiver_confirmation, sender_confirmation),
        ):
            message = direction + b"\0" + transcript
            sent = hmac.digest(sender_key, message, "sha256")
            expected = hmac.digest(receiver_key, message, "sha256")
            if not hmac.compare_digest(sent, expected):
                raise PeerAuthenticationError("The endpoints did not confirm a shared key")
        return cls.from_traffic_keys(
            _derive(sender_secret, transcript, b"traffic/satellite-to-client"),
            _derive(receiver_secret, transcript, b"traffic/satellite-to-client"),
        )
