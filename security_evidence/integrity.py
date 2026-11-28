"""Canonical report serialization and digest verification.

The digest is an integrity check over the canonical JSON content. It is not a
digital signature and is intentionally described that way in the report.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Mapping
from typing import Any

from .models import SecurityReport


def _canonical_mapping(report: Mapping[str, Any]) -> bytes:
    content = {key: value for key, value in report.items() if key != "digest"}
    return json.dumps(
        content,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("ascii")


def canonical_bytes(report: SecurityReport) -> bytes:
    return _canonical_mapping(report.model_dump(mode="json", exclude={"digest"}))


def compute_digest(report: SecurityReport) -> str:
    return hashlib.sha256(canonical_bytes(report)).hexdigest()


def with_digest(report: SecurityReport) -> SecurityReport:
    digest = compute_digest(report)
    return report.model_copy(update={"digest": digest})


def verify_digest(report: SecurityReport | Mapping[str, Any]) -> bool:
    """Recompute the SHA-256 digest and compare it to the report's value."""
    if isinstance(report, SecurityReport):
        expected = report.digest
        document = report.model_dump(mode="json")
    else:
        expected = report.get("digest")
        document = dict(report)
    if not isinstance(expected, str) or len(expected) != 64:
        return False
    try:
        observed = hashlib.sha256(_canonical_mapping(document)).hexdigest()
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(observed, expected)


__all__ = [
    "canonical_bytes",
    "compute_digest",
    "verify_digest",
    "with_digest",
]
