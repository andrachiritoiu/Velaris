#!/usr/bin/env python3
"""Reproducible benchmark for the OrbitalShield P4 PQC subsystem.

Measures real ML-KEM-768, ML-DSA-65, HKDF-SHA256, authenticated handshake,
session establishment/rotation, and QKD-to-PQC fallback through the actual
P5 KeyManager and P6 AES-256-GCM implementation.

Method:
  * ``time.perf_counter_ns`` wall-clock samples.
  * 5 warm-up iterations, 100 measured iterations by default.
  * median, mean, p95 (nearest-rank), minimum, maximum, sample count, ns.
  * object sizes are checked against the standardized values; a mismatch
    aborts the run instead of reporting unverified numbers.

Secrets are never printed or written. The JSON result contains only
timings, lengths, and environment/version metadata. QKD is emulated by P5;
these are single-machine lab measurements, not operational satellite
latency. Handshake/session benchmarks use direct in-process transport;
individual crypto primitives are benchmarked separately.

Usage:
    python benchmarks/pqc_benchmark.py
    python benchmarks/pqc_benchmark.py --iterations 20 --warmup 2 \
        --output benchmarks/results/pqc_benchmark.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from itertools import count
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
for _path in (ROOT, BACKEND):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import cryptography  # noqa: E402
import oqs  # noqa: E402

from app.security.authentication import (  # noqa: E402
    MLDSA65_PUBLIC_KEY_BYTES,
    MLDSA65_SECRET_KEY_BYTES,
    MLDSA65_SIGNATURE_BYTES,
    MLDSASigningKey,
    TrustStore,
    verify_signature,
)
from app.security.handshake import HandshakeEndpoint  # noqa: E402
from app.security.key_derivation import (  # noqa: E402
    CommunicationDirection,
    SessionContext,
    derive_session_key,
)
from app.security.pqc import (  # noqa: E402
    MLKEM768_CIPHERTEXT_BYTES,
    MLKEM768_PUBLIC_KEY_BYTES,
    MLKEM768_SECRET_KEY_BYTES,
    MLKEM768_SHARED_SECRET_BYTES,
    MLKEMProvider,
)
from app.security.pqc_provider import PQCKeyProvider, PQCLink  # noqa: E402
from app.security.session import SessionManager  # noqa: E402
from security.encryption import Traffic, frame_header  # noqa: E402
from security.key_manager import KeyManager  # noqa: E402
from security.key_provider import KeySource  # noqa: E402
from security.policies import SecurityPolicy  # noqa: E402
from security.qkd_emulator import QKDLinkConfig  # noqa: E402

LINK_ID = "bench-link"
EP_A = "alice"
EP_B = "bob"
ROUTE_ID = "bench-route"
PROBE_ID = "bench-probe"

# Synthetic inputs only; never written to results.
IKM = bytes(range(32))
SALT = bytes(range(32, 64))
MESSAGE = b"orbital-shield synthetic benchmark payload"
CONTEXT = SessionContext("bench-session", EP_A, EP_B)
DIRECTION = CommunicationDirection.INITIATOR_TO_RESPONDER

RESULT_SCHEMA_VERSION = 1


def summarize(samples: Sequence[int]) -> dict[str, Any]:
    """Return unit-bearing statistics for nanosecond samples."""
    if not samples:
        raise ValueError("samples must not be empty")
    ordered = sorted(int(value) for value in samples)
    count = len(ordered)
    p95_index = max(0, math.ceil(0.95 * count) - 1)
    return {
        "unit": "ns",
        "samples": count,
        "median": float(statistics.median(ordered)),
        "mean": float(statistics.fmean(ordered)),
        "p95": float(ordered[p95_index]),
        "min": int(ordered[0]),
        "max": int(ordered[-1]),
    }


def _measure(
    operation: Callable[[], Any], warmup: int, iterations: int
) -> dict[str, Any]:
    for _ in range(warmup):
        operation()
    samples: list[int] = []
    for _ in range(iterations):
        started = time.perf_counter_ns()
        operation()
        samples.append(time.perf_counter_ns() - started)
    return summarize(samples)


class _Router:
    """In-process direct-call transport for handshake/session benchmarks."""

    def __init__(self) -> None:
        self._managers: dict[str, SessionManager] = {}

    def register(self, manager: SessionManager) -> None:
        self._managers[manager.local_identity] = manager

    def request_handshake(self, peer_id: str, offer: Any) -> Any:
        return self._managers[peer_id].accept_offer(offer)

    def deliver_confirmation(self, peer_id: str, confirmation: Any) -> None:
        self._managers[peer_id].receive_confirmation(confirmation)


def _environment() -> dict[str, Any]:
    return {
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "cpu_count": os.cpu_count(),
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "liboqs_python_version": oqs.oqs_python_version(),
        "liboqs_version": oqs.oqs_version(),
        "cryptography_version": cryptography.__version__,
    }


def _size_entry(observed: int, expected: int) -> dict[str, Any]:
    verified = observed == expected
    if not verified:
        raise RuntimeError(
            f"Object size mismatch: expected {expected}, observed {observed}"
        )
    return {"unit": "bytes", "bytes": observed, "expected": expected,
            "verified": True}


def run_benchmark(
    *,
    warmup: int = 5,
    iterations: int = 100,
    link_id: str = LINK_ID,
) -> dict[str, Any]:
    """Run all benchmarks and return a JSON-serializable result."""
    if warmup < 0:
        raise ValueError("warmup must be >= 0")
    if iterations < 1:
        raise ValueError("iterations must be >= 1")

    provider = MLKEMProvider()
    results: dict[str, dict[str, Any]] = {}
    object_sizes: dict[str, dict[str, Any]] = {}

    with MLDSASigningKey.generate() as alice_key, (
        MLDSASigningKey.generate()
    ) as bob_key:
        trust_a = TrustStore({EP_B: bob_key.public_key})
        trust_b = TrustStore({EP_A: alice_key.public_key})

        # --- ML-KEM-768 ---------------------------------------------------
        with provider.create_receiver() as receiver:
            public_key = receiver.generate_keypair()
            receiver_metadata = provider.metadata()

            def kem_keygen() -> None:
                with provider.create_receiver() as fresh:
                    fresh.generate_keypair()

            results["mlkem_768_keygen"] = _measure(
                kem_keygen, warmup, iterations
            )
            results["mlkem_768_encapsulation"] = _measure(
                lambda: provider.encapsulate(public_key), warmup, iterations
            )

            ciphertexts = [
                provider.encapsulate(public_key).ciphertext
                for _ in range(warmup + iterations)
            ]
            ciphertext_iter = iter(ciphertexts)
            results["mlkem_768_decapsulation"] = _measure(
                lambda: receiver.decapsulate(next(ciphertext_iter)),
                warmup,
                iterations,
            )

            sample_ct = ciphertexts[0]
            sample_ss = receiver.decapsulate(sample_ct)
            object_sizes["mlkem_768_public_key"] = _size_entry(
                len(public_key), MLKEM768_PUBLIC_KEY_BYTES
            )
            object_sizes["mlkem_768_secret_key"] = _size_entry(
                int(receiver_metadata.secret_key_bytes),
                MLKEM768_SECRET_KEY_BYTES,
            )
            object_sizes["mlkem_768_ciphertext"] = _size_entry(
                len(sample_ct), MLKEM768_CIPHERTEXT_BYTES
            )
            object_sizes["mlkem_768_shared_secret"] = _size_entry(
                len(sample_ss), MLKEM768_SHARED_SECRET_BYTES
            )

        # --- ML-DSA-65 ----------------------------------------------------
        def mldsa_keygen() -> None:
            with MLDSASigningKey.generate():
                pass

        results["mldsa_65_keygen"] = _measure(
            mldsa_keygen, warmup, iterations
        )
        signature = alice_key.sign(MESSAGE)
        results["mldsa_65_sign"] = _measure(
            lambda: alice_key.sign(MESSAGE), warmup, iterations
        )
        results["mldsa_65_verify"] = _measure(
            lambda: verify_signature(
                alice_key.public_key, MESSAGE, signature
            ),
            warmup,
            iterations,
        )
        mldsa_metadata = alice_key.metadata()
        object_sizes["mldsa_65_public_key"] = _size_entry(
            len(alice_key.public_key), MLDSA65_PUBLIC_KEY_BYTES
        )
        object_sizes["mldsa_65_secret_key"] = _size_entry(
            cast(int, mldsa_metadata["secret_key_bytes"]),
            MLDSA65_SECRET_KEY_BYTES,
        )
        object_sizes["mldsa_65_signature"] = _size_entry(
            len(signature), MLDSA65_SIGNATURE_BYTES
        )

        # --- HKDF-SHA256 --------------------------------------------------
        hkdf_key = derive_session_key(
            IKM, SALT, CONTEXT, DIRECTION
        )
        results["hkdf_sha256_derive"] = _measure(
            lambda: derive_session_key(IKM, SALT, CONTEXT, DIRECTION),
            warmup,
            iterations,
        )
        object_sizes["hkdf_sha256_output"] = _size_entry(
            len(hkdf_key), 32
        )
        object_sizes["hkdf_sha256_salt"] = _size_entry(
            len(SALT), 32
        )

        # --- Authenticated handshake and transmission sizes ---------------
        session_counter = count()

        def handshake_once() -> None:
            endpoint_a = HandshakeEndpoint(EP_A, alice_key, trust_a)
            endpoint_b = HandshakeEndpoint(EP_B, bob_key, trust_b)
            try:
                offer = endpoint_a.create_offer(
                    f"bench-handshake-{next(session_counter)}",
                    EP_B,
                    link_id=link_id,
                )
                response = endpoint_b.accept_offer(offer)
                pending = endpoint_a.finalize_handshake(response)
                endpoint_b.confirm_session(pending.confirmation)
                pending.activate()
            finally:
                endpoint_a.close()
                endpoint_b.close()

        results["authenticated_handshake"] = _measure(
            handshake_once, warmup, iterations
        )

        size_a = HandshakeEndpoint(EP_A, alice_key, trust_a)
        size_b = HandshakeEndpoint(EP_B, bob_key, trust_b)
        try:
            size_offer = size_a.create_offer(
                "bench-size-handshake", EP_B, link_id=link_id
            )
            size_response = size_b.accept_offer(size_offer)
            size_pending = size_a.finalize_handshake(size_response)
            size_b.confirm_session(size_pending.confirmation)
            size_pending.activate()
        finally:
            size_a.close()
            size_b.close()

        transmission_sizes = {
            "unit": "bytes",
            "offer_payload": len(size_offer.payload),
            "offer_signature": len(size_offer.signature),
            "response_payload": len(size_response.payload),
            "response_signature": len(size_response.signature),
            "confirmation_mac": len(size_pending.confirmation.mac),
            "transcript_hash": len(
                size_pending.confirmation.transcript_hash
            ),
            "total_handshake": (
                len(size_offer.payload)
                + len(size_offer.signature)
                + len(size_response.payload)
                + len(size_response.signature)
                + len(size_pending.confirmation.mac)
            ),
        }

        # --- Session establishment / rotation -----------------------------
        router = _Router()
        session_endpoint_a = HandshakeEndpoint(EP_A, alice_key, trust_a)
        session_endpoint_b = HandshakeEndpoint(EP_B, bob_key, trust_b)
        manager_a = SessionManager(
            session_endpoint_a, router, ttl_seconds=3600.0
        )
        manager_b = SessionManager(
            session_endpoint_b, router, ttl_seconds=3600.0
        )
        router.register(manager_a)
        router.register(manager_b)
        try:
            results["session_establishment"] = _measure(
                lambda: manager_a.establish(EP_B, link_id=link_id),
                warmup,
                iterations,
            )

            current = manager_a.establish(EP_B, link_id=link_id)

            def rotate_once() -> None:
                nonlocal current
                current = manager_a.rotate(current.session_id)

            results["session_rotation"] = _measure(
                rotate_once, warmup, iterations
            )

            # --- QKD-to-PQC fallback through P5/P6 ------------------------
            link = PQCLink(link_id, EP_A, EP_B)
            provider_a = PQCKeyProvider(EP_A, manager_a, [link])
            provider_b = PQCKeyProvider(EP_B, manager_b, [link])
            km_a = KeyManager(provider_a)
            km_b = KeyManager(provider_b)
            qkd_config = QKDLinkConfig(
                link_id=link_id,
                endpoint_a=EP_A,
                endpoint_b=EP_B,
                seed=7,
            )
            km_a.register_link(qkd_config)
            km_b.register_link(qkd_config)

            phases = {
                "fallback_key_issue": [],
                "peer_key_retrieval": [],
                "aes_gcm_delivery": [],
            }
            totals: list[int] = []

            def fallback_once() -> None:
                p5_session = km_a.open_session(
                    link_id, EP_A, SecurityPolicy.QKD_PREFERRED
                )
                started = time.perf_counter_ns()
                key, decision = km_a.request_key(p5_session, EP_A)
                after_issue = time.perf_counter_ns()
                peer = km_b.peer_key(
                    link_id,
                    key.key_id,
                    EP_B,
                    KeySource.PQC,
                    key.handshake,
                )
                after_peer = time.perf_counter_ns()
                traffic = Traffic.from_traffic_keys(
                    key.key, peer.key
                )
                sequence, body = traffic.sender.seal(
                    MESSAGE,
                    route_id=ROUTE_ID,
                    probe_id=PROBE_ID,
                    session_id=key.key_id,
                )
                aad = frame_header(
                    ROUTE_ID, PROBE_ID, key.key_id, sequence
                )
                delivered = traffic.receiver.accept(sequence, body, aad)
                finished = time.perf_counter_ns()
                if (
                    delivered != MESSAGE
                    or not decision.is_fallback
                    or key.source is not KeySource.PQC
                ):
                    raise RuntimeError("fallback validation failed")
                phases["fallback_key_issue"].append(
                    after_issue - started
                )
                phases["peer_key_retrieval"].append(
                    after_peer - after_issue
                )
                phases["aes_gcm_delivery"].append(
                    finished - after_peer
                )
                totals.append(finished - started)

            for _ in range(warmup):
                fallback_once()
            phases = {name: [] for name in phases}
            totals = []
            for _ in range(iterations):
                fallback_once()

            fallback = {
                "recovery": summarize(totals),
                "phases": {
                    name: summarize(samples)
                    for name, samples in phases.items()
                },
                "qkd_state": "unavailable (empty emulated P5 pool)",
                "key_source": KeySource.PQC.value,
                "payload_verified": True,
                "note": (
                    "Measured from QKD availability detection through "
                    "P6 AES-GCM authentication and payload validation."
                ),
            }
        finally:
            for manager in (manager_a, manager_b):
                for metadata in manager.list_sessions():
                    manager.close(metadata.session_id)
            session_endpoint_a.close()
            session_endpoint_b.close()

    generated = datetime.now(timezone.utc).isoformat()
    return {
        "schema_version": RESULT_SCHEMA_VERSION,
        "generated_at_utc": generated,
        "environment": _environment(),
        "config": {
            "warmup_iterations": warmup,
            "measured_iterations": iterations,
            "timer": "time.perf_counter_ns",
            "link_id": link_id,
            "transport": "in-process direct calls (no network)",
            "qkd": "emulated BB84 by P5 (not physical QKD)",
        },
        "object_sizes": object_sizes,
        "transmission_sizes": transmission_sizes,
        "benchmarks": results,
        "fallback": fallback,
        "notes": [
            "All times are nanosecond wall-clock samples on one machine.",
            "Crypto primitives are benchmarked separately from the full "
            "handshake; in-process transport overhead is Python dispatch.",
            "QKD is emulated by P5; results are not operational satellite "
            "performance.",
            "No key material, ciphertext, or secret is recorded.",
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark the OrbitalShield PQC subsystem."
    )
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "benchmarks" / "results" / "pqc_benchmark.json",
    )
    args = parser.parse_args(argv)

    result = run_benchmark(
        warmup=args.warmup, iterations=args.iterations
    )
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Benchmark results: {output}")
    print(
        f"Iterations: {args.iterations}, warmup: {args.warmup}, "
        f"liboqs {result['environment']['liboqs_version']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
