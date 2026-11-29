"""Provenance records for the EU space data used by the lab.

Galileo is a real, cached, checksum-verified IGS/BKG broadcast navigation file.
The timing-site verdicts derived from it are REAL_RECORDED input plus a derived
visibility/health calculation. Copernicus is metadata-only context: the UI
queries the Copernicus Data Space STAC catalogue for a recent Sentinel-2 scene,
but no Copernicus variable enters route eligibility or cryptography.
"""

from __future__ import annotations

from pathlib import Path

from .galileo_cache import read_cached_nav
from .pipeline import DEFAULT_GALILEO_DIR

_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _galileo_dir(directory: Path) -> Path:
    return directory if directory.is_absolute() else _PROJECT_ROOT / directory


def galileo_provenance(galileo_dir: Path = DEFAULT_GALILEO_DIR) -> dict[str, object]:
    """Real cached Galileo source, or an explicit unavailable record."""
    cached = read_cached_nav(_galileo_dir(galileo_dir))
    record: dict[str, object] = {
        "source": "Galileo",
        "service": "Positioning, Navigation & Timing",
        "status": cached.status.value,
        "classification": "REAL_RECORDED" if cached.provenance else "UNAVAILABLE",
        "simulated": False,
        "derivation": (
            "Derived from the real recorded broadcast ephemeris: constellation health, "
            "broadcast-ephemeris ECEF geometry, per-site visibility and TimingAssessment."
        ),
        "used_in_assessment": True,
        "parameters": (
            "Galileo broadcast ephemeris (E1B/E5b I/NAV), SV health, SISA; "
            "per-site 10° elevation mask and usable-SV visibility"
        ),
        "processing": (
            "RINEX parse → SHA-256 cache verification → constellation health → "
            "broadcast-ephemeris ECEF geometry → per-site usable-SV visibility → "
            "TimingAssessment → P2 gateway/timing status"
        ),
        "modules": ["space.galileo", "space.galileo_cache", "space.geometry", "space.pipeline", "graph.p1_adapter"],
        "impact": (
            "A non-VERIFIED timing site marks its gateways DEGRADED, which can exclude routes "
            "from recovery eligibility. It does not determine whether a channel is encrypted."
        ),
        "reason": cached.reason,
    }
    if cached.provenance is not None:
        record.update({
            "dataset": cached.provenance.file_name,
            "source_url": cached.provenance.source_url,
            "source_archive": cached.provenance.source_archive,
            "retrieved_at": cached.provenance.retrieved_at,
            "sha256": cached.provenance.sha256,
            "label": cached.provenance.label.value,
        })
    else:
        record.update({
            "dataset": "No verified cached Galileo navigation file",
            "source_url": None,
            "source_archive": None,
            "retrieved_at": None,
            "sha256": None,
            "label": None,
        })
    return record


def copernicus_provenance() -> dict[str, object]:
    """Metadata-only Copernicus integration. Never presented as an assessment input."""
    return {
        "source": "Copernicus",
        "service": "Earth Observation",
        "status": "NOT_QUERIED",
        "status_note": "The report records the integration, not a live CDSE result; GET /api/space/copernicus reports the current source status.",
        "classification": "METADATA_ONLY",
        "simulated": False,
        "derivation": "No derived security value; scene metadata is context only.",
        "used_in_assessment": False,
        "dataset": "Sentinel-2 L2A scene metadata (Copernicus Data Space Ecosystem)",
        "source_url": "https://dataspace.copernicus.eu/",
        "parameters": "scene identifier, collection, acquisition time, footprint, cloud cover, thumbnail",
        "processing": "STAC catalogue search via /api/space/copernicus; no imagery or environmental variable is consumed",
        "modules": ["api/space.py", "p7-dashboard EU Space Data panel", "p7-dashboard/src/globe/euSpace.js"],
        "impact": "Environmental context only. No effect on route eligibility or cryptographic assessment.",
    }


def data_provenance() -> list[dict[str, object]]:
    return [galileo_provenance(), copernicus_provenance()]
