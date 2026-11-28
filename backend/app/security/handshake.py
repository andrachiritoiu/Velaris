"""Authenticated ML-KEM-768 key establishment with ML-DSA-65 and HKDF.

Protocol (four messages, local laboratory prototype):

    Initiator                                   Responder
    create_offer(session_id, peer_id)
      SignedOffer  ------------------------------>
                                            accept_offer(offer)
      <--------------------------  SignedResponse + confirmation
    finalize_handshake(response)
      PendingSession (keys sealed)
      SessionConfirmation  ----------------------->
                                            confirm_session(confirmation)
                                            AuthenticatedSession
      PendingSession.activate()
      AuthenticatedSession

Security properties implemented here:

* Both handshake messages are signed with ML-DSA-65 and verified against
  preconfigured trusted verification keys; handshake messages never add
  trust.
* The canonical transcript binds identities, roles, session ID, fresh
  nonces, algorithm suite, the initiator's ephemeral ML-KEM public key,
  the KEM ciphertext, and both signatures.
* HKDF-SHA256 derives directional AES keys and separate directional HMAC
  confirmation keys using the transcript hash as salt.
* Mutually confirmed sessions release application keys only after peer
  signatures and peer key confirmation are verified.
* Replayed messages, unknown identities, algorithm downgrades, and
  transcript modifications fail closed.

Not implemented here: AES-256-GCM payload encryption, session management,
QKD integration, or a production protocol. Key confirmation proves
possession of the derived keys; it does not replace a formal protocol
proof. Python cannot guarantee zeroization of secret bytes.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, Tuple

from app.security.authentication import (
    AuthenticationError,
    MLDSASigningKey,
    SignatureVerificationError,
    TrustStore,
    validate_identity,
    verify_signature,
)
from app.security.key_derivation import (
    CommunicationDirection,
    DirectionalSessionKeys,
    SessionContext,
    SessionKey,
    derive_confirmation_key,
    derive_directional_session_keys,
)
from app.security.pqc import (
    MLKEM768_CIPHERTEXT_BYTES,
    MLKEM768_PUBLIC_KEY_BYTES,
    MLKEMProvider,
    MLKEMReceiver,
    PQCError,
)

PROTOCOL_NAME = "C3-ORBIT-HANDSHAKE"
PROTOCOL_VERSION = "v1"

ALGORITHM_SUITE: Dict[str, str] = {
    "kem": "ML-KEM-768",
    "signature": "ML-DSA-65",
    "kdf": "HKDF-SHA256",
    "aead": "AES-256-GCM",
}

NONCE_BYTES = 32
CONFIRMATION_MAC_BYTES = 32
OFFER_HASH_BYTES = 32

INITIATOR_ROLE = "initiator"
RESPONDER_ROLE = "responder"

__all__ = [
    "ALGORITHM_SUITE",
    "AlgorithmDowngradeError",
    "AuthenticatedSession",
    "ConfirmationError",
    "HandshakeEndpoint",
    "HandshakeError",
    "HandshakeStateError",
    "INITIATOR_ROLE",
    "InvalidHandshakeMessageError",
    "NONCE_BYTES",
    "PROTOCOL_NAME",
    "PROTOCOL_VERSION",
    "PendingSession",
    "ReplayDetectedError",
    "RESPONDER_ROLE",
    "SessionConfirmation",
    "SignedOffer",
    "SignedResponse",
    "TranscriptMismatchError",
    "UnexpectedIdentityError",
]


class HandshakeError(PQCError):
    """Base class for authenticated-handshake errors."""


class InvalidHandshakeMessageError(HandshakeError, ValueError):
    """A handshake message is malformed or has invalid fields."""


class HandshakeStateError(HandshakeError):
    """The endpoint is not in a valid state for this operation."""


class ReplayDetectedError(HandshakeError):
    """A session identifier or nonce was already used."""


class UnexpectedIdentityError(HandshakeError):
    """A message is addressed to or from the wrong identity."""


class AlgorithmDowngradeError(HandshakeError):
    """A handshake message advertises an unsupported algorithm suite."""


class TranscriptMismatchError(HandshakeError):
    """A message does not bind to the current transcript."""


class ConfirmationError(HandshakeError):
    """Peer key confirmation failed."""


@dataclass(frozen=True)
class SignedOffer:
    """Initiator's signed handshake offer."""

    payload: bytes
    signature: bytes

    @property
    def session_id(self) -> str:
        """Session identifier carried by the signed offer payload."""
        return _require_string(_parse_payload(self.payload), "session_id")

    @property
    def initiator_id(self) -> str:
        """Initiator identity carried by the signed offer payload."""
        return _require_string(_parse_payload(self.payload), "initiator_id")

    @property
    def responder_id(self) -> str:
        """Responder identity carried by the signed offer payload."""
        return _require_string(_parse_payload(self.payload), "responder_id")

    @property
    def link_id(self) -> Optional[str]:
        """Link identifier carried by the signed offer payload, if any."""
        return _optional_link_id(_parse_payload(self.payload))

    def __repr__(self) -> str:
        return (
            "SignedOffer("
            f"payload={len(self.payload)} bytes, "
            f"signature={len(self.signature)} bytes)"
        )


@dataclass(frozen=True)
class SessionConfirmation:
    """HMAC key-confirmation message for one direction."""

    session_id: str
    sender_id: str
    direction: str
    transcript_hash: bytes
    mac: bytes = field(repr=False)

    def __repr__(self) -> str:
        return (
            "SessionConfirmation("
            f"session_id={self.session_id!r}, "
            f"sender_id={self.sender_id!r}, "
            f"direction={self.direction!r}, "
            "mac=<redacted>)"
        )


@dataclass(frozen=True)
class SignedResponse:
    """Responder's signed handshake response plus its confirmation."""

    payload: bytes
    signature: bytes
    confirmation: SessionConfirmation

    @property
    def link_id(self) -> Optional[str]:
        """Link identifier carried by the signed response payload, if any."""
        return _optional_link_id(_parse_payload(self.payload))

    def __repr__(self) -> str:
        return (
            "SignedResponse("
            f"payload={len(self.payload)} bytes, "
            f"signature={len(self.signature)} bytes, "
            "confirmation=<redacted>)"
        )


class AuthenticatedSession:
    """Active session whose keys are released after authentication.

    Keys are wrapped in :class:`DirectionalSessionKeys`; representations
    never include key material.
    """

    __slots__ = (
        "_session_id",
        "_initiator_id",
        "_responder_id",
        "_transcript_hash",
        "_keys",
        "_is_initiator",
    )

    def __init__(
        self,
        session_id: str,
        initiator_id: str,
        responder_id: str,
        transcript_hash: bytes,
        keys: DirectionalSessionKeys,
        is_initiator: bool,
    ) -> None:
        self._session_id = session_id
        self._initiator_id = initiator_id
        self._responder_id = responder_id
        self._transcript_hash = transcript_hash
        self._keys = keys
        self._is_initiator = is_initiator

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def initiator_id(self) -> str:
        return self._initiator_id

    @property
    def responder_id(self) -> str:
        return self._responder_id

    @property
    def transcript_hash(self) -> bytes:
        return self._transcript_hash

    @property
    def keys(self) -> DirectionalSessionKeys:
        return self._keys

    @property
    def is_initiator(self) -> bool:
        return self._is_initiator

    @property
    def peer_id(self) -> str:
        return (
            self._responder_id if self._is_initiator else self._initiator_id
        )

    def local_keys(self) -> Tuple[SessionKey, SessionKey]:
        """Return ``(tx_key, rx_key)`` for this endpoint's role."""
        return self._keys.local_keys(is_initiator=self._is_initiator)

    def __repr__(self) -> str:
        return (
            "AuthenticatedSession("
            f"session_id={self._session_id!r}, "
            f"peer_id={self.peer_id!r}, "
            f"is_initiator={self._is_initiator}, "
            "keys=<redacted>)"
        )


class PendingSession:
    """Initiator state after peer verification, before local activation.

    Application keys are held privately and are released only by
    :meth:`activate`. The confirmation message must be delivered to the
    responder.
    """

    __slots__ = (
        "_session_id",
        "_initiator_id",
        "_responder_id",
        "_transcript_hash",
        "_keys",
        "_confirmation",
        "_activated",
    )

    def __init__(
        self,
        session_id: str,
        initiator_id: str,
        responder_id: str,
        transcript_hash: bytes,
        keys: DirectionalSessionKeys,
        confirmation: SessionConfirmation,
    ) -> None:
        self._session_id = session_id
        self._initiator_id = initiator_id
        self._responder_id = responder_id
        self._transcript_hash = transcript_hash
        self._keys = keys
        self._confirmation = confirmation
        self._activated = False

    @property
    def confirmation(self) -> SessionConfirmation:
        return self._confirmation

    def activate(self) -> AuthenticatedSession:
        """Release application keys for the initiator after verification."""
        if self._activated:
            raise HandshakeStateError(
                "Pending session has already been activated"
            )
        self._activated = True
        return AuthenticatedSession(
            self._session_id,
            self._initiator_id,
            self._responder_id,
            self._transcript_hash,
            self._keys,
            is_initiator=True,
        )

    def __repr__(self) -> str:
        return (
            "PendingSession("
            f"session_id={self._session_id!r}, "
            f"activated={self._activated}, "
            "keys=<redacted>)"
        )


@dataclass
class _PendingOfferState:
    session_id: str
    responder_id: str
    nonce: bytes
    receiver: MLKEMReceiver
    payload: bytes
    signature: bytes
    link_id: Optional[str] = None


@dataclass
class _PendingResponderState:
    session_id: str
    context: SessionContext
    keys: DirectionalSessionKeys
    initiator_confirmation_key: SessionKey
    transcript_hash: bytes
    link_id: Optional[str] = None


def _canonical_json(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("ascii")


def _parse_payload(payload: bytes) -> Dict[str, Any]:
    if not isinstance(payload, bytes):
        raise InvalidHandshakeMessageError(
            f"Payload must be bytes, got {type(payload).__name__}"
        )
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidHandshakeMessageError(
            "Handshake payload is not valid JSON"
        ) from exc
    if not isinstance(data, dict):
        raise InvalidHandshakeMessageError(
            "Handshake payload must be a JSON object"
        )
    if _canonical_json(data) != payload:
        raise InvalidHandshakeMessageError(
            "Handshake payload is not in canonical form"
        )
    return data


def _validate_header(payload: Mapping[str, Any], message_type: str) -> None:
    if payload.get("protocol") != PROTOCOL_NAME:
        raise InvalidHandshakeMessageError("Unexpected handshake protocol")
    if payload.get("version") != PROTOCOL_VERSION:
        raise InvalidHandshakeMessageError("Unexpected handshake version")
    if payload.get("message_type") != message_type:
        raise InvalidHandshakeMessageError(
            f"Expected {message_type} message"
        )
    suite = payload.get("algorithm_suite")
    if not isinstance(suite, dict) or suite != ALGORITHM_SUITE:
        raise AlgorithmDowngradeError(
            "Handshake algorithm suite does not match the approved suite"
        )


def _require_string(payload: Mapping[str, Any], field_name: str) -> str:
    value = payload.get(field_name)
    if not isinstance(value, str):
        raise InvalidHandshakeMessageError(
            f"{field_name} must be a string"
        )
    try:
        return validate_identity(value, field_name)
    except AuthenticationError as exc:
        raise InvalidHandshakeMessageError(str(exc)) from exc


def _optional_link_id(payload: Mapping[str, Any]) -> Optional[str]:
    value = payload.get("link_id")
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidHandshakeMessageError("link_id must be a string")
    try:
        return validate_identity(value, "link_id")
    except AuthenticationError as exc:
        raise InvalidHandshakeMessageError(str(exc)) from exc


def _require_hex(
    payload: Mapping[str, Any],
    field_name: str,
    expected_bytes: int,
) -> bytes:
    value = payload.get(field_name)
    if not isinstance(value, str):
        raise InvalidHandshakeMessageError(
            f"{field_name} must be a hex string"
        )
    try:
        raw = bytes.fromhex(value)
    except ValueError as exc:
        raise InvalidHandshakeMessageError(
            f"{field_name} is not valid hex"
        ) from exc
    if len(raw) != expected_bytes:
        raise InvalidHandshakeMessageError(
            f"{field_name} must be {expected_bytes} bytes, got {len(raw)}"
        )
    return raw


def _transcript_hash(
    offer_payload: bytes,
    offer_signature: bytes,
    response_payload: bytes,
    response_signature: bytes,
) -> bytes:
    transcript = {
        "offer": {
            "payload": offer_payload.hex(),
            "signature": offer_signature.hex(),
        },
        "response": {
            "payload": response_payload.hex(),
            "signature": response_signature.hex(),
        },
    }
    return hashlib.sha256(_canonical_json(transcript)).digest()


def _confirmation_message(
    session_id: str,
    sender_id: str,
    direction: CommunicationDirection,
    transcript_hash: bytes,
) -> bytes:
    return _canonical_json(
        {
            "message_type": "confirmation",
            "session_id": session_id,
            "sender_id": sender_id,
            "direction": direction.value,
            "transcript_hash": transcript_hash.hex(),
        }
    )


def _make_confirmation(
    session_id: str,
    sender_id: str,
    direction: CommunicationDirection,
    transcript_hash: bytes,
    key: SessionKey,
) -> SessionConfirmation:
    message = _confirmation_message(
        session_id, sender_id, direction, transcript_hash
    )
    mac = hmac.new(key.reveal(), message, hashlib.sha256).digest()
    return SessionConfirmation(
        session_id=session_id,
        sender_id=sender_id,
        direction=direction.value,
        transcript_hash=transcript_hash,
        mac=mac,
    )


def _verify_confirmation(
    confirmation: SessionConfirmation,
    *,
    session_id: str,
    sender_id: str,
    direction: CommunicationDirection,
    transcript_hash: bytes,
    key: SessionKey,
) -> None:
    if not isinstance(confirmation, SessionConfirmation):
        raise InvalidHandshakeMessageError(
            "Confirmation must be a SessionConfirmation"
        )
    if confirmation.session_id != session_id:
        raise TranscriptMismatchError(
            "Confirmation session identifier does not match"
        )
    if confirmation.sender_id != sender_id:
        raise UnexpectedIdentityError(
            "Confirmation sender identity does not match"
        )
    if confirmation.direction != direction.value:
        raise ConfirmationError("Confirmation direction does not match")
    if not hmac.compare_digest(
        confirmation.transcript_hash, transcript_hash
    ):
        raise TranscriptMismatchError(
            "Confirmation transcript hash does not match"
        )
    if len(confirmation.mac) != CONFIRMATION_MAC_BYTES:
        raise ConfirmationError("Confirmation MAC has an invalid length")
    expected = hmac.new(
        key.reveal(),
        _confirmation_message(
            session_id, sender_id, direction, transcript_hash
        ),
        hashlib.sha256,
    ).digest()
    if not hmac.compare_digest(confirmation.mac, expected):
        raise ConfirmationError("Peer key confirmation failed")


class HandshakeEndpoint:
    """One endpoint's authenticated-handshake state machine.

    Preconfigure ``trust_store`` out of band with the peer identities'
    ML-DSA-65 verification keys. Handshake messages never alter trust.
    """

    def __init__(
        self,
        identity: str,
        signing_key: MLDSASigningKey,
        trust_store: TrustStore,
        kem_provider: Optional[MLKEMProvider] = None,
    ) -> None:
        try:
            self.identity = validate_identity(identity)
        except AuthenticationError as exc:
            raise HandshakeStateError(str(exc)) from exc
        if not isinstance(signing_key, MLDSASigningKey):
            raise HandshakeStateError(
                "signing_key must be an MLDSASigningKey"
            )
        if not isinstance(trust_store, TrustStore):
            raise HandshakeStateError("trust_store must be a TrustStore")
        self._signing_key = signing_key
        self._trust_store = trust_store
        self._kem = kem_provider or MLKEMProvider()
        self._closed = False
        self._used_session_ids: set[str] = set()
        self._used_nonces: set[bytes] = set()
        self._pending_offer: Optional[_PendingOfferState] = None
        self._pending_responder: Optional[_PendingResponderState] = None

    def create_offer(
        self,
        session_id: str,
        peer_id: str,
        link_id: Optional[str] = None,
    ) -> SignedOffer:
        """Create and sign the initiator's offer.

        When ``link_id`` is provided it is bound into the signed payload,
        transcript, and therefore the derived keys. Handshake messages for
        different links cannot be substituted for one another.
        """
        self._require_open()
        try:
            validate_identity(session_id, "session_id")
            validate_identity(peer_id, "peer_id")
            if link_id is not None:
                validate_identity(link_id, "link_id")
        except AuthenticationError as exc:
            raise InvalidHandshakeMessageError(str(exc)) from exc
        if peer_id == self.identity:
            raise UnexpectedIdentityError(
                "peer_id must differ from the local identity"
            )
        if self._pending_offer is not None:
            raise HandshakeStateError("An offer is already pending")
        if session_id in self._used_session_ids:
            raise ReplayDetectedError(
                "session_id has already been used"
            )
        self._trust_store.verification_key(peer_id)

        receiver = self._kem.create_receiver()
        try:
            public_key = receiver.generate_keypair()
            nonce = self._fresh_nonce()
            fields: Dict[str, Any] = {
                "message_type": "offer",
                "protocol": PROTOCOL_NAME,
                "version": PROTOCOL_VERSION,
                "session_id": session_id,
                "initiator_id": self.identity,
                "responder_id": peer_id,
                "sender_role": INITIATOR_ROLE,
                "receiver_role": RESPONDER_ROLE,
                "initiator_nonce": nonce.hex(),
                "kem_public_key": public_key.hex(),
                "algorithm_suite": dict(ALGORITHM_SUITE),
            }
            if link_id is not None:
                fields["link_id"] = link_id
            payload = _canonical_json(fields)
            signature = self._signing_key.sign(payload)
        except Exception:
            receiver.close()
            raise

        self._used_session_ids.add(session_id)
        self._pending_offer = _PendingOfferState(
            session_id=session_id,
            responder_id=peer_id,
            nonce=nonce,
            receiver=receiver,
            payload=payload,
            signature=signature,
            link_id=link_id,
        )
        return SignedOffer(payload=payload, signature=signature)

    def accept_offer(self, offer: SignedOffer) -> SignedResponse:
        """Verify an offer, encapsulate, and sign the response."""
        self._require_open()
        if not isinstance(offer, SignedOffer):
            raise InvalidHandshakeMessageError(
                "offer must be a SignedOffer"
            )
        payload = _parse_payload(offer.payload)
        _validate_header(payload, "offer")

        initiator_id = _require_string(payload, "initiator_id")
        responder_id = _require_string(payload, "responder_id")
        session_id = _require_string(payload, "session_id")
        link_id = _optional_link_id(payload)
        if payload.get("sender_role") != INITIATOR_ROLE:
            raise InvalidHandshakeMessageError("Offer sender role is invalid")
        if payload.get("receiver_role") != RESPONDER_ROLE:
            raise InvalidHandshakeMessageError(
                "Offer receiver role is invalid"
            )
        if responder_id != self.identity:
            raise UnexpectedIdentityError(
                "Offer is addressed to a different responder"
            )
        if initiator_id == self.identity:
            raise UnexpectedIdentityError(
                "Offer initiator identity matches the local identity"
            )
        if session_id in self._used_session_ids:
            raise ReplayDetectedError(
                "session_id has already been used"
            )
        if self._pending_responder is not None:
            raise HandshakeStateError(
                "A responder session is already pending"
            )

        offer_nonce = _require_hex(
            payload, "initiator_nonce", NONCE_BYTES
        )
        kem_public_key = _require_hex(
            payload, "kem_public_key", MLKEM768_PUBLIC_KEY_BYTES
        )

        trusted_key = self._trust_store.verification_key(initiator_id)
        if not verify_signature(trusted_key, offer.payload, offer.signature):
            raise SignatureVerificationError(
                "Offer signature verification failed"
            )

        if offer_nonce in self._used_nonces:
            raise ReplayDetectedError("initiator_nonce has already been used")

        encapsulated = self._kem.encapsulate(kem_public_key)
        responder_nonce = self._fresh_nonce()

        response_fields: Dict[str, Any] = {
            "message_type": "response",
            "protocol": PROTOCOL_NAME,
            "version": PROTOCOL_VERSION,
            "session_id": session_id,
            "initiator_id": initiator_id,
            "responder_id": responder_id,
            "sender_role": RESPONDER_ROLE,
            "receiver_role": INITIATOR_ROLE,
            "offer_hash": hashlib.sha256(offer.payload).hexdigest(),
            "responder_nonce": responder_nonce.hex(),
            "kem_ciphertext": encapsulated.ciphertext.hex(),
            "algorithm_suite": dict(ALGORITHM_SUITE),
        }
        if link_id is not None:
            response_fields["link_id"] = link_id
        response_payload = _canonical_json(response_fields)
        response_signature = self._signing_key.sign(response_payload)

        transcript_hash = _transcript_hash(
            offer.payload,
            offer.signature,
            response_payload,
            response_signature,
        )
        context = SessionContext(session_id, initiator_id, responder_id)
        keys = derive_directional_session_keys(
            encapsulated.shared_secret, transcript_hash, context
        )
        responder_confirmation_key = derive_confirmation_key(
            encapsulated.shared_secret,
            transcript_hash,
            context,
            CommunicationDirection.RESPONDER_TO_INITIATOR,
        )
        initiator_confirmation_key = derive_confirmation_key(
            encapsulated.shared_secret,
            transcript_hash,
            context,
            CommunicationDirection.INITIATOR_TO_RESPONDER,
        )
        confirmation = _make_confirmation(
            session_id,
            responder_id,
            CommunicationDirection.RESPONDER_TO_INITIATOR,
            transcript_hash,
            responder_confirmation_key,
        )

        self._used_session_ids.add(session_id)
        self._used_nonces.add(offer_nonce)
        self._pending_responder = _PendingResponderState(
            session_id=session_id,
            context=context,
            keys=keys,
            initiator_confirmation_key=initiator_confirmation_key,
            transcript_hash=transcript_hash,
            link_id=link_id,
        )
        return SignedResponse(
            payload=response_payload,
            signature=response_signature,
            confirmation=confirmation,
        )

    def finalize_handshake(self, response: SignedResponse) -> PendingSession:
        """Verify the response, derive keys, and verify peer confirmation."""
        self._require_open()
        if not isinstance(response, SignedResponse):
            raise InvalidHandshakeMessageError(
                "response must be a SignedResponse"
            )
        state = self._pending_offer
        if state is None:
            raise HandshakeStateError("No offer is pending")
        self._pending_offer = None

        try:
            payload = _parse_payload(response.payload)
            _validate_header(payload, "response")

            if _require_string(payload, "session_id") != state.session_id:
                raise TranscriptMismatchError(
                    "Response session identifier does not match"
                )
            if _require_string(payload, "initiator_id") != self.identity:
                raise UnexpectedIdentityError(
                    "Response initiator identity does not match"
                )
            if (
                _require_string(payload, "responder_id")
                != state.responder_id
            ):
                raise UnexpectedIdentityError(
                    "Response responder identity does not match"
                )
            if payload.get("sender_role") != RESPONDER_ROLE:
                raise InvalidHandshakeMessageError(
                    "Response sender role is invalid"
                )
            if payload.get("receiver_role") != INITIATOR_ROLE:
                raise InvalidHandshakeMessageError(
                    "Response receiver role is invalid"
                )
            if _optional_link_id(payload) != state.link_id:
                raise TranscriptMismatchError(
                    "Response link binding does not match the offer"
                )

            expected_offer_hash = hashlib.sha256(state.payload).digest()
            observed_offer_hash = _require_hex(
                payload, "offer_hash", OFFER_HASH_BYTES
            )
            if not hmac.compare_digest(
                observed_offer_hash, expected_offer_hash
            ):
                raise TranscriptMismatchError(
                    "Response does not bind the pending offer"
                )

            responder_nonce = _require_hex(
                payload, "responder_nonce", NONCE_BYTES
            )
            ciphertext = _require_hex(
                payload, "kem_ciphertext", MLKEM768_CIPHERTEXT_BYTES
            )

            trusted_key = self._trust_store.verification_key(
                state.responder_id
            )
            if not verify_signature(
                trusted_key, response.payload, response.signature
            ):
                raise SignatureVerificationError(
                    "Response signature verification failed"
                )
            if responder_nonce in self._used_nonces:
                raise ReplayDetectedError(
                    "responder_nonce has already been used"
                )

            shared_secret = state.receiver.decapsulate(ciphertext)
        finally:
            state.receiver.close()

        transcript_hash = _transcript_hash(
            state.payload,
            state.signature,
            response.payload,
            response.signature,
        )
        context = SessionContext(
            state.session_id, self.identity, state.responder_id
        )
        keys = derive_directional_session_keys(
            shared_secret, transcript_hash, context
        )
        responder_confirmation_key = derive_confirmation_key(
            shared_secret,
            transcript_hash,
            context,
            CommunicationDirection.RESPONDER_TO_INITIATOR,
        )
        initiator_confirmation_key = derive_confirmation_key(
            shared_secret,
            transcript_hash,
            context,
            CommunicationDirection.INITIATOR_TO_RESPONDER,
        )

        _verify_confirmation(
            response.confirmation,
            session_id=state.session_id,
            sender_id=state.responder_id,
            direction=CommunicationDirection.RESPONDER_TO_INITIATOR,
            transcript_hash=transcript_hash,
            key=responder_confirmation_key,
        )

        confirmation = _make_confirmation(
            state.session_id,
            self.identity,
            CommunicationDirection.INITIATOR_TO_RESPONDER,
            transcript_hash,
            initiator_confirmation_key,
        )
        self._used_nonces.add(responder_nonce)
        return PendingSession(
            session_id=state.session_id,
            initiator_id=self.identity,
            responder_id=state.responder_id,
            transcript_hash=transcript_hash,
            keys=keys,
            confirmation=confirmation,
        )

    def confirm_session(
        self, confirmation: SessionConfirmation
    ) -> AuthenticatedSession:
        """Verify the initiator's confirmation and activate the session."""
        self._require_open()
        state = self._pending_responder
        if state is None:
            raise HandshakeStateError("No responder session is pending")
        self._pending_responder = None
        _verify_confirmation(
            confirmation,
            session_id=state.session_id,
            sender_id=state.context.initiator_id,
            direction=CommunicationDirection.INITIATOR_TO_RESPONDER,
            transcript_hash=state.transcript_hash,
            key=state.initiator_confirmation_key,
        )
        return AuthenticatedSession(
            session_id=state.session_id,
            initiator_id=state.context.initiator_id,
            responder_id=state.context.responder_id,
            transcript_hash=state.transcript_hash,
            keys=state.keys,
            is_initiator=False,
        )

    def cancel_pending(self, session_id: str) -> bool:
        """Discard pending handshake state for one session, if present.

        Releases the pending ML-KEM receiver when an offer was created but
        never finalized. Returns True when matching state was discarded.
        """
        if (
            self._pending_offer is not None
            and self._pending_offer.session_id == session_id
        ):
            self._pending_offer.receiver.close()
            self._pending_offer = None
            return True
        if (
            self._pending_responder is not None
            and self._pending_responder.session_id == session_id
        ):
            self._pending_responder = None
            return True
        return False

    def close(self) -> None:
        """Release pending receiver resources; signing key is caller-owned."""
        if self._closed:
            return
        self._closed = True
        if self._pending_offer is not None:
            self._pending_offer.receiver.close()
            self._pending_offer = None
        self._pending_responder = None

    def _fresh_nonce(self) -> bytes:
        for _ in range(8):
            nonce = secrets.token_bytes(NONCE_BYTES)
            if nonce not in self._used_nonces:
                self._used_nonces.add(nonce)
                return nonce
        raise HandshakeError("Could not generate a fresh nonce")

    def _require_open(self) -> None:
        if self._closed:
            raise HandshakeStateError("Handshake endpoint is closed")

    def __repr__(self) -> str:
        return (
            "HandshakeEndpoint("
            f"identity={self.identity!r}, "
            f"closed={self._closed}, "
            f"offer_pending={self._pending_offer is not None}, "
            f"responder_pending={self._pending_responder is not None})"
        )
