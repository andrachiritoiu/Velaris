# EU space data in OrbitalShield

This note records what the console actually uses from Copernicus and Galileo, how it is labelled, and what it does **not** do. It complements [Galileo navigation data: provenance and use](galileo_provenance.md), which documents the RINEX parsing and visibility algorithm.

## Audit result

### Galileo — real, decision-influencing timing input

The P2 timing path was already integrated before this UI work:

- `space/galileo_cache.py::read_cached_nav` reads the cached IGS/BKG broadcast navigation file and verifies its SHA-256 against `data/galileo/provenance.json` on every read.
- `space/galileo.py` parses the Galileo records, decodes SV health/SISA, and assesses constellation and per-site timing at the fixed epoch `2026-11-27T12:00:00+00:00`.
- `space/geometry.py` computes broadcast-ephemeris ECEF positions and each timing site's usable SVs above a 10° elevation mask.
- `space/pipeline.py` and `graph/p1_adapter.py` apply the resulting `TimingAssessment` to the P2 state. A non-`VERIFIED` site marks its gateways `DEGRADED`, which can affect route eligibility.

Real values from the cached file today:

| Field | Value |
|---|---|
| Dataset | `BRDC00WRD_S_20263310000_01D_MN.rnx.gz` |
| Archive | BKG GNSS Data Center, IGS broadcast ephemeris (merged daily BRDC) |
| SHA-256 | `56a8a5b213763ae8fe63951aa4e2cfeb069311d6b32b8367991c22f6aab0f64c` |
| Constellation | 27 of 30 usable; E09, E14, E18 unhealthy |
| TS-BUC | `VERIFIED`, 8 usable SVs in view, gateway GW-BUC |
| TS-LUX | `VERIFIED`, 6 usable SVs in view, gateways GW-BTZ and GW-FRA |

The timing-site coordinates (`44.43, 26.10` and `49.69, 6.33`) are **declared demo inputs** in `data/topology_demo.json`, not a Galileo PVT solution. The dataset provides broadcast ephemeris and health, not a receiver position fix. OSNMA authentication is not implemented, so no authentication result is claimed.

### Copernicus — metadata-only context

There was no Copernicus integration in the repository. The smallest meaningful integration is a live [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/) STAC search for the latest low-cloud Sentinel-2 L2A scene over the demo region:

- Endpoint: `https://catalogue.dataspace.copernicus.eu/stac/search`
- Collection: `sentinel-2-l2a`
- Search bbox: `[2, 42, 28, 55]` (Europe)
- Cloud filter: `< 40%`
- Order: acquisition time descending, limit 1
- Fields consumed: scene identifier, acquisition time, footprint, bbox, cloud cover, platform, GSD, published thumbnail URL and STAC item link

The thumbnail is a 343×343 browse JPEG hosted by CREODIAS. It is **not embedded**: the link redirects to a slow external asset. Only the scene footprint is drawn on the globe (as a true-scale outline plus a centre locator ring), and the metadata panel links to the external thumbnail. No Sentinel imagery is draped on the Earth or used as a generic texture.

Copernicus is classified `METADATA_ONLY` and `used_in_assessment: false`. No Copernicus value enters route eligibility, protection, key selection or any cryptographic finding.

## API

| Method and path | Response |
|---|---|
| `GET /api/space/galileo` | `GalileoStatusResponse` |
| `GET /api/space/copernicus?refresh=false` | `CopernicusStatusResponse` |

Both endpoints return HTTP 200 with an explicit `status` of `connected` or `unavailable`. A source failure is represented in the payload (`scene: null`, `error`, `limitations`); it is never replaced with fabricated data.

Galileo is served from the local verified cache; it performs no network request. Copernicus performs one live STAC POST with an 8 s timeout and caches a successful result for 10 minutes. `refresh=true` bypasses the cache; a failed query is returned as `unavailable` and is not cached as if it were a scene.

### Response shape (abridged)

```jsonc
// GET /api/space/galileo
{
  "status": "connected",
  "classification": "REAL_RECORDED",
  "used_in_assessment": true,
  "dataset": { "file_name": "...", "source_url": "...", "sha256": "...", "label": "REAL_RECORDED" },
  "evaluation_epoch": "2026-11-27T12:00:00+00:00",
  "constellation": { "status": "VERIFIED", "usable": ["E02", "..."], "unusable": [{ "sv": "E09", "reason": "..." }] },
  "sites": [{ "id": "TS-BUC", "status": "VERIFIED", "usable_svs": 8, "coordinates_source": "Declared demo input ..." }],
  "gateways": [{ "id": "GW-BUC", "timing_site_id": "TS-BUC", "node_status": "UP" }],
  "error": null
}

// GET /api/space/copernicus
{
  "status": "connected",
  "classification": "METADATA_ONLY",
  "used_in_assessment": false,
  "scene": { "id": "S2C_...", "acquired_at": "2026-11-28T11:04:11.025000Z", "cloud_cover": 14.62, "bbox": [...], "footprint": {...} },
  "fetched_at": "...",
  "cached": false,
  "error": null
}
```

## UI

- **Overview**: EU space data panel below the run summary (and on the onboarding state). Shows each source's actual status, active scene or dataset, parameters, last update, use classification and limitations.
- **Network topology**: the same panel, plus globe layer buttons. `Galileo` draws rings at the two declared timing sites (green for `VERIFIED`, amber for `DEGRADED`, red for `UNKNOWN`); `Copernicus` draws the real footprint outline and a violet locator ring at the bbox centre using `src/globe/euSpace.js`. No raster imagery is loaded.
- **Representative programme satellites**: the globe renders one low-poly Copernicus Earth-observation satellite and one Galileo navigation satellite in clearly illustrative orbits (`src/globe/programmeSatellites.js`). They are labelled on the globe and selectable; selecting one opens a details panel that states it is a representative satellite with an illustrative orbit, shows the live/cached integration status, and lists the actual data usage. Positions are not official Copernicus or Galileo telemetry.
- **Device details**: for gateways mapped in the P2 sidecar, a Galileo timing reference shows site, status, usable SVs, signal health, timing reference, timing-derived gateway state, declared coordinates, evaluation epoch, dataset SHA-256 and explicitly unavailable fields (OSNMA, altitude/accuracy).
- **Connection details**: an expandable **Assessment inputs & data sources** section lists Galileo timing, Copernicus metadata, imported network configuration, simulated P6 traffic and cryptographic checks, and states that the two EU sources do not determine encryption.
- **Reports**: the operational reports page renders the EU space data panel. The security validation report JSON and PDF include `simulation_context.data_provenance`; the UI renders a **Data provenance** section with each source's classification, whether it was used, `simulated: false`, and a `derivation` note (the Galileo timing assessment is derived from real recorded navigation data; Copernicus has no derived security value).

## Data pipeline (actual dependencies)

```
Galileo (real recorded timing) → timing assessment → gateway availability → digital twin
  → security assessment → PQC/QKD protection → validation

Copernicus (metadata) → environmental context + globe footprint
  — not an assessment input
```

OrbitalShield contributes the network simulator/digital twin, scan and retest evidence, PQC/QKD protection and recovery validation. Copernicus and Galileo do not determine encryption; encryption findings come from the network/security assessment.

## Limitations

- Galileo is a cached, fixed-epoch broadcast navigation dataset, not a live receiver or NAGU feed.
- No Galileo PVT position, altitude or accuracy is computed. Site coordinates are demo assumptions.
- Galileo OSNMA authentication is not implemented.
- The Copernicus and Galileo satellites shown on the globe are representative programme assets with illustrative orbits, not live telemetry.
- Copernicus is scene metadata only; no imagery or environmental variable is consumed.
- The external browse thumbnail is not embedded in the application.
- Timing status can degrade a gateway and affect route eligibility, but it does not prove or disprove encryption.

## Verification

```bash
curl -s http://127.0.0.1:8000/api/space/galileo
curl -s http://127.0.0.1:8000/api/space/copernicus
python -m pytest -q tests/backend/test_eu_space.py tests/backend/test_contracts.py
```

In the browser (`/console#overview`, `/console#topology`, `/console#reports`), confirm the source statuses, the globe layer toggles, the gateway timing details and the report provenance section. The data displayed must match the endpoint payload; an unavailable source must show `Unavailable`, never a fabricated scene or timing result.

## Official resources

- Copernicus Data Space Ecosystem: https://dataspace.copernicus.eu/
- European GNSS Service Centre: https://www.gsc-europa.eu/
- CASSINI Hackathons: https://www.cassini.eu/hackathons/
