"""Small, dependency-light projections of a stored benchmark result.

This module intentionally does not import the benchmark runner or native
providers. It is safe to use from the P4-14 evidence service when the
benchmark package is present but its runtime dependencies are not.
"""

from __future__ import annotations

from typing import Any


def _median(document: dict[str, Any], profile: str) -> float | None:
    try:
        value = document[profile]["operations"]["handshake"]["median"]
    except (KeyError, TypeError):
        return None
    return float(value) if isinstance(value, (int, float)) else None


def _handshake_bytes(document: dict[str, Any], profile: str) -> int | None:
    try:
        value = document[profile]["handshake"]["serialized_bytes"]
    except (KeyError, TypeError):
        return None
    return int(value) if isinstance(value, int) else None


def summary_from_document(document: dict[str, Any]) -> dict[str, Any] | None:
    """Return non-sensitive benchmark evidence, or None if the document is malformed."""
    if not isinstance(document, dict):
        return None
    benchmark_id = document.get("benchmark_id")
    generated_at = document.get("generated_at")
    if not isinstance(benchmark_id, str) or not isinstance(generated_at, str):
        return None
    migration = document.get("migration")
    outcome = migration.get("outcome") if isinstance(migration, dict) else None
    config = document.get("config") if isinstance(document.get("config"), dict) else {}
    return {
        "benchmark_id": benchmark_id,
        "generated_at": generated_at,
        "schema_version": document.get("schema_version"),
        "classical_handshake_median_ms": _median(document, "classical"),
        "pqc_handshake_median_ms": _median(document, "pqc"),
        "classical_handshake_bytes": _handshake_bytes(document, "classical"),
        "pqc_handshake_bytes": _handshake_bytes(document, "pqc"),
        "measured_iterations": config.get("measured_iterations"),
        "warmup_iterations": config.get("warmup_iterations"),
        "migration_outcome": outcome,
        "note": (
            "Local measured performance evidence only; it is not a production-readiness "
            "assessment and does not include network measurements."
        ),
    }


__all__ = ["summary_from_document"]
