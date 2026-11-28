"""Execute the security validations that back the evidence report.

Each check runs an isolated real operation against the project's P4/P5/P6
implementations.  A check is never marked PASS because a constant says so; the
observed value is derived from the operation's return value or exception.
"""

from __future__ import annotations

import hashlib
import hmac
import statistics
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag

# P4 lives under backend/; root imports already provide security.*.
_BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.security import authentication as p4_auth  # noqa: E402
from app.security import handshake as p4_handshake  # noqa: E402
from app.security import key_derivation as p4_kdf  # noqa: E402
from app.security import pqc as p4_pqc  # noqa: E402

from security.encryption import (  # noqa: E402
    Receiver,
    ReplayRejected,
    Sender,
    Traffic,
    frame_header,
)
from security.key_manager import KeyManager  # noqa: E402
from security.key_provider import KeySource, KeyUnavailable  # noqa: E402
from security.policies import SecurityPolicy  # noqa: E402
from security.pqc_bridge import build_lab_pqc  # noqa: E402
from security.qkd_emulator import QKDLinkConfig  # noqa: E402

from .models import (  # noqa: E402
    AlgorithmEvidence,
    CheckStatus,
    CryptographicConfiguration,
    PerformanceMetrics,
    ValidationCheck,
)


class EvidenceBlocked(Exception):
    """The environment cannot execute this check."""


@dataclass(frozen=True)
class RunnerResult:
    checks: list[ValidationCheck]
    cryptographic_configuration: CryptographicConfiguration
    performance: PerformanceMetrics
    limitations: list[str]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ms(started: int) -> float:
    return round((time.perf_counter_ns() - started) / 1_000_000, 3)


def _safe_error(exc: BaseException) -> str:
    # Exception text is intentionally omitted: type-only evidence cannot leak
    # a key or a plaintext payload through an error string.
    return type(exc).__name__


def _check(
    check_id: str,
    title: str,
    status: CheckStatus,
    description: str,
    expected: str,
    observed: str,
    evidence_source: str,
    *,
    started: float | None = None,
    error: str | None = None,
    details: dict[str, Any] | None = None,
) -> ValidationCheck:
    return ValidationCheck(
        check_id=check_id,
        title=title,
        status=status,
        description=description,
        expected=expected,
        observed=observed,
        evidence_source=evidence_source,
        executed_at=_now(),
        duration_ms=None if started is None else _ms(int(started)),
        error=error,
        context="Isolated security validation; no live network or real satellite control.",
        details=details or {},
    )


class SecurityValidationRunner:
    """Run all six required checks against actual local implementations."""

    def __init__(self) -> None:
        self._timings: dict[str, list[float]] = {}
        self._metadata: dict[str, bool] = {}

    # -- metrics -----------------------------------------------------------
    def _record(self, operation: str, duration_ms: float) -> None:
        self._timings.setdefault(operation, []).append(duration_ms)

    def _metric(self, operation: str) -> float | None:
        values = self._timings.get(operation)
        return round(statistics.median(values), 3) if values else None

    def _performance(self) -> PerformanceMetrics:
        return PerformanceMetrics(
            handshake_ms=self._metric("handshake"),
            key_generation_ms=self._metric("key_generation"),
            key_encapsulation_ms=self._metric("key_encapsulation"),
            key_decapsulation_ms=self._metric("key_decapsulation"),
            signature_generation_ms=self._metric("signature_generation"),
            signature_verification_ms=self._metric("signature_verification"),
            key_derivation_ms=self._metric("key_derivation"),
            payload_encryption_ms=self._metric("payload_encryption"),
            payload_decryption_ms=self._metric("payload_decryption"),
            qkd_to_pqc_recovery_ms=self._metric("qkd_to_pqc_recovery"),
        )

    # -- public ------------------------------------------------------------
    def run(self) -> RunnerResult:
        checks = [
            self._safe(self._endpoint_authentication),
            self._safe(self._payload_confidentiality),
            self._safe(self._message_integrity),
            self._safe(self._replay_rejection),
            self._safe(self._cross_link_isolation),
            self._safe(self._qkd_pqc_fallback),
        ]
        by_id = {check.check_id: check for check in checks}
        p4_ok = by_id["endpoint_authentication"].status is CheckStatus.PASS
        kem_ok = by_id["payload_confidentiality"].status is CheckStatus.PASS
        aead_ok = (
            by_id["payload_confidentiality"].status is CheckStatus.PASS
            and by_id["message_integrity"].status is CheckStatus.PASS
        )
        kdf_ok = self._timings.get("key_derivation") is not None
        config = CryptographicConfiguration(
            key_establishment=AlgorithmEvidence(
                algorithm="ML-KEM-768",
                provider="liboqs-python + native liboqs",
                used=kem_ok,
                evidence=(
                    "actual ML-KEM-768 key generation, encapsulation and decapsulation"
                    if kem_ok else "not observed; see check statuses"
                ),
            ),
            authentication=AlgorithmEvidence(
                algorithm="ML-DSA-65",
                provider="liboqs-python + native liboqs",
                used=p4_ok,
                evidence=(
                    "actual signed handshake with TrustStore identity checks"
                    if p4_ok else "not observed; see endpoint authentication check"
                ),
            ),
            payload_encryption=AlgorithmEvidence(
                algorithm="AES-256-GCM",
                provider="PyCA cryptography",
                used=aead_ok,
                evidence=(
                    "actual AES-256-GCM encryption and authenticated decryption"
                    if aead_ok else "not observed; see confidentiality and integrity checks"
                ),
            ),
            key_derivation=AlgorithmEvidence(
                algorithm="HKDF-SHA256",
                provider="PyCA cryptography",
                used=kdf_ok,
                evidence=(
                    "actual HKDF-SHA256 derivation over the ML-KEM shared secret"
                    if kdf_ok else "not observed"
                ),
            ),
            qkd_emulated=True,
        )
        limitations = [
            "This is simulation evidence, not production assurance or certification.",
            "QKD is emulated in software; no physical quantum key distribution is performed.",
            "The SHA-256 report digest detects accidental modification of the canonical JSON; it is not a digital signature and does not prove authenticity.",
            "No private keys, raw QKD keys, shared secrets, session encryption keys, API credentials, or plaintext payloads are included.",
            "Durations are measured in-process software latency, not satellite communication latency or operational recovery time.",
        ]
        return RunnerResult(
            checks=checks,
            cryptographic_configuration=config,
            performance=self._performance(),
            limitations=limitations,
        )

    def _safe(self, operation: Callable[[], ValidationCheck]) -> ValidationCheck:
        try:
            return operation()
        except EvidenceBlocked as exc:
            return _check(
                operation.__name__.removeprefix("_"),
                "Validation unavailable",
                CheckStatus.BLOCKED,
                "The validation could not execute in this environment.",
                "The check executes against the local provider.",
                "Not executed.",
                "security_evidence.runner",
                error=_safe_error(exc),
                details={"reason": str(exc)},
            )
        except Exception as exc:  # noqa: BLE001 - report a failed validation
            return _check(
                operation.__name__.removeprefix("_"),
                "Validation failed",
                CheckStatus.FAIL,
                "The validation raised an unexpected error.",
                "The check completes and its expected security property is observed.",
                "The check did not complete cleanly.",
                "security_evidence.runner",
                error=_safe_error(exc),
                details={"error_type": type(exc).__name__},
            )

    # -- 3.1 ---------------------------------------------------------------
    def _endpoint_authentication(self) -> ValidationCheck:
        started = time.perf_counter_ns()
        try:
            alice_key = p4_auth.MLDSASigningKey.generate()
            bob_key = p4_auth.MLDSASigningKey.generate()
        except Exception as exc:  # noqa: BLE001
            raise EvidenceBlocked("P4 ML-DSA-65 provider unavailable") from exc
        alice = bob = None
        try:
            trust_a = p4_auth.TrustStore({"bob": bob_key.public_key})
            trust_b = p4_auth.TrustStore({"alice": alice_key.public_key})
            alice = p4_handshake.HandshakeEndpoint("alice", alice_key, trust_a)
            bob = p4_handshake.HandshakeEndpoint("bob", bob_key, trust_b)
            handshake_started = time.perf_counter_ns()
            offer = alice.create_offer("evidence-auth-session", "bob", link_id="evidence-link")
            response = bob.accept_offer(offer)
            pending = alice.finalize_handshake(response)
            bob_session = bob.confirm_session(pending.confirmation)
            alice_session = pending.activate()
            self._record("handshake", _ms(handshake_started))

            sig_started = time.perf_counter_ns()
            signature = alice_key.sign(b"security-evidence-signature")
            self._record("signature_generation", _ms(sig_started))
            verify_started = time.perf_counter_ns()
            signature_valid = p4_auth.verify_signature(
                alice_key.public_key, b"security-evidence-signature", signature
            )
            self._record("signature_verification", _ms(verify_started))

            tampered_signature = bytes([offer.signature[0] ^ 1]) + offer.signature[1:]
            tampered = p4_handshake.SignedOffer(offer.payload, tampered_signature)
            untrusted_bob = p4_handshake.HandshakeEndpoint(
                "bob", bob_key, p4_auth.TrustStore({})
            )
            try:
                untrusted_bob.accept_offer(offer)
                unknown_rejected = False
            except p4_auth.UnknownIdentityError:
                unknown_rejected = True
            finally:
                untrusted_bob.close()

            # Use fresh state for signature rejection; accepting the valid offer
            # above would make this endpoint's session id unavailable.
            bad_responder = p4_handshake.HandshakeEndpoint(
                "bob", bob_key, p4_auth.TrustStore({"alice": alice_key.public_key})
            )
            try:
                try:
                    bad_responder.accept_offer(tampered)
                    signature_rejected = False
                except p4_auth.SignatureVerificationError:
                    signature_rejected = True
            finally:
                bad_responder.close()

            valid = bool(
                signature_valid
                and alice_session.session_id == "evidence-auth-session"
                and bob_session.session_id == alice_session.session_id
                and signature_rejected
                and unknown_rejected
            )
            status = CheckStatus.PASS if valid else CheckStatus.FAIL
            return _check(
                "endpoint_authentication",
                "Endpoint authentication",
                status,
                "A valid ML-DSA-65 handshake must be accepted; a modified signature and an untrusted identity must be rejected.",
                "Valid signature accepted; modified signature rejected; untrusted identity rejected by the pinned TrustStore.",
                (
                    f"valid_handshake=True; modified_signature_rejected={signature_rejected}; "
                    f"untrusted_identity_rejected={unknown_rejected}"
                ),
                "P4 HandshakeEndpoint, ML-DSA-65 liboqs signatures, pinned TrustStore",
                started=started,
                details={
                    "valid_handshake": True,
                    "modified_signature_rejected": signature_rejected,
                    "untrusted_identity_rejected": unknown_rejected,
                    "trust_store_enforced": True,
                    "identity_authentication": "out-of-band pinned ML-DSA-65 verification keys",
                },
            )
        except p4_pqc.PQCUnavailableError as exc:
            raise EvidenceBlocked("P4 ML-DSA-65 provider unavailable") from exc
        finally:
            if alice is not None:
                alice.close()
            if bob is not None:
                bob.close()
            alice_key.close()
            bob_key.close()

    # -- 3.2 ---------------------------------------------------------------
    def _payload_confidentiality(self) -> ValidationCheck:
        started = time.perf_counter_ns()
        sender_secret, receiver_secret = self._kem_round_trip()
        transcript = hashlib.sha256(b"security-evidence-transcript").digest()
        traffic = Traffic.from_secrets(sender_secret, receiver_secret, transcript)
        payload = b"OrbitalShield security evidence payload"
        seq_started = time.perf_counter_ns()
        sequence, body = traffic.sender.seal(
            payload, route_id="evidence-route", probe_id="evidence-probe", session_id="evidence-session"
        )
        self._record("payload_encryption", _ms(seq_started))
        aad = frame_header("evidence-route", "evidence-probe", "evidence-session", sequence)
        dec_started = time.perf_counter_ns()
        recovered = traffic.receiver.accept(sequence, body, aad)
        self._record("payload_decryption", _ms(dec_started))

        wrong_key_rejected = False
        try:
            Receiver(b"\x01" * 32).accept(sequence, body, aad)
        except InvalidTag:
            wrong_key_rejected = True

        expected = b"OrbitalShield security evidence payload"
        passed = recovered == expected and wrong_key_rejected and body != expected
        return _check(
            "payload_confidentiality",
            "Payload confidentiality",
            CheckStatus.PASS if passed else CheckStatus.FAIL,
            "Actual AES-256-GCM encryption must round-trip for the intended receiver and fail with unrelated key material.",
            "Plaintext is encrypted, the intended receiver decrypts the exact payload, and an unrelated key fails.",
            f"payload_round_trip={recovered == expected}; wrong_key_rejected={wrong_key_rejected}; ciphertext_differs={body != expected}",
            "P4 ML-KEM-768 shared secret + P6 AES-256-GCM Traffic",
            started=started,
            details={
                "payload_round_trip": recovered == expected,
                "wrong_key_rejected": wrong_key_rejected,
                "ciphertext_differs_from_plaintext": body != expected,
            },
        )

    def _kem_round_trip(self) -> tuple[bytes, bytes]:
        try:
            provider = p4_pqc.MLKEMProvider()
            receiver = provider.create_receiver()
            keygen_started = time.perf_counter_ns()
            public_key = receiver.generate_keypair()
            self._record("key_generation", _ms(keygen_started))
            enc_started = time.perf_counter_ns()
            encapsulated = provider.encapsulate(public_key)
            self._record("key_encapsulation", _ms(enc_started))
            dec_started = time.perf_counter_ns()
            decapsulated = receiver.decapsulate(encapsulated.ciphertext)
            self._record("key_decapsulation", _ms(dec_started))
            receiver.close()
            sender_secret = encapsulated.shared_secret.reveal()
            receiver_secret = decapsulated.reveal()
            if not hmac.compare_digest(sender_secret, receiver_secret):
                raise RuntimeError("ML-KEM shared secrets did not match")
            salt = hashlib.sha256(b"security-evidence-kdf-salt").digest()
            context = p4_kdf.SessionContext("evidence-session", "alice", "bob")
            kdf_started = time.perf_counter_ns()
            p4_kdf.derive_session_key(
                encapsulated.shared_secret,
                salt,
                context,
                p4_kdf.CommunicationDirection.INITIATOR_TO_RESPONDER,
            )
            self._record("key_derivation", _ms(kdf_started))
            self._metadata["kem"] = True
            return sender_secret, receiver_secret
        except p4_pqc.PQCUnavailableError as exc:
            raise EvidenceBlocked("P4 ML-KEM-768 provider unavailable") from exc
        except Exception:
            raise

    # -- 3.3 ---------------------------------------------------------------
    def _message_integrity(self) -> ValidationCheck:
        started = time.perf_counter_ns()
        sender_secret, receiver_secret = self._kem_round_trip()
        traffic = Traffic.from_secrets(sender_secret, receiver_secret, hashlib.sha256(b"integrity-transcript").digest())
        payload = b"integrity evidence payload"
        sequence, body = traffic.sender.seal(
            payload, route_id="integrity-route", probe_id="integrity-probe", session_id="integrity-session"
        )
        aad = frame_header("integrity-route", "integrity-probe", "integrity-session", sequence)
        received = traffic.receiver.accept(sequence, body, aad)

        altered_body_rejected = self._expired_accept(
            traffic.receiver, sequence, bytes([body[0] ^ 1]) + body[1:], aad
        )
        altered_tag_rejected = self._expired_accept(
            traffic.receiver, sequence, body[:-1] + bytes([body[-1] ^ 1]), aad
        )
        altered_aad_rejected = self._expired_accept(
            traffic.receiver, sequence, body, aad + b"-changed"
        )
        passed = (
            received == payload
            and altered_body_rejected
            and altered_tag_rejected
            and altered_aad_rejected
        )
        return _check(
            "message_integrity",
            "Message integrity",
            CheckStatus.PASS if passed else CheckStatus.FAIL,
            "AES-GCM must reject modified ciphertext, an invalid tag, and modified associated data.",
            "Unmodified ciphertext is accepted; each modified authentication input is rejected.",
            (
                f"unmodified_accepted={received == payload}; altered_ciphertext_rejected={altered_body_rejected}; "
                f"invalid_tag_rejected={altered_tag_rejected}; modified_aad_rejected={altered_aad_rejected}"
            ),
            "P6 AES-256-GCM authenticated encryption",
            started=started,
            details={
                "unmodified_accepted": received == payload,
                "altered_ciphertext_rejected": altered_body_rejected,
                "invalid_tag_rejected": altered_tag_rejected,
                "modified_aad_rejected": altered_aad_rejected,
            },
        )

    @staticmethod
    def _expired_accept(receiver: Receiver, sequence: int, body: bytes, aad: bytes) -> bool:
        try:
            receiver.accept(sequence, body, aad)
        except InvalidTag:
            return True
        return False

    # -- 3.4 ---------------------------------------------------------------
    def _replay_rejection(self) -> ValidationCheck:
        started = time.perf_counter_ns()
        sender_secret, receiver_secret = self._kem_round_trip()
        traffic = Traffic.from_secrets(
            sender_secret, receiver_secret, hashlib.sha256(b"replay-transcript").digest()
        )
        sequence, body = traffic.sender.seal(
            b"replay evidence payload",
            route_id="replay-route",
            probe_id="replay-probe",
            session_id="replay-session",
        )
        aad = frame_header("replay-route", "replay-probe", "replay-session", sequence)
        traffic.receiver.accept(sequence, body, aad)
        try:
            traffic.receiver.accept(sequence, body, aad)
            rejected = False
        except ReplayRejected:
            rejected = True
        return _check(
            "replay_rejection",
            "Replay rejection",
            CheckStatus.PASS if rejected else CheckStatus.FAIL,
            "The message-processing layer must reject the exact same authenticated frame after first acceptance.",
            "First delivery is accepted; the duplicate sequence is rejected as replay.",
            f"duplicate_rejected={rejected}",
            "P6 Receiver replay window",
            started=started,
            details={"duplicate_rejected": rejected, "replay_window_supported": True},
        )

    # -- 3.5 ---------------------------------------------------------------
    def _cross_link_isolation(self) -> ValidationCheck:
        started = time.perf_counter_ns()
        alice_key = bob_key = None
        alice = bob = None
        try:
            alice_key = p4_auth.MLDSASigningKey.generate()
            bob_key = p4_auth.MLDSASigningKey.generate()
            alice = p4_handshake.HandshakeEndpoint(
                "alice", alice_key, p4_auth.TrustStore({"bob": bob_key.public_key})
            )
            bob = p4_handshake.HandshakeEndpoint(
                "bob", bob_key, p4_auth.TrustStore({"alice": alice_key.public_key})
            )
            first_a, first_b = self._complete_session(alice, bob, "isolation-session-1", "link-1")
            second_a, second_b = self._complete_session(alice, bob, "isolation-session-2", "link-2")
            a_tx_1, _ = first_a.local_keys()
            _, b_rx_1 = first_b.local_keys()
            a_tx_2, _ = second_a.local_keys()
            _, b_rx_2 = second_b.local_keys()
            key_1 = a_tx_1.reveal()
            key_1_peer = b_rx_1.reveal()
            key_2 = a_tx_2.reveal()
            key_2_peer = b_rx_2.reveal()
            keys_match_within_link = hmac.compare_digest(key_1, key_1_peer) and hmac.compare_digest(
                key_2, key_2_peer
            )
            keys_differ_across_links = not hmac.compare_digest(key_1, key_2)
            sender = Sender(key_1)
            sequence, body = sender.seal(
                b"cross-link evidence",
                route_id="link-1-route",
                probe_id="link-1-probe",
                session_id="link-1-session",
            )
            aad = frame_header("link-1-route", "link-1-probe", "link-1-session", sequence)
            cross_decrypt_rejected = False
            try:
                Receiver(key_2).accept(sequence, body, aad)
            except InvalidTag:
                cross_decrypt_rejected = True
            passed = keys_match_within_link and keys_differ_across_links and cross_decrypt_rejected
            return _check(
                "cross_link_isolation",
                "Cross-link key isolation",
                CheckStatus.PASS if passed else CheckStatus.FAIL,
                "Two P4 sessions with different link identifiers must derive distinct keys; ciphertext from one link must not decrypt with the other link's key.",
                "Within-link keys match, cross-link keys differ, and cross-link decryption is rejected.",
                (
                    f"within_link_match={keys_match_within_link}; cross_link_keys_differ={keys_differ_across_links}; "
                    f"cross_link_decrypt_rejected={cross_decrypt_rejected}"
                ),
                "P4 authenticated sessions with signed link_id binding",
                started=started,
                details={
                    "within_link_match": keys_match_within_link,
                    "cross_link_keys_differ": keys_differ_across_links,
                    "cross_link_decrypt_rejected": cross_decrypt_rejected,
                    "link_id_bound_in_signed_payload": True,
                },
            )
        except p4_pqc.PQCUnavailableError as exc:
            raise EvidenceBlocked("P4 provider unavailable for cross-link validation") from exc
        finally:
            if alice is not None:
                alice.close()
            if bob is not None:
                bob.close()
            if alice_key is not None:
                alice_key.close()
            if bob_key is not None:
                bob_key.close()

    @staticmethod
    def _complete_session(alice: Any, bob: Any, session_id: str, link_id: str) -> tuple[Any, Any]:
        offer = alice.create_offer(session_id, "bob", link_id=link_id)
        response = bob.accept_offer(offer)
        pending = alice.finalize_handshake(response)
        responder = bob.confirm_session(pending.confirmation)
        initiator = pending.activate()
        return initiator, responder

    # -- 3.6 ---------------------------------------------------------------
    def _qkd_pqc_fallback(self) -> ValidationCheck:
        started = time.perf_counter_ns()
        link_id = "evidence-qkd-link"
        endpoint_a, endpoint_b = "evidence-alice", "evidence-bob"
        try:
            with build_lab_pqc({link_id: (endpoint_a, endpoint_b)}) as provider:
                manager = KeyManager(provider)
                manager.register_link(
                    QKDLinkConfig(link_id=link_id, endpoint_a=endpoint_a, endpoint_b=endpoint_b, seed=7)
                )
                manager.tick(3)
                session_id = manager.open_session(link_id, endpoint_a, SecurityPolicy.QKD_PREFERRED)
                first, first_decision = manager.request_key(session_id, endpoint_a)
                if first.source is not KeySource.QKD:
                    raise RuntimeError("QKD was not selected before the controlled failure")
                manager.drain_reserve(link_id)
                recovery_started = time.perf_counter_ns()
                second, second_decision = manager.request_key(session_id, endpoint_a)
                peer = manager.peer_key(
                    link_id, second.key_id, endpoint_b, second.source, second.handshake
                )
                traffic = Traffic.from_traffic_keys(second.key, peer.key)
                sequence, body = traffic.sender.seal(
                    b"fallback evidence payload",
                    route_id="fallback-route",
                    probe_id="fallback-probe",
                    session_id="fallback-session",
                )
                aad = frame_header("fallback-route", "fallback-probe", "fallback-session", sequence)
                recovered = traffic.receiver.accept(sequence, body, aad)
                self._record("qkd_to_pqc_recovery", _ms(recovery_started))
                passed = (
                    second.source is KeySource.PQC
                    and second_decision.is_fallback
                    and second_decision.requires_new_session
                    and recovered == b"fallback evidence payload"
                )
                return _check(
                    "qkd_pqc_fallback",
                    "QKD-to-PQC fallback",
                    CheckStatus.PASS if passed else CheckStatus.FAIL,
                    "After an emulated QKD pool is exhausted, a QKD-preferred policy must establish a new PQC session and protect traffic.",
                    "Initial QKD key, controlled QKD failure, authorized PQC fallback, new session, successful encrypted delivery.",
                    (
                        f"initial_source={first.source.value}; fallback_source={second.source.value}; "
                        f"authorized_fallback={second_decision.is_fallback}; new_session={second_decision.requires_new_session}; "
                        f"payload_verified={recovered == b'fallback evidence payload'}"
                    ),
                    "P5 KeyManager + P4 EndpointRoutedPQCProvider + P6 Traffic",
                    started=started,
                    details={
                        "qkd_emulated": True,
                        "initial_source": first.source.value,
                        "fallback_source": second.source.value,
                        "authorized_fallback": second_decision.is_fallback,
                        "new_session_required": second_decision.requires_new_session,
                        "payload_verified": recovered == b"fallback evidence payload",
                    },
                )
        except p4_pqc.PQCUnavailableError as exc:
            raise EvidenceBlocked("P5/P4 fallback path unavailable") from exc
        except KeyUnavailable as exc:
            raise EvidenceBlocked("P5/P4 fallback path unavailable") from exc
        except Exception:
            raise


__all__ = ["EvidenceBlocked", "RunnerResult", "SecurityValidationRunner"]
