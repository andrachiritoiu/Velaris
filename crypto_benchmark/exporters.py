"""JSON and CSV exports of one benchmark result."""

from __future__ import annotations

import csv
import io
import json

from .models import BenchmarkResult

CSV_FIELDS = [
    "section",
    "profile",
    "metric",
    "payload_size_bytes",
    "value",
    "minimum",
    "maximum",
    "mean",
    "median",
    "p95",
    "p99",
    "classical",
    "pqc",
    "unit",
    "absolute_difference",
    "relative_overhead_percent",
    "ratio",
    "samples",
    "failed_samples",
    "note",
]


def export_json(result: BenchmarkResult) -> bytes:
    return (
        json.dumps(
            result.model_dump(mode="json"),
            indent=2,
            sort_keys=True,
            ensure_ascii=True,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _row(**values: object) -> dict[str, object]:
    return {field: "" for field in CSV_FIELDS} | {
        key: ("" if value is None else value) for key, value in values.items()
    }


def export_csv(result: BenchmarkResult) -> bytes:
    """One tidy CSV; each row names its section so it can be filtered or charted."""
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()

    for metric in result.comparisons:
        writer.writerow(
            _row(
                section="comparison",
                metric=metric.metric,
                classical=metric.classical,
                pqc=metric.pqc,
                unit=metric.unit,
                absolute_difference=metric.absolute_difference,
                relative_overhead_percent=metric.relative_overhead_percent,
                ratio=metric.ratio,
            )
        )

    for payload in result.payload_comparisons:
        for label, metric in (
            ("encryption_time", payload.encryption_time),
            ("decryption_time", payload.decryption_time),
            ("encryption_throughput", payload.encryption_throughput),
            ("decryption_throughput", payload.decryption_throughput),
            ("ciphertext_size", payload.ciphertext_size),
            ("encrypted_overhead", payload.encrypted_overhead),
        ):
            writer.writerow(
                _row(
                    section="payload",
                    metric=label,
                    payload_size_bytes=payload.payload_size_bytes,
                    classical=metric.classical,
                    pqc=metric.pqc,
                    unit=metric.unit,
                    absolute_difference=metric.absolute_difference,
                    relative_overhead_percent=metric.relative_overhead_percent,
                    ratio=metric.ratio,
                )
            )

    for profile in (result.classical, result.pqc):
        for metric, operation in sorted(profile.operations.items()):
            writer.writerow(
                _row(
                    section="operation",
                    profile=profile.profile.value,
                    metric=metric,
                    value=operation.median,
                    minimum=operation.minimum,
                    maximum=operation.maximum,
                    mean=operation.mean,
                    median=operation.median,
                    p95=operation.p95,
                    p99=operation.p99,
                    unit=operation.unit,
                    samples=operation.samples,
                    failed_samples=operation.failed_samples,
                    note="median in value; all statistics in their columns",
                )
            )

    for network in result.network:
        writer.writerow(
            _row(
                section="network",
                profile=network.profile.value,
                metric="transmission",
                value=network.transmission_ms,
                unit="ms",
                note=network.scenario,
            )
        )
        writer.writerow(
            _row(
                section="network",
                profile=network.profile.value,
                metric="modeled_handshake_latency",
                value=network.modeled_handshake_latency_ms,
                unit="ms",
                note=network.scenario,
            )
        )

    migration = result.migration
    for metric, value, unit in (
        ("additional_handshake_ms", migration.additional_handshake_ms, "ms"),
        ("additional_handshake_bytes", migration.additional_handshake_bytes, "bytes"),
        (
            "relative_handshake_latency_percent",
            migration.relative_handshake_latency_percent,
            "percent",
        ),
        (
            "relative_handshake_bytes_percent",
            migration.relative_handshake_bytes_percent,
            "percent",
        ),
    ):
        writer.writerow(
            _row(
                section="migration",
                metric=metric,
                value=value,
                unit=unit,
                note=migration.outcome,
            )
        )

    return buffer.getvalue().encode("utf-8")


__all__ = ["CSV_FIELDS", "export_csv", "export_json"]
