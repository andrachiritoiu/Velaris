# OrbitalShield C3-ORBIT API v0.1

Use [openapi.json](openapi.json) for client generation and request/response field definitions. A running backend exposes the same schema at `GET /openapi.json` and interactive docs at `GET /docs`. The demo uses fictional topology and runs on loopback.

## Topology and identifiers

- IDs are case-sensitive, nonempty strings with no surrounding whitespace. Each topology collection has its own ID namespace. Routes reference existing satellite, gateway, terminal, client and failure-domain IDs. Client policies must match a registered policy by ID and value.
- Topologies have an immutable `topology_version`. Importing identical content under an existing version starts a new run. Changed content requires a new version. Every run has a backend-generated `run_id` and retains its imported version.
- Capacities and demand use Mbps. Recovery objectives and observed restore times use seconds. Capacities are finite and nonnegative. Demand and recovery time objectives must be positive. Priority is an integer from 1 through 5, with 5 highest.
- Resource statuses are `available`, `unavailable`, `quarantined` and `unknown`. Route security statuses are `UNVERIFIED`, `VERIFIED` and `FAILED`. Every imported route starts `UNVERIFIED`. Encryption values are `plaintext`, `aes_256_gcm` and `unknown`. Key sources are `qkd_emulated` and `pqc`. An unknown or absent route key source is `null`.
- Key provider records describe provider IDs, source and availability. Recovery plans contain proposed allocations and rejection reasons. Evidence references are opaque lab IDs. Timestamps include a time zone and serialize in UTC.

## Endpoints

| Method and path | Parameters or body | Success response |
| --- | --- | --- |
| `GET /health` | — | `HealthCheck` |
| `GET /api/topology` | Optional `topology_version` query parameter, defaults to the latest import | `Topology` |
| `POST /api/topology/import` | `{"topology": Topology}` | `201 RunState` |
| `GET /api/topology/risks` | — | `TopologyRisksResponse` |
| `GET /api/runs/{run_id}` | `run_id` path parameter | `RunState` |
| `GET /api/runs/{run_id}/evidence/{evidence_ref}` | Run ID and evidence reference | Sanitized lab evidence |
| `POST /api/lab/demo` | Optional `incident_type` query, no body | `201 LabDemoResponse` in `p6` mode |
| `POST /api/security/scan` | `RunReference` | `FindingsResponse` |
| `POST /api/security/protect` | `RunReference` | `ProtectResponse` |
| `POST /api/security/retest` | `RunReference` | `ResultsResponse` |
| `GET /api/keys/status` | — | `KeysStatusResponse` |
| `GET /api/keys/qkd/status` | — | P5 link status metadata, including `pqc_configured` |
| `GET /api/keys/qkd/audit` | Optional `limit` | P5 redacted audit events |
| `GET /api/keys/qkd/metrics` | Optional `history` | P5 QKD diagnostics |
| `POST /api/incidents` | `RunReference` plus `type` and `target_id` | `201 Incident` |
| `POST /api/recovery/optimize` | `RunReference` | `RecoveryPlan` |
| `POST /api/recovery/execute` | `RunReference` plus `plan_id` and `plan_version` | `202 RecoveryReceipt` |
| `POST /api/recovery/validate` | `RunReference` | `ResultsResponse` |
| `GET /api/results` | Optional `run_id` query parameter | `ResultsResponse` |
| `POST /api/reports/generate` | `RunReference` | `201 Report` |
| `GET /api/reports` | Optional `run_id` query parameter | `ReportsResponse` |
| `GET /api/security/reports` | Optional `simulation_id` query parameter | Report summaries |
| `GET /api/security/reports/{report_id}` | Report ID | Full security evidence report |
| `GET /api/security/reports/{report_id}/export/json` | Report ID | JSON attachment |
| `GET /api/security/reports/{report_id}/export/pdf` | Report ID | PDF attachment |
| `GET /api/simulations/{simulation_id}/security-report` | Simulation/run ID | Latest report, or a report generated from the persisted run |
| `GET /api/space/galileo` | — | Real cached Galileo timing provenance, constellation health and per-site assessment |
| `GET /api/space/copernicus` | Optional `refresh` query | Live Copernicus Sentinel-2 L2A metadata context |
| `POST /api/security/benchmarks` | Optional `BenchmarkConfig` body | `201 BenchmarkResult`, synchronously executed and persisted |
| `GET /api/security/benchmarks` | Optional `limit` query, 1–100 | Newest-first benchmark summaries |
| `GET /api/security/benchmarks/{benchmark_id}` | Benchmark ID | Full benchmark result |
| `GET /api/security/benchmarks/{benchmark_id}/export/json` | Benchmark ID | Full JSON attachment |
| `GET /api/security/benchmarks/{benchmark_id}/export/csv` | Benchmark ID | Tidy CSV attachment |

`RunReference` contains `run_id` and `topology_version`. The backend starts a new run at stage `imported` with status `pending`. The workflow stages progress through `detected`, `protected`, `retested`, `incident`, `planned`, `recovered`, `validated` and `reported`.

`POST /api/security/benchmarks` executes both cryptographic profiles synchronously and stores one result. A second concurrent run returns `409`; an unavailable native PQC provider returns `503`. The result is independent of a simulation run and contains only timings, sizes, outcomes, provider metadata, configuration, and limitations.

The EU space endpoints return HTTP 200 with an explicit `status` of `connected` or `unavailable`. Galileo is classified `REAL_RECORDED` and is used as a timing input to the P2 gateway assessment; Copernicus is classified `METADATA_ONLY` and never enters route eligibility or cryptographic assessment. A source failure is reported in the payload and is not replaced with fabricated data. See [EU space data](../docs/eu-space-data.md).

Health, topology, run status, incident declarations, and persisted result and report reads use the P1 backend. Calls awaiting an integration return `503` when requested at the correct stage. Run-scoped mutations check the version and predecessor stage before invoking an adapter. An empty results or reports list means no records have been saved for the requested scope. See [Workflow and integration](WORKFLOW.md).

| HTTP status | Error code | When it occurs |
| --- | --- | --- |
| 404 | `missing_resource` | The referenced topology or run is missing |
| 409 | `conflict` | The request conflicts with a stored version or state |
| 422 | `validation_error` | A request violates the contract |
| 502 | `integration_failed` | An adapter failed or returned invalid output |
| 503 | `dependency_unavailable` | The corresponding integration is unavailable |

Errors use `{"error":{"code":"…","message":"…"}}`. Validation messages omit submitted values.

## Observations and reporting

`TestResult` has separate expected and observed values. A `pass` requires both values, a completion time and an evidence reference. For boolean checks the expected and observed values must match. Use `unknown` when the outcome is unavailable and `skipped` when a test was omitted. Unknown values are `null`. Reports include the RTO, the observed restoration time or `null`, evidence references, limitations and an estimated cost with currency when available.

`POST /api/lab/demo` accepts `gateway_quarantined`, `satellite_loss`, or `qkd_unavailable` as `incident_type`. The default is `gateway_quarantined`. The response includes the run, topology, findings, incident, plan, execution receipt, results, report, recorded events, scan evidence references, crypto map, and key provider snapshot. Use its `crypto_map` and `key_providers` to display key state for the demo. In P6 mode, staged consumers can pass `run_id` to `/api/keys/status` to read that run’s inventory. The `/api/keys/qkd/*` endpoints report the separate P5 diagnostic fixture.

The evidence endpoint resolves a reference within its original `run_id`. It returns `404` for a missing run or proof record. In the integrated P6 response, `scan_evidence` maps route IDs to proof references, and each observed finding or test supplies its own `evidence_ref`. Pair a verified restoration with its accepted receiver verdict when replaying delivery. Use the optional `observation` on `Finding` and `TestResult` for inline delivery metadata. Pass `topology_version` to `/api/topology/risks` to keep the assessment tied to the imported topology on screen. [Runtime modes and demo workflow](WORKFLOW.md#runtime-modes)

For a P6 traffic scan, configure one initial route per client with `encryption` set to `plaintext` or `aes_256_gcm`. Set `key_source` on an encrypted route to choose the initial simulated key source. The scanner records encryption only after it verifies a synthetic delivery. A standby route with `encryption: "unknown"` has no initial probe. A plaintext finding includes an AES-256-GCM recommendation and a policy-approved candidate key source when one is available on its route.

## Try topology import

This empty fictional topology demonstrates the envelope with minimal data. A populated route needs one entry in each of the satellite, gateway, terminal and client collections.

```bash
curl -fsS http://127.0.0.1:8000/api/topology/import \
  -H 'Content-Type: application/json' \
  -d '{"topology":{"topology_version":"demo-v1","satellites":[],"gateways":[],"terminals":[],"clients":[],"routes":[],"failure_domains":[],"key_providers":[],"security_policies":[]}}'
curl -fsS http://127.0.0.1:8000/api/topology
```

## Development and deployment

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.integration.txt
make openapi
make test
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

For the integrated lab, configure native liboqs before starting Uvicorn. To use the full Compose image, run `ORBITALSHIELD_BUILD_TARGET=p1-lab ORBITALSHIELD_LAB_MODE=p6 docker compose up --build`. Compose binds the API to `127.0.0.1:8000` and puts SQLite on its named volume. A direct Uvicorn run stores data in `.orbitalshield/backend.sqlite3`. Use `ORBITALSHIELD_DB` to override the database path. The test suite checks that the committed OpenAPI artifact matches the generated schema. [Native library setup](../docs/PQC.md#6-native-prerequisites) · [Compose checks](WORKFLOW.md#civilian-slice-and-compose-checks)
