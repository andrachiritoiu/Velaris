# P1 workflow and integration

The technical plan assigns workflow state, API contracts, and integration to P1. This backend implements those responsibilities with SQLite and typed adapter boundaries. [OpenAPI](openapi.json) is the frontend contract.

## States and endpoints

A run retains the immutable topology version used at import. Supply the same `run_id` and `topology_version` on every step.

| Last completed stage | Next endpoint | Stage after success |
| --- | --- | --- |
| — | `POST /api/topology/import` | `imported` |
| `imported` | `POST /api/security/scan` | `detected` |
| `detected` | `POST /api/security/protect` | `protected` |
| `protected` | `POST /api/security/retest` | `retested` |
| `retested` | `POST /api/incidents` | `incident` |
| `incident` | `POST /api/recovery/optimize` | `planned` |
| `planned` | `POST /api/recovery/execute` | `recovered` |
| `recovered` | `POST /api/recovery/validate` | `validated` |
| `validated` | `POST /api/reports/generate` | `reported` |

- `GET /api/runs/{run_id}` returns the last completed stage, the latest attempt status and the active step while running.
- SQLite claims each valid transition before calling an adapter. Concurrent or out-of-order requests receive `409`. A failed or unavailable attempt retains the last completed stage. Retrying the next allowed step reuses the same operation ID. Adapters with lab effects must use that ID to make a retry idempotent.
- A cancelled or interrupted step remains `running` across process restarts because its external effects may be incomplete. Check and reset the fictional lab before starting a fresh run.
- Incident creation validates the target against imported satellite, gateway or emulated QKD provider IDs and persists the declaration. Teammate adapters receive that declaration when applying the event to the graph or lab.
- The executor receives the persisted plan and must return a completed receipt for that exact run and plan version. The observer writes evidence separately. Empty, unknown or failing retest or validation observations do not advance the workflow. Failed observations remain in the result history.
- Reporting receives the persisted observations, plan, receipt and incident. P1 verifies that report results match the saved observations, that cited evidence exists in the run, and that restoration rows refer to known clients.

## Adapter handoff

Inject asynchronous hooks with `create_app(database_path, integrations=Integrations(...))`. Hook signatures are in [integrations.py](../orchestration/integrations.py). Stage hooks receive a `LabContext` with the imported topology, run reference, preceding artifacts and stable operation ID. Return the corresponding shared model. Raise `DependencyUnavailable` when a needed lab component is offline. P1 catches adapter errors and returns a typed response without exception details.

| Owner | Integration boundary | Merge checkpoint |
| --- | --- | --- |
| P2 Graph and Galileo | `graph_risks(topology)` returns client-scoped findings, including clients with zero routes. P2 graph state feeds P3 through the optimizer adapter. | Agree on a graph sidecar for P2-only fields such as links, timing sites and geometry, and map generated route IDs to imported candidate IDs. Preserve Galileo provenance in P2 data. |
| P3 Optimizer | `optimize(context)` returns a plan using imported route and client IDs. The context includes the incident. | Wire real graph eligibility and P5 policy constraints. Compare against P3's baseline on the same scenario. |
| P4 PQC and P5 Key Manager | P6's `protect` and `execute` adapters consume key services inside the lab. `key_status()` returns metadata only. | Pass P5's existing `KeyManager.status` to `qkd_key_status` for emulated QKD link availability. Agree on per-link PQC metadata before exposing it. |
| P6 Scanner, lab, observer | `scan`, `protect`, `retest`, `execute` and `validate` are separate hooks. The lab uses fictional fixtures. Retest and validation return observed results and evidence refs. | Wire Detect → Protect → Retest first. Run a passing check and an independently observed failure. Apply declared incidents to the lab before evaluating recovery. |
| P7 Frontend | Consume OpenAPI over a local development proxy. Read runs, results and reports over HTTP. | Refresh client types for `active_step`, the three workflow operations, client-scoped graph risks, and typed `502` and `503` errors. |
| P8 Results and reporting | `report(context)` returns a report from saved observations, with optional cost and recovery timing and explicit limitations. | Carry evidence refs through to the certificate and compare baseline and restored service without assuming missing values. |

The P5 status adapter reads only link ID, online state and available key count. A link is available in this view when it is online and has at least one ready key. Keep a single owner for the public `/api/keys/status` route when bringing in the teammate router.

## Native Compose check

Run `bash scripts/p1-check-compose.sh` from the repository. The script builds and starts a separate Compose project, checks health and OpenAPI, imports a fictional topology, and verifies that the saved run survives container recreation. It removes its own test project and volume on exit. The default check port is 18080 and can be overridden with `ORBITALSHIELD_PORT`.

The default backend uses the integrated P6 lab. The one-call demo runs the same persisted workflow and exposes its observations and report. P6 provides baseline planning and evidence-backed reporting through the existing P3 and P8 adapter boundaries. [P6 backend integration](../docs/p6-backend-integration.md)
