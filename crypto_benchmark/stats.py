"""Statistics and comparison helpers for benchmark results."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence

from .models import ComparableMetric, OperationStats


def percentile_nearest_rank(values: Sequence[float], percent: float) -> float:
    """Return the nearest-rank percentile (p95 index = ceil(0.95*n)-1)."""
    if not values:
        raise ValueError("percentile requires at least one value")
    if not 0 < percent <= 100:
        raise ValueError("percent must be in (0, 100]")
    ordered = sorted(values)
    index = max(0, math.ceil(percent / 100 * len(ordered)) - 1)
    return float(ordered[index])


def summarize(
    samples: Sequence[float],
    *,
    failed_samples: int = 0,
    include_raw_samples: bool = False,
) -> OperationStats:
    """Aggregate actual nanosecond-derived millisecond samples."""
    values = [float(item) for item in samples if math.isfinite(item) and item >= 0]
    if len(values) != len(samples):
        raise ValueError("samples must be finite and non-negative")
    if not values:
        return OperationStats(
            samples=0,
            failed_samples=failed_samples,
            sample_count=0,
            samples_exported=[] if include_raw_samples else None,
        )
    count = len(values)
    return OperationStats(
        samples=count,
        failed_samples=failed_samples,
        minimum=min(values),
        maximum=max(values),
        mean=statistics.fmean(values),
        median=statistics.median(values),
        standard_deviation=statistics.stdev(values) if count > 1 else 0.0,
        p95=percentile_nearest_rank(values, 95),
        p99=percentile_nearest_rank(values, 99) if count >= 100 else None,
        sample_count=count,
        samples_exported=[round(item, 6) for item in values] if include_raw_samples else None,
    )


def compare(
    metric: str,
    unit: str,
    classical: float | int | None,
    pqc: float | int | None,
) -> ComparableMetric:
    """Calculate absolute difference, relative overhead and performance ratio."""
    c = None if classical is None else float(classical)
    p = None if pqc is None else float(pqc)
    difference = None if c is None or p is None else p - c
    relative = None if difference is None or c in (None, 0) else difference / c * 100
    ratio = None if p is None or c in (None, 0) else p / c
    return ComparableMetric(
        metric=metric,
        unit=unit,  # type: ignore[arg-type]
        classical=c,
        pqc=p,
        absolute_difference=difference,
        relative_overhead_percent=relative,
        ratio=ratio,
    )


def transmission_ms(size_bytes: int, bandwidth_mbps: float) -> float | None:
    """Model serialization/transmission time; this is not propagation latency."""
    if size_bytes < 0 or bandwidth_mbps <= 0:
        return None
    return size_bytes * 8 / (bandwidth_mbps * 1_000_000) * 1000


def throughput_mib_s(payload_bytes: int, median_ms: float | None) -> float | None:
    if median_ms is None or median_ms <= 0:
        return None
    return payload_bytes / (median_ms / 1000) / (1024 * 1024)


__all__ = ["compare", "percentile_nearest_rank", "summarize", "throughput_mib_s", "transmission_ms"]
