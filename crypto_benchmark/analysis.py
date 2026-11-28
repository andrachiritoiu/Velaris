"""Derived comparisons, network modelling, and migration assessment."""

from __future__ import annotations

from .models import (
    BenchmarkConfig,
    ComparableMetric,
    MigrationAssessment,
    NetworkResult,
    PayloadComparison,
    ProfileResult,
)
from .stats import compare, transmission_ms


def _operation_median(profile: ProfileResult, name: str) -> float | None:
    operation = profile.operations.get(name)
    return None if operation is None else operation.median


def _operation_p95(profile: ProfileResult, name: str) -> float | None:
    operation = profile.operations.get(name)
    return None if operation is None else operation.p95


def comparisons(classical: ProfileResult, pqc: ProfileResult) -> list[ComparableMetric]:
    """Compare shared operations and sizes without inventing missing values."""
    metrics: list[ComparableMetric] = []
    for name, label, unit in [
        ("handshake", "handshake median", "ms"),
        ("identity_key_generation", "authentication key-pair generation median", "ms"),
        ("key_pair_generation", "key-establishment key-pair generation median", "ms"),
        ("signature_generation", "signature generation median", "ms"),
        ("signature_verification", "signature verification median", "ms"),
        ("key_derivation", "HKDF-SHA256 derivation median", "ms"),
    ]:
        metrics.append(
            compare(
                label,
                unit,  # type: ignore[arg-type]
                _operation_median(classical, name),
                _operation_median(pqc, name),
            )
        )
    metrics.append(
        compare(
            "handshake p95",
            "ms",  # type: ignore[arg-type]
            _operation_p95(classical, "handshake"),
            _operation_p95(pqc, "handshake"),
        )
    )
    metrics.append(
        compare(
            "classical key agreement",
            "ms",  # type: ignore[arg-type]
            _operation_median(classical, "key_agreement"),
            None,
        )
    )
    metrics.append(
        compare(
            "ML-KEM encapsulation",
            "ms",  # type: ignore[arg-type]
            None,
            _operation_median(pqc, "encapsulation"),
        )
    )
    metrics.append(
        compare(
            "ML-KEM decapsulation",
            "ms",  # type: ignore[arg-type]
            None,
            _operation_median(pqc, "decapsulation"),
        )
    )
    for metric, key, unit in [
        ("serialized handshake bytes", "serialized_handshake_bytes", "bytes"),
        ("key-establishment message bytes", "key_establishment_message_bytes", "bytes"),
        ("authentication message bytes", "authentication_message_bytes", "bytes"),
        ("key-establishment public key bytes", "key_establishment_public_key_bytes", "bytes"),
        ("key-establishment private key bytes", "key_establishment_private_key_bytes", "bytes"),
        ("authentication public key bytes", "authentication_public_key_bytes", "bytes"),
        ("authentication private key bytes", "authentication_private_key_bytes", "bytes"),
        ("signature bytes", "signature_bytes", "bytes"),
    ]:
        metrics.append(
            compare(
                metric,
                unit,  # type: ignore[arg-type]
                classical.sizes.get(key),
                pqc.sizes.get(key),
            )
        )
    return metrics


def payload_comparisons(
    classical: ProfileResult, pqc: ProfileResult
) -> list[PayloadComparison]:
    classical_by_size = {item.payload_size_bytes: item for item in classical.payloads}
    pqc_by_size = {item.payload_size_bytes: item for item in pqc.payloads}
    results = []
    for size in sorted(set(classical_by_size) & set(pqc_by_size)):
        c = classical_by_size[size]
        p = pqc_by_size[size]
        results.append(
            PayloadComparison(
                payload_size_bytes=size,
                encryption_time=compare(
                    "payload encryption median",
                    "ms",  # type: ignore[arg-type]
                    c.encryption.median,
                    p.encryption.median,
                ),
                decryption_time=compare(
                    "payload decryption median",
                    "ms",  # type: ignore[arg-type]
                    c.decryption.median,
                    p.decryption.median,
                ),
                encryption_throughput=compare(
                    "encryption throughput",
                    "MiB/s",  # type: ignore[arg-type]
                    c.encryption_throughput_mib_s,
                    p.encryption_throughput_mib_s,
                ),
                decryption_throughput=compare(
                    "decryption throughput",
                    "MiB/s",  # type: ignore[arg-type]
                    c.decryption_throughput_mib_s,
                    p.decryption_throughput_mib_s,
                ),
                ciphertext_size=compare(
                    "ciphertext bytes",
                    "bytes",  # type: ignore[arg-type]
                    c.ciphertext_size_bytes,
                    p.ciphertext_size_bytes,
                ),
                encrypted_overhead=compare(
                    "encryption overhead bytes",
                    "bytes",  # type: ignore[arg-type]
                    c.total_encrypted_overhead_bytes,
                    p.total_encrypted_overhead_bytes,
                ),
            )
        )
    return results


def network_results(
    config: BenchmarkConfig, classical: ProfileResult, pqc: ProfileResult
) -> list[NetworkResult]:
    """Model serialization and one round trip separately from measured crypto."""
    results: list[NetworkResult] = []
    for scenario in config.scenarios:
        for profile in (classical, pqc):
            handshake_bytes = profile.handshake.serialized_bytes
            transmission = transmission_ms(handshake_bytes, scenario.bandwidth_mbps)
            crypto_median = _operation_median(profile, "handshake")
            modeled = (
                None
                if transmission is None or crypto_median is None
                else crypto_median + transmission + scenario.round_trip_ms
            )
            results.append(
                NetworkResult(
                    scenario=scenario.name,
                    profile=profile.profile,
                    transmission_ms=transmission,
                    modeled_handshake_latency_ms=modeled,
                    handshake_bytes=handshake_bytes,
                    sequential_round_trips=profile.handshake.sequential_round_trips,
                    packet_loss_modeled=False,
                    assumptions=[
                        f"Scenario is illustrative: {scenario.description}.",
                        f"Transmission uses {scenario.bandwidth_mbps:g} Mbps with no protocol overhead.",
                        f"One sequential round trip adds {scenario.round_trip_ms:g} ms propagation.",
                        "Measured local cryptographic handshake median is added once.",
                        "Packet loss, jitter, retransmission, queueing, and contention are not modeled.",
                    ],
                )
            )
    return results


def migration_assessment(
    config: BenchmarkConfig,
    classical: ProfileResult,
    pqc: ProfileResult,
) -> MigrationAssessment:
    classical_ms = _operation_median(classical, "handshake")
    pqc_ms = _operation_median(pqc, "handshake")
    additional_ms = (
        None if classical_ms is None or pqc_ms is None else pqc_ms - classical_ms
    )
    additional_bytes = pqc.handshake.serialized_bytes - classical.handshake.serialized_bytes
    relative_ms = (
        None
        if additional_ms is None or classical_ms in (None, 0)
        else additional_ms / classical_ms * 100
    )
    relative_bytes = (
        None
        if classical.handshake.serialized_bytes == 0
        else additional_bytes / classical.handshake.serialized_bytes * 100
    )
    thresholds = {
        "max_additional_handshake_ms": config.max_additional_handshake_ms,
        "max_handshake_bytes": config.max_handshake_bytes,
    }
    configured = [value for value in thresholds.values() if value is not None]
    if not configured or additional_ms is None:
        outcome = "informational"
    elif (
        config.max_additional_handshake_ms is not None
        and additional_ms is not None
        and additional_ms > config.max_additional_handshake_ms
    ) or (
        config.max_handshake_bytes is not None
        and pqc.handshake.serialized_bytes > config.max_handshake_bytes
    ):
        outcome = "exceeds_threshold"
    else:
        outcome = "within_threshold"
    notes = [
        "Thresholds are optional demonstration inputs; this assessment is not a production-readiness decision.",
        "Latency and byte differences are measured on the current machine and do not include network effects.",
        "A within-threshold result does not establish security, operational suitability, or certification.",
    ]
    if not configured:
        notes.insert(0, "No acceptance thresholds were supplied, so the outcome is informational.")
    return MigrationAssessment(
        outcome=outcome,
        additional_handshake_ms=additional_ms,
        additional_handshake_bytes=additional_bytes,
        relative_handshake_latency_percent=relative_ms,
        relative_handshake_bytes_percent=relative_bytes,
        thresholds=thresholds,
        notes=notes,
    )


__all__ = [
    "comparisons",
    "migration_assessment",
    "network_results",
    "payload_comparisons",
]
