"""Use P4's authenticated session keys in the P6 AES-GCM data plane."""

from collections.abc import Iterable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from hashlib import sha256

from cryptography.exceptions import UnsupportedAlgorithm

from app.security.authentication import MLDSASigningKey, TrustStore
from app.security.handshake import HandshakeEndpoint
from app.security.pqc import PQCError, PQCUnavailableError
from security.encryption import PeerAuthenticationError, Traffic


class P4TrafficExchange:
    def __init__(self, signing_keys: Mapping[str, MLDSASigningKey], trust_store: TrustStore) -> None:
        self._signing_keys = dict(signing_keys)
        self._trust_store = trust_store

    def establish(self, sender: str, receiver: str, context: bytes) -> Traffic:
        sender_key = self._signing_keys.get(sender)
        receiver_key = self._signing_keys.get(receiver)
        if sender_key is None or receiver_key is None:
            raise PeerAuthenticationError("Missing P4 lab endpoint identity")

        session_id = sha256(context).hexdigest()
        try:
            with ExitStack() as stack:
                initiator = HandshakeEndpoint(sender, sender_key, self._trust_store)
                stack.callback(initiator.close)
                responder = HandshakeEndpoint(receiver, receiver_key, self._trust_store)
                stack.callback(responder.close)

                offer = initiator.create_offer(session_id, receiver)
                response = responder.accept_offer(offer)
                pending = initiator.finalize_handshake(response)
                receiver_session = responder.confirm_session(pending.confirmation)
                sender_session = pending.activate()
                sender_tx, _ = sender_session.local_keys()
                _, receiver_rx = receiver_session.local_keys()
                return Traffic.from_traffic_keys(sender_tx.reveal(), receiver_rx.reveal())
        except PQCUnavailableError as exc:
            raise UnsupportedAlgorithm("P4 PQC provider is unavailable") from exc
        except PQCError as exc:
            raise PeerAuthenticationError("P4 authenticated handshake failed") from exc


@contextmanager
def provision_lab_exchange(peer_ids: Iterable[str]) -> Iterator[P4TrafficExchange]:
    """Provision synthetic lab identities and close them at the end of the run."""
    with ExitStack() as stack:
        keys = {peer: stack.enter_context(MLDSASigningKey.generate()) for peer in sorted(set(peer_ids))}
        trust = TrustStore({peer: key.public_key for peer, key in keys.items()})
        yield P4TrafficExchange(keys, trust)
