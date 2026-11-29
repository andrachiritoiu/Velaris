"""EU space data endpoints: real Galileo timing provenance and Copernicus metadata context.

Galileo is read from the SHA-256 verified cache used by the P2 timing assessment.
Copernicus is a live metadata query against the Copernicus Data Space Ecosystem
STAC catalogue. It is context only: no Copernicus value enters route eligibility
or any cryptographic result. When a source is unavailable the endpoint says so;
it never substitutes invented data.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import APIRouter

from graph.constants import NodeStatus, TimingStatus
from graph.incidents import apply_timing_assessment, initial_state
from graph.loader import load_topology
from models.topology import ContractModel
from space.galileo import assess_constellation, assess_timing_sites, parse_galileo_nav
from space.galileo_cache import read_cached_nav
from space.geometry import visible_usable
from space.pipeline import DEFAULT_EPOCH, DEFAULT_GALILEO_DIR
from space.provenance import galileo_provenance

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SIDECAR_PATH = _PROJECT_ROOT / "data" / "topology_demo.json"
_GALILEO_DIR = _PROJECT_ROOT / DEFAULT_GALILEO_DIR

COPERNICUS_STAC_URL = "https://catalogue.dataspace.copernicus.eu/stac/search"
COPERNICUS_COLLECTION = "sentinel-2-l2a"
COPERNICUS_SEARCH = {
    "collections": [COPERNICUS_COLLECTION],
    "bbox": [2.0, 42.0, 28.0, 55.0],
    "limit": 1,
    "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    "query": {"eo:cloud_cover": {"lt": 40}},
}
COPERNICUS_TTL_SECONDS = 600
COPERNICUS_TIMEOUT_SECONDS = 8.0
GALILEO_MIN_USABLE = 4
GALILEO_MASK_DEG = 10.0

space_router = APIRouter(prefix="/api/space", tags=["space"])

TimingStatusLiteral = Literal["VERIFIED", "DEGRADED", "UNKNOWN"]
SpaceStatus = Literal["connected", "unavailable"]


class GalileoDataset(ContractModel):
    file_name: str
    source_archive: str | None
    source_url: str | None
    retrieved_at: str | None
    sha256: str | None
    label: str | None


class GalileoUnusableSV(ContractModel):
    sv: str
    reason: str


class GalileoConstellation(ContractModel):
    status: TimingStatusLiteral
    usable: list[str]
    unusable: list[GalileoUnusableSV]
    total_svs: int
    data_epoch: str | None
    min_usable_svs: int


class GalileoSite(ContractModel):
    id: str
    receiver: str
    latitude: float
    longitude: float
    coordinates_source: str
    failure_domain: str
    status: TimingStatusLiteral
    usable_svs: int | None
    reason: str
    data_epoch: str | None
    source_sha256: str | None
    gateways: list[str]


class GalileoGateway(ContractModel):
    id: str
    name: str
    timing_site_id: str | None
    timing_status: TimingStatusLiteral | None
    node_status: str


class GalileoStatusResponse(ContractModel):
    source: Literal["Galileo"] = "Galileo"
    service: Literal["Positioning, Navigation & Timing"] = "Positioning, Navigation & Timing"
    status: SpaceStatus
    classification: Literal["REAL_RECORDED", "UNAVAILABLE"]
    used_in_assessment: bool = True
    dataset: GalileoDataset | None
    evaluation_epoch: str
    elevation_mask_deg: float
    min_usable_svs: int
    visibility_basis: Literal["in_view", "constellation", "none"]
    constellation: GalileoConstellation | None
    sites: list[GalileoSite]
    gateways: list[GalileoGateway]
    mapping_source: str
    official_source: str = "https://www.gsc-europa.eu/"
    limitations: list[str]
    warnings: list[str]
    error: str | None


class CopernicusSearch(ContractModel):
    collection: str
    bbox: list[float]
    cloud_cover_lt: float
    order: str
    limit: int


class CopernicusScene(ContractModel):
    id: str
    collection: str
    product: str
    platform: str | None
    acquired_at: str
    cloud_cover: float | None
    bbox: list[float]
    footprint: dict[str, Any] | None
    thumbnail_url: str | None
    item_url: str | None
    gsd_m: float | None


class CopernicusStatusResponse(ContractModel):
    source: Literal["Copernicus"] = "Copernicus"
    service: Literal["Earth Observation"] = "Earth Observation"
    status: SpaceStatus
    classification: Literal["METADATA_ONLY"] = "METADATA_ONLY"
    used_in_assessment: bool = False
    collection: str
    product: str
    search: CopernicusSearch
    scene: CopernicusScene | None
    fetched_at: str
    cached: bool
    official_source: str = "https://dataspace.copernicus.eu/"
    usage: str
    limitations: list[str]
    error: str | None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iso(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _galileo_dataset(provenance: dict[str, Any]) -> GalileoDataset | None:
    if not provenance.get("sha256"):
        return None
    return GalileoDataset(
        file_name=str(provenance["dataset"]),
        source_archive=provenance.get("source_archive"),
        source_url=provenance.get("source_url"),
        retrieved_at=provenance.get("retrieved_at"),
        sha256=provenance.get("sha256"),
        label=provenance.get("label"),
    )


def _galileo_limitations() -> list[str]:
    return [
        "The source is a cached IGS/BKG RINEX 3.05 broadcast navigation file, not a live receiver or NAGU feed.",
        f"The assessment is evaluated at the fixed epoch {DEFAULT_EPOCH.isoformat()} inside the cached file's day, not in real time.",
        "Galileo OSNMA authentication is not implemented, so no authentication result is claimed.",
        "No Galileo PVT position or accuracy is computed. Timing-site coordinates are declared demo inputs, not a Galileo fix.",
        "Timing status can expose a gateway as DEGRADED and affect route eligibility; it does not determine channel encryption.",
    ]


def _galileo_payload() -> dict[str, Any]:
    provenance = galileo_provenance(_GALILEO_DIR)
    cached = read_cached_nav(_GALILEO_DIR)
    warnings: list[str] = []
    base: dict[str, Any] = {
        "evaluation_epoch": DEFAULT_EPOCH.isoformat(),
        "elevation_mask_deg": GALILEO_MASK_DEG,
        "min_usable_svs": GALILEO_MIN_USABLE,
        "visibility_basis": "none",
        "constellation": None,
        "sites": [],
        "gateways": [],
        "mapping_source": "data/topology_demo.json (P2 sidecar; declared demo coordinates)",
        "limitations": _galileo_limitations(),
        "warnings": warnings,
        "error": None,
    }
    if cached.text is None:
        return {
            **base,
            "status": "unavailable",
            "classification": "UNAVAILABLE",
            "dataset": _galileo_dataset(provenance),
            "error": cached.reason,
            "warnings": [*warnings, "No verified cached Galileo navigation file is available."],
        }

    parsed = parse_galileo_nav(cached.text)
    records = parsed.records
    health = assess_constellation(records, DEFAULT_EPOCH, GALILEO_MIN_USABLE)
    if parsed.errors:
        warnings.append(f"{len(parsed.errors)} navigation record(s) were skipped by the parser.")
    constellation = GalileoConstellation(
        status=health.status.value,
        usable=list(health.usable),
        unusable=[GalileoUnusableSV(sv=sv, reason=reason) for sv, reason in sorted(health.unusable.items())],
        total_svs=len(health.usable) + len(health.unusable),
        data_epoch=health.data_epoch,
        min_usable_svs=health.min_usable,
    )
    if health.status == TimingStatus.UNKNOWN:
        return {
            **base,
            "status": "unavailable",
            "classification": "UNAVAILABLE",
            "dataset": _galileo_dataset(provenance),
            "constellation": constellation,
            "error": "No Galileo navigation records are valid at the evaluation epoch.",
            "warnings": warnings,
        }

    sites = []
    gateways = []
    visibility_basis = "none"
    sidecar = None
    try:
        sidecar = load_topology(_SIDECAR_PATH)
    except (OSError, ValueError) as exc:
        warnings.append(f"Timing-site/gateway mapping unavailable: {exc}")

    if sidecar is not None:
        visible = None
        if records:
            try:
                visible = visible_usable(records, sidecar.timing_sites, DEFAULT_EPOCH, GALILEO_MASK_DEG)
                visibility_basis = "in_view"
            except (ValueError, ArithmeticError) as exc:
                warnings.append(f"Per-site visibility could not be computed ({exc}); using the constellation-wide count.")
                visibility_basis = "constellation"
        assessments = assess_timing_sites(
            sidecar.timing_sites, health, cached.provenance, GALILEO_MIN_USABLE, visible=visible
        )
        state = apply_timing_assessment(initial_state(sidecar), assessments)
        by_site = {a.timing_site_id: a for a in assessments}
        gateways_by_site: dict[str, list[str]] = {}
        for gateway in sidecar.gateways:
            if gateway.timing_site_id:
                gateways_by_site.setdefault(gateway.timing_site_id, []).append(gateway.id)
        for site in sorted(sidecar.timing_sites, key=lambda item: item.id):
            assessment = by_site[site.id]
            sites.append(GalileoSite(
                id=site.id,
                receiver=site.receiver,
                latitude=site.lat,
                longitude=site.lon,
                coordinates_source="Declared demo input in data/topology_demo.json; not a Galileo PVT solution",
                failure_domain=site.failure_domain,
                status=assessment.status.value,
                usable_svs=assessment.usable_svs,
                reason=assessment.reason,
                data_epoch=assessment.data_epoch,
                source_sha256=assessment.source_sha256,
                gateways=sorted(gateways_by_site.get(site.id, [])),
            ))
        for gateway in sorted(sidecar.gateways, key=lambda item: item.id):
            assessment = by_site.get(gateway.timing_site_id or "")
            node_status = state.node_status.get(gateway.id, NodeStatus.UP)
            gateways.append(GalileoGateway(
                id=gateway.id,
                name=gateway.name or gateway.id,
                timing_site_id=gateway.timing_site_id,
                timing_status=assessment.status.value if assessment else None,
                node_status=node_status.value,
            ))

    return {
        **base,
        "status": "connected",
        "classification": "REAL_RECORDED",
        "dataset": _galileo_dataset(provenance),
        "visibility_basis": visibility_basis,
        "constellation": constellation,
        "sites": sites,
        "gateways": gateways,
        "warnings": warnings,
    }


def _scene_from_item(item: dict[str, Any]) -> dict[str, Any] | None:
    """Map a real STAC item to the compact scene payload. Returns None if it is unusable."""
    item_id = item.get("id")
    properties = item.get("properties") or {}
    if not isinstance(item_id, str) or not item_id:
        return None
    bbox = item.get("bbox")
    if not isinstance(bbox, list) or len(bbox) < 4:
        return None
    try:
        bbox_values = [float(value) for value in bbox[:4]]
    except (TypeError, ValueError):
        return None
    acquired = _iso(properties.get("datetime")) or _iso(properties.get("start_datetime"))
    if acquired is None:
        return None
    assets = item.get("assets") or {}
    thumbnail = assets.get("thumbnail") if isinstance(assets, dict) else None
    thumbnail_url = thumbnail.get("href") if isinstance(thumbnail, dict) else None
    links = item.get("links") or []
    item_url = next(
        (link.get("href") for link in links if isinstance(link, dict) and link.get("rel") == "self"),
        None,
    )
    geometry = item.get("geometry")
    return {
        "id": item_id,
        "collection": str(item.get("collection") or COPERNICUS_COLLECTION),
        "product": "Sentinel-2 L2A (MSIL2A)",
        "platform": properties.get("platform"),
        "acquired_at": acquired,
        "cloud_cover": _number(properties.get("eo:cloud_cover")),
        "bbox": bbox_values,
        "footprint": geometry if isinstance(geometry, dict) else None,
        "thumbnail_url": thumbnail_url if isinstance(thumbnail_url, str) else None,
        "item_url": item_url if isinstance(item_url, str) else None,
        "gsd_m": _number(properties.get("gsd")),
    }


async def _fetch_copernicus_scene() -> dict[str, Any] | None:
    async with httpx.AsyncClient(timeout=COPERNICUS_TIMEOUT_SECONDS) as client:
        response = await client.post(COPERNICUS_STAC_URL, json=COPERNICUS_SEARCH)
        response.raise_for_status()
        payload = response.json()
    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list) or not features:
        return None
    return _scene_from_item(features[0])


_copernicus_cache: dict[str, Any] = {}


def _copernicus_search() -> CopernicusSearch:
    return CopernicusSearch(
        collection=COPERNICUS_COLLECTION,
        bbox=[float(value) for value in COPERNICUS_SEARCH["bbox"]],
        cloud_cover_lt=float(COPERNICUS_SEARCH["query"]["eo:cloud_cover"]["lt"]),
        order="acquired descending",
        limit=int(COPERNICUS_SEARCH["limit"]),
    )


def _copernicus_limitations() -> list[str]:
    return [
        "The live query returns scene metadata and a browse thumbnail; the image is not draped on the globe or used as an Earth texture.",
        "No Copernicus environmental variable is consumed by route eligibility, protection or cryptographic assessment.",
        "A scene is not a real-time picture of the network sites; acquisition time, cloud cover and footprint are shown as-is.",
        "If the catalogue cannot be reached the endpoint reports unavailable rather than reusing or inventing a scene.",
    ]


async def _copernicus_payload(force: bool) -> dict[str, Any]:
    now = time.monotonic()
    if not force and _copernicus_cache and _copernicus_cache["expires_at"] > now:
        return {**_copernicus_cache["payload"], "cached": True}

    fetched_at = _now()
    try:
        scene = await _fetch_copernicus_scene()
    except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
        message = f"{type(exc).__name__}: {exc}"[:300]
        return {
            "status": "unavailable",
            "collection": COPERNICUS_COLLECTION,
            "product": "Sentinel-2 L2A (MSIL2A)",
            "search": _copernicus_search(),
            "scene": None,
            "fetched_at": fetched_at,
            "cached": False,
            "usage": "Environmental context only. No effect on route eligibility or cryptographic assessment.",
            "limitations": _copernicus_limitations(),
            "error": f"Copernicus Data Space query failed: {message}",
        }

    payload = {
        "status": "connected",
        "collection": COPERNICUS_COLLECTION,
        "product": "Sentinel-2 L2A (MSIL2A)",
        "search": _copernicus_search(),
        "scene": scene,
        "fetched_at": fetched_at,
        "cached": False,
        "usage": "Environmental context only. No effect on route eligibility or cryptographic assessment.",
        "limitations": _copernicus_limitations(),
        "error": None if scene is not None else "No Sentinel-2 L2A scene matched the search.",
    }
    _copernicus_cache.update({"expires_at": now + COPERNICUS_TTL_SECONDS, "payload": payload})
    return payload


@space_router.get(
    "/galileo",
    response_model=GalileoStatusResponse,
    operation_id="getGalileoStatus",
    summary="Real cached Galileo timing data used by the P2 assessment",
)
async def get_galileo_status() -> GalileoStatusResponse:
    return GalileoStatusResponse.model_validate(_galileo_payload())


@space_router.get(
    "/copernicus",
    response_model=CopernicusStatusResponse,
    operation_id="getCopernicusStatus",
    summary="Live Copernicus Sentinel-2 metadata used as UI context only",
)
async def get_copernicus_status(refresh: bool = False) -> CopernicusStatusResponse:
    return CopernicusStatusResponse.model_validate(await _copernicus_payload(refresh))
