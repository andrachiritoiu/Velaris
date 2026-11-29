"""EU space data: real Galileo cache, Copernicus metadata mapping, failure honesty."""

import asyncio

import httpx

from api import space
from api.space import CopernicusStatusResponse, GalileoStatusResponse, _scene_from_item
from space.provenance import data_provenance


def _stac_item():
    return {
        "id": "S2C_MSIL2A_TEST",
        "collection": "sentinel-2-l2a",
        "bbox": [1.66, 46.85, 2.13, 47.84],
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[2.13, 47.84], [1.66, 47.84], [1.68, 46.85], [2.13, 47.84]]],
        },
        "properties": {
            "datetime": "2026-11-28T11:04:11.025000Z",
            "platform": "sentinel-2c",
            "eo:cloud_cover": 14.62,
            "gsd": 10,
        },
        "assets": {"thumbnail": {"href": "https://example.test/thumbnail.jpg"}},
        "links": [{"rel": "self", "href": "https://example.test/item"}],
    }


def test_galileo_payload_is_the_verified_cache_and_declares_demo_coordinates():
    payload = GalileoStatusResponse.model_validate(space._galileo_payload())

    assert payload.status == "connected"
    assert payload.classification == "REAL_RECORDED"
    assert payload.used_in_assessment is True
    assert payload.dataset is not None
    assert payload.dataset.file_name.endswith(".rnx.gz")
    assert payload.dataset.sha256 == "56a8a5b213763ae8fe63951aa4e2cfeb069311d6b32b8367991c22f6aab0f64c"
    assert payload.constellation is not None
    assert payload.constellation.status == "VERIFIED"
    assert payload.constellation.usable
    assert {item.sv for item in payload.constellation.unusable} == {"E09", "E14", "E18"}
    assert payload.visibility_basis == "in_view"

    sites = {site.id: site for site in payload.sites}
    assert set(sites) == {"TS-BUC", "TS-LUX"}
    assert sites["TS-BUC"].status == "VERIFIED"
    assert sites["TS-BUC"].usable_svs >= payload.min_usable_svs
    assert sites["TS-BUC"].gateways == ["GW-BUC"]
    assert sites["TS-LUX"].gateways == ["GW-BTZ", "GW-FRA"]
    assert "not a Galileo PVT" in sites["TS-BUC"].coordinates_source
    assert all(gateway.node_status == "UP" for gateway in payload.gateways)


def test_copernicus_scene_maps_only_real_stac_fields():
    scene = _scene_from_item(_stac_item())

    assert scene is not None
    assert scene["id"] == "S2C_MSIL2A_TEST"
    assert scene["collection"] == "sentinel-2-l2a"
    assert scene["acquired_at"] == "2026-11-28T11:04:11.025000Z"
    assert scene["cloud_cover"] == 14.62
    assert scene["bbox"] == [1.66, 46.85, 2.13, 47.84]
    assert scene["thumbnail_url"] == "https://example.test/thumbnail.jpg"
    assert scene["item_url"] == "https://example.test/item"
    assert scene["footprint"]["type"] == "Polygon"


def test_incomplete_stac_item_is_rejected_rather_than_invented():
    assert _scene_from_item({"id": "only-an-id"}) is None
    assert _scene_from_item({"id": "no-time", "bbox": [1, 2, 3, 4], "properties": {}}) is None


def test_copernicus_fetch_failure_is_unavailable_without_a_scene(monkeypatch):
    async def fail():
        raise httpx.ConnectError("catalogue offline")

    space._copernicus_cache.clear()
    monkeypatch.setattr(space, "_fetch_copernicus_scene", fail)
    payload = CopernicusStatusResponse.model_validate(asyncio.run(space._copernicus_payload(True)))

    assert payload.status == "unavailable"
    assert payload.scene is None
    assert payload.classification == "METADATA_ONLY"
    assert "catalogue offline" in payload.error
    assert payload.cached is False


def test_data_provenance_separates_assessment_input_from_context():
    records = {item["source"]: item for item in data_provenance()}

    assert records["Galileo"]["used_in_assessment"] is True
    assert records["Galileo"]["classification"] == "REAL_RECORDED"
    assert records["Galileo"]["simulated"] is False
    assert records["Galileo"]["derivation"].startswith("Derived")
    assert records["Galileo"]["sha256"]
    assert records["Copernicus"]["used_in_assessment"] is False
    assert records["Copernicus"]["simulated"] is False
    assert records["Copernicus"]["classification"] == "METADATA_ONLY"
    assert "No effect on route eligibility" in records["Copernicus"]["impact"]
