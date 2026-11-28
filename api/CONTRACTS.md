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
| `POST /api/lab/demo` | Optional `incident_type` query | `201 LabDemoResponse` |
| `POST /api/security/scan` | `RunReference` | `FindingsResponse` |
| `POST /api/security/protect` | `RunReference` | `ProtectResponse` |
| `POST /api/security/retest` | `RunReference` | `ResultsResponse` |
| `GET /api/keys/status` | — | `KeysStatusResponse` |
| `POST /api/incidents` | `RunReference` plus `type` and `target_id` | `201 Incident` |
| `POST /api/recovery/optimize` | `RunReference` | `RecoveryPlan` |
| `POST /api/recovery/execute` | `RunReference` plus `plan_id` and `plan_version` | `202 RecoveryReceipt` |
| `POST /api/recovery/validate` | `RunReference` | `ResultsResponse` |
| `GET /api/results` | Optional `run_id` query parameter | `ResultsResponse` |
| `POST /api/reports/generate` | `RunReference` | `201 Report` |
| `GET /api/reports` | Optional `run_id` query parameter | `ReportsResponse` |

`RunReference` contains `run_id` and `topology_version`. The backend starts a new run at stage `imported` with status `pending`. The workflow stages progress through `detected`, `protected`, `retested`, `incident`, `planned`, `recovered`, `validated` and `reported`.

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
.venv/bin/python -m pip install -r requirements.txt -r requirements.p1.txt
make openapi
make test
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

For the integrated lab, configure native liboqs before starting Uvicorn. Alternatively, run `docker compose up --build`. For a scoped native build and persistence check, run `bash scripts/p1-check-compose.sh`. Compose binds the API to `127.0.0.1:8000` and puts SQLite on its named volume. A direct Uvicorn run stores data in `.orbitalshield/backend.sqlite3`. Use `ORBITALSHIELD_DB` to override the database path. The test suite checks that the committed OpenAPI artifact matches the generated schema. [Native library setup](../docs/PQC.md#6-native-prerequisites)
