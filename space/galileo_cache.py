"""Cached Galileo nav file reader (I/O only). Never raises: failures yield UNKNOWN."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from graph.constants import TimingStatus
from space.galileo import CachedNav, Provenance


def _fail(reason: str, prov: Provenance | None = None) -> CachedNav:
    return CachedNav(text=None, provenance=prov, status=TimingStatus.UNKNOWN, reason=reason)


def read_cached_nav(directory: Path) -> CachedNav:
    try:
        prov = Provenance.model_validate(
            json.loads((directory / "provenance.json").read_text(encoding="utf-8"))
        )
    except Exception as exc:  # noqa: BLE001
        return _fail(f"provenance unreadable: {exc}")
    try:
        raw = (directory / prov.file_name).read_bytes()
    except Exception as exc:  # noqa: BLE001
        return _fail(f"data file unreadable: {exc}", prov)
    if hashlib.sha256(raw).hexdigest() != prov.sha256.lower():
        return _fail("sha256 mismatch between cached file and provenance", prov)
    try:
        text = gzip.decompress(raw).decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return _fail(f"gzip decompress failed: {exc}", prov)
    return CachedNav(text=text, provenance=prov, status=TimingStatus.VERIFIED,
                     reason="cache verified (sha256 match)")
