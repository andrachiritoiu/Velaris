"""Actual classical and post-quantum benchmark profiles.

The production handshake is untouched.  Both profiles execute the same
two-message authenticated exchange shape, use the same HKDF-SHA256 and
AES-256-GCM code paths, and differ only in the key-establishment and
authentication primitives.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import tracemalloc
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.security.authentication import MLDSASigningKey, verify_signature  # noqa: E402
from app.security.pqc import MLKEMProvider  # noqa: E402

from .errors import BenchmarkUnavailable  # noqa: E402
from .models import (  # noqa: E402
    HandshakeResult,
    OperationStats,
    PayloadResult,
    ProfileKind,
    ProfileResult,
    ResourceUsage,
)
from .stats import summarize, throughput_mib_s  # noqa: E402

_TAG_BYTES = 16


@dataclass
class HandshakeSample:
    timings: dict[str, float]
    key: bytes
    offer_bytes: int
    response_bytes: int
    raw_key_bytes: int
    raw_signature_bytes: int
    ephemeral_public_bytes: int
    ephemeral_private_bytes: int
    authentication_public_bytes: int
    authentication_private_bytes: int
    signature_bytes: int
    authentication_ok: bool = True
    session_ok: bool = True
    payload_ok: bool = True


@dataclass
class _Identity:
    private: Any
    public: bytes
    private_bytes: int
    public_bytes: int


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _b64(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def _ub64(value: str) -> bytes:
    return base64.b64decode(value.encode("ascii"))


def _ms(started: int) -> float:
    return round((time.perf_counter_ns() - started) / 1_000_000, 6)


def _derive_key(shared: bytes, transcript: bytes, context: str) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=hashlib.sha256(transcript).digest(),
        info=context.encode("ascii"),
    ).derive(shared)


class _BenchmarkProfile:
    kind: ProfileKind
    key_establishment: str
    authentication: str
    provider: str

    def __init__(self) -> None:
        self._identities: tuple[_Identity, _Identity] | None = None

    def prepare(self, samples: int = 5) -> tuple[list[float], int, int]:
        # Warm-up identities are the ones used by handshakes. They absorb
        # provider/OpenSSL first-call initialization before measurement.
        warmup = (self._make_identity(), self._make_identity())
        measured: list[float] = []
        for _ in range(max(1, samples)):
            started = time.perf_counter_ns()
            identity = self._make_identity()
            measured.append(_ms(started))
            self._close_identity(identity)
        self._identities = warmup
        return measured, warmup[0].public_bytes, warmup[0].private_bytes

    @staticmethod
    def _close_identity(identity: _Identity) -> None:
        close = getattr(identity.private, "close", None)
        if close is not None:
            close()

    def close(self) -> None:
        identities, self._identities = self._identities, None
        if identities:
            for identity in identities:
                self._close_identity(identity)

    def _make_identity(self) -> _Identity:
        raise NotImplementedError

    def _sign(self, identity_index: int, payload: bytes) -> bytes:
        return self._identities[identity_index].private.sign(payload)

    def _verify(self, identity_index: int, payload: bytes, signature: bytes) -> bool:
        raise NotImplementedError

    def handshake(self, payload_size: int = 64) -> HandshakeSample:
        raise NotImplementedError


class ClassicalProfile(_BenchmarkProfile):
    kind = ProfileKind.CLASSICAL
    key_establishment = "X25519"
    authentication = "Ed25519"
    provider = "PyCA cryptography"

    def _make_identity(self) -> _Identity:
        private = Ed25519PrivateKey.generate()
        public = private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        private_bytes = private.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        return _Identity(private, public, len(private_bytes), len(public))

    def _verify(self, identity_index: int, payload: bytes, signature: bytes) -> bool:
        try:
            self._identities[identity_index].private.public_key().verify(signature, payload)
            return True
        except Exception:  # noqa: BLE001
            return False

    def handshake(self, payload_size: int = 64) -> HandshakeSample:
        started = time.perf_counter_ns()
        timings: dict[str, float] = {}
        initiator = self._identities[0]
        responder = self._identities[1]

        keygen_started = time.perf_counter_ns()
        initiator_ephemeral = X25519PrivateKey.generate()
        responder_ephemeral = X25519PrivateKey.generate()
        initiator_public = initiator_ephemeral.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        responder_public = responder_ephemeral.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        timings["key_pair_generation"] = _ms(keygen_started)

        offer_fields = {
            "profile": "classical",
            "session_id": f"bench-{os.urandom(6).hex()}",
            "ephemeral_public": _b64(initiator_public),
        }
        offer_payload = _canonical(offer_fields)
        sign_started = time.perf_counter_ns()
        offer_signature = self._sign(0, offer_payload)
        timings["signature_generation"] = timings.get("signature_generation", 0.0) + _ms(sign_started)
        verify_started = time.perf_counter_ns()
        offer_valid = self._verify(0, offer_payload, offer_signature)
        timings["signature_verification"] = _ms(verify_started)
        offer = _canonical({**offer_fields, "signature": _b64(offer_signature)})

        response_fields = {
            "profile": "classical",
            "session_id": offer_fields["session_id"],
            "responder_public": _b64(responder_public),
            "offer_hash": hashlib.sha256(offer).hexdigest(),
        }
        response_payload = _canonical(response_fields)
        sign_started = time.perf_counter_ns()
        response_signature = self._sign(1, response_payload)
        timings["signature_generation"] = timings.get("signature_generation", 0.0) + _ms(sign_started)
        verify_started = time.perf_counter_ns()
        response_valid = self._verify(1, response_payload, response_signature)
        timings["signature_verification"] += _ms(verify_started)
        response = _canonical({**response_fields, "signature": _b64(response_signature)})

        agree_started = time.perf_counter_ns()
        initiator_secret = initiator_ephemeral.exchange(
            X25519PublicKey.from_public_bytes(responder_public)
        )
        responder_secret = responder_ephemeral.exchange(
            X25519PublicKey.from_public_bytes(initiator_public)
        )
        timings["key_agreement"] = _ms(agree_started)

        kdf_started = time.perf_counter_ns()
        key = _derive_key(initiator_secret, offer + response, offer_fields["session_id"])
        peer_key = _derive_key(responder_secret, offer + response, offer_fields["session_id"])
        timings["key_derivation"] = _ms(kdf_started)

        encrypt_started = time.perf_counter_ns()
        nonce = os.urandom(12)
        ciphertext = AESGCM(key).encrypt(nonce, b"\x42" * payload_size, offer + response)
        timings["payload_encryption"] = _ms(encrypt_started)
        decrypt_started = time.perf_counter_ns()
        recovered = AESGCM(peer_key).decrypt(nonce, ciphertext, offer + response)
        timings["payload_decryption"] = _ms(decrypt_started)

        timings["handshake"] = _ms(started)
        raw_key_bytes = len(initiator_public) + len(responder_public)
        raw_signature_bytes = len(offer_signature) + len(response_signature)
        return HandshakeSample(
            timings=timings,
            key=key,
            offer_bytes=len(offer),
            response_bytes=len(response),
            raw_key_bytes=raw_key_bytes,
            raw_signature_bytes=raw_signature_bytes,
            ephemeral_public_bytes=len(initiator_public),
            ephemeral_private_bytes=len(
                initiator_ephemeral.private_bytes(
                    serialization.Encoding.Raw,
                    serialization.PrivateFormat.Raw,
                    serialization.NoEncryption(),
                )
            ),
            authentication_public_bytes=initiator.public_bytes,
            authentication_private_bytes=initiator.private_bytes,
            signature_bytes=len(offer_signature),
            authentication_ok=offer_valid and response_valid,
            session_ok=hmac.compare_digest(initiator_secret, responder_secret)
            and hmac.compare_digest(key, peer_key),
            payload_ok=recovered == b"\x42" * payload_size,
        )


class PQCProfile(_BenchmarkProfile):
    kind = ProfileKind.PQC
    key_establishment = "ML-KEM-768"
    authentication = "ML-DSA-65"

    def __init__(self) -> None:
        super().__init__()
        try:
            self._kem = MLKEMProvider()
            metadata = self._kem.metadata()
            self._kem_private_bytes = int(metadata.secret_key_bytes)
        except Exception as exc:  # noqa: BLE001
            raise BenchmarkUnavailable("ML-KEM-768 provider unavailable") from exc
        import oqs

        self.provider = f"liboqs-python {oqs.oqs_python_version()} / native liboqs {oqs.oqs_version()}"

    def _make_identity(self) -> _Identity:
        private = MLDSASigningKey.generate()
        metadata = private.metadata()
        return _Identity(
            private,
            private.public_key,
            int(metadata["secret_key_bytes"]),
            len(private.public_key),
        )

    def _verify(self, identity_index: int, payload: bytes, signature: bytes) -> bool:
        return verify_signature(self._identities[identity_index].public, payload, signature)

    def handshake(self, payload_size: int = 64) -> HandshakeSample:
        started = time.perf_counter_ns()
        timings: dict[str, float] = {}
        initiator = self._identities[0]
        responder = self._identities[1]
        receiver = self._kem.create_receiver()
        try:
            keygen_started = time.perf_counter_ns()
            kem_public = receiver.generate_keypair()
            timings["key_pair_generation"] = _ms(keygen_started)

            offer_fields = {
                "profile": "pqc",
                "session_id": f"bench-{os.urandom(6).hex()}",
                "kem_public": _b64(kem_public),
            }
            offer_payload = _canonical(offer_fields)
            sign_started = time.perf_counter_ns()
            offer_signature = self._sign(0, offer_payload)
            timings["signature_generation"] = _ms(sign_started)
            verify_started = time.perf_counter_ns()
            offer_valid = self._verify(0, offer_payload, offer_signature)
            timings["signature_verification"] = _ms(verify_started)
            offer = _canonical({**offer_fields, "signature": _b64(offer_signature)})

            encapsulate_started = time.perf_counter_ns()
            encapsulated = self._kem.encapsulate(kem_public)
            timings["encapsulation"] = _ms(encapsulate_started)
            response_fields = {
                "profile": "pqc",
                "session_id": offer_fields["session_id"],
                "kem_ciphertext": _b64(encapsulated.ciphertext),
                "offer_hash": hashlib.sha256(offer).hexdigest(),
            }
            response_payload = _canonical(response_fields)
            sign_started = time.perf_counter_ns()
            response_signature = self._sign(1, response_payload)
            timings["signature_generation"] += _ms(sign_started)
            verify_started = time.perf_counter_ns()
            response_valid = self._verify(1, response_payload, response_signature)
            timings["signature_verification"] += _ms(verify_started)
            response = _canonical({**response_fields, "signature": _b64(response_signature)})

            decapsulate_started = time.perf_counter_ns()
            initiator_secret = receiver.decapsulate(_ub64(response_fields["kem_ciphertext"]))
            timings["decapsulation"] = _ms(decapsulate_started)
            initiator_raw = initiator_secret.reveal()
            responder_raw = encapsulated.shared_secret.reveal()
        finally:
            receiver.close()

        kdf_started = time.perf_counter_ns()
        key = _derive_key(initiator_raw, offer + response, offer_fields["session_id"])
        peer_key = _derive_key(responder_raw, offer + response, offer_fields["session_id"])
        timings["key_derivation"] = _ms(kdf_started)

        encrypt_started = time.perf_counter_ns()
        nonce = os.urandom(12)
        ciphertext = AESGCM(key).encrypt(nonce, b"\x42" * payload_size, offer + response)
        timings["payload_encryption"] = _ms(encrypt_started)
        decrypt_started = time.perf_counter_ns()
        recovered = AESGCM(peer_key).decrypt(nonce, ciphertext, offer + response)
        timings["payload_decryption"] = _ms(decrypt_started)

        timings["handshake"] = _ms(started)
        raw_key_bytes = len(kem_public) + len(encapsulated.ciphertext)
        raw_signature_bytes = len(offer_signature) + len(response_signature)
        return HandshakeSample(
            timings=timings,
            key=key,
            offer_bytes=len(offer),
            response_bytes=len(response),
            raw_key_bytes=raw_key_bytes,
            raw_signature_bytes=raw_signature_bytes,
            ephemeral_public_bytes=len(kem_public),
            ephemeral_private_bytes=self._kem_private_bytes,
            authentication_public_bytes=initiator.public_bytes,
            authentication_private_bytes=initiator.private_bytes,
            signature_bytes=len(offer_signature),
            authentication_ok=offer_valid and response_valid,
            session_ok=hmac.compare_digest(initiator_raw, responder_raw)
            and hmac.compare_digest(key, peer_key),
            payload_ok=recovered == b"\x42" * payload_size,
        )


def _aggregate(
    samples: list[dict[str, float]],
    failed: int,
    include_raw_samples: bool,
) -> dict[str, OperationStats]:
    result: dict[str, OperationStats] = {}
    for name in sorted({key for sample in samples for key in sample}):
        values = [sample[name] for sample in samples if name in sample]
        result[name] = summarize(
            values, failed_samples=failed, include_raw_samples=include_raw_samples
        )
    return result


def _payload_results(
    key: bytes,
    config: Any,
) -> list[PayloadResult]:
    results = []
    for payload_size in config.payload_sizes:
        encryption: list[float] = []
        decryption: list[float] = []
        encryption_failures = 0
        decryption_failures = 0
        ciphertext_size = payload_size + _TAG_BYTES
        for _ in range(config.warmup_iterations):
            nonce = os.urandom(12)
            ciphertext = AESGCM(key).encrypt(nonce, b"\x42" * payload_size, b"payload")
            AESGCM(key).decrypt(nonce, ciphertext, b"payload")
        for _ in range(config.measured_iterations):
            nonce = os.urandom(12)
            try:
                encrypted_started = time.perf_counter_ns()
                ciphertext = AESGCM(key).encrypt(nonce, b"\x42" * payload_size, b"payload")
                encryption.append(_ms(encrypted_started))
            except Exception:  # noqa: BLE001
                encryption_failures += 1
                continue
            try:
                decrypted_started = time.perf_counter_ns()
                recovered = AESGCM(key).decrypt(nonce, ciphertext, b"payload")
                decryption.append(_ms(decrypted_started))
                if recovered != b"\x42" * payload_size:
                    decryption_failures += 1
                ciphertext_size = len(ciphertext)
            except Exception:  # noqa: BLE001
                decryption_failures += 1
        encryption_stats = summarize(
            encryption,
            failed_samples=encryption_failures,
            include_raw_samples=config.include_raw_samples,
        )
        decryption_stats = summarize(
            decryption,
            failed_samples=decryption_failures,
            include_raw_samples=config.include_raw_samples,
        )
        results.append(
            PayloadResult(
                payload_size_bytes=payload_size,
                encryption=encryption_stats,
                decryption=decryption_stats,
                ciphertext_size_bytes=ciphertext_size,
                authentication_tag_bytes=_TAG_BYTES,
                total_encrypted_overhead_bytes=ciphertext_size - payload_size,
                encryption_throughput_mib_s=throughput_mib_s(
                    payload_size, encryption_stats.median
                ),
                decryption_throughput_mib_s=throughput_mib_s(
                    payload_size, decryption_stats.median
                ),
            )
        )
    return results


def run_profile(profile: _BenchmarkProfile, config: Any) -> ProfileResult:
    """Run one profile under the supplied configuration and return actual data."""
    identity_samples, auth_public_size, auth_private_size = profile.prepare(
        samples=min(5, config.measured_iterations)
    )
    cpu_started = time.process_time_ns()
    trace_started = not tracemalloc.is_tracing()
    if trace_started:
        tracemalloc.start()
    else:
        tracemalloc.clear_traces()
    samples: list[HandshakeSample] = []
    failed = 0
    last: HandshakeSample | None = None
    try:
        for _ in range(config.warmup_iterations):
            profile.handshake()
        for _ in range(config.measured_iterations):
            try:
                sample = profile.handshake()
                samples.append(sample)
                last = sample
            except Exception:  # noqa: BLE001
                failed += 1
        if last is None:
            try:
                last = profile.handshake()
            except Exception:  # noqa: BLE001
                last = None
        payloads = _payload_results(last.key, config) if last is not None else []
        _current, peak = tracemalloc.get_traced_memory()
        cpu_time_ms = round((time.process_time_ns() - cpu_started) / 1_000_000, 3)
    finally:
        if trace_started:
            tracemalloc.stop()
        profile.close()

    operations = _aggregate([sample.timings for sample in samples], failed, config.include_raw_samples)
    operations["identity_key_generation"] = summarize(
        identity_samples, failed_samples=0, include_raw_samples=config.include_raw_samples
    )
    if last is None:
        handshake = HandshakeResult(
            authentication_outcome=False,
            session_established=False,
            encrypted_payload_exchange=False,
            messages=0,
            sequential_round_trips=0,
            serialized_bytes=0,
            raw_key_establishment_bytes=0,
            raw_signature_bytes=0,
            serialization_overhead_bytes=0,
        )
        sizes: dict[str, int | None] = {
            "key_establishment_public_key_bytes": None,
            "key_establishment_private_key_bytes": None,
            "authentication_public_key_bytes": auth_public_size,
            "authentication_private_key_bytes": auth_private_size,
            "signature_bytes": None,
            "key_establishment_message_bytes": None,
            "authentication_message_bytes": None,
            "serialized_handshake_bytes": None,
        }
    else:
        raw_total = last.raw_key_bytes + last.raw_signature_bytes
        serialized = last.offer_bytes + last.response_bytes
        payload_ok = bool(payloads) and all(
            item.encryption.failed_samples == 0 and item.decryption.failed_samples == 0
            for item in payloads
        )
        handshake = HandshakeResult(
            authentication_outcome=failed == 0
            and last.authentication_ok
            and all(sample.authentication_ok for sample in samples),
            session_established=failed == 0
            and last.session_ok
            and all(sample.session_ok for sample in samples),
            encrypted_payload_exchange=failed == 0
            and payload_ok
            and last.payload_ok
            and all(sample.payload_ok for sample in samples),
            messages=2,
            sequential_round_trips=1,
            serialized_bytes=serialized,
            raw_key_establishment_bytes=last.raw_key_bytes,
            raw_signature_bytes=last.raw_signature_bytes,
            serialization_overhead_bytes=max(0, serialized - raw_total),
        )
        sizes = {
            "key_establishment_public_key_bytes": last.ephemeral_public_bytes,
            "key_establishment_private_key_bytes": last.ephemeral_private_bytes,
            "authentication_public_key_bytes": last.authentication_public_bytes,
            "authentication_private_key_bytes": last.authentication_private_bytes,
            "signature_bytes": last.signature_bytes,
            "key_establishment_message_bytes": last.raw_key_bytes,
            "authentication_message_bytes": last.raw_signature_bytes,
            "serialized_handshake_bytes": serialized,
        }

    return ProfileResult(
        profile=profile.kind,
        key_establishment=profile.key_establishment,
        authentication=profile.authentication,
        key_derivation="HKDF-SHA256",
        payload_encryption="AES-256-GCM",
        provider=profile.provider,
        operations=operations,
        sizes=sizes,
        handshake=handshake,
        payloads=payloads,
        resources=ResourceUsage(
            cpu_time_ms=cpu_time_ms,
            peak_traced_memory_bytes=peak if last is not None else None,
            measurement_scope="process_time CPU delta and tracemalloc peak while the profile runs",
        ),
    )


__all__ = [
    "BenchmarkUnavailable",
    "ClassicalProfile",
    "HandshakeSample",
    "PQCProfile",
    "run_profile",
]
