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
- Incident creation validates the target against the run’s imported satellite, gateway or emulated QKD provider IDs. The workflow applies the incident through the configured hook and persists the declaration.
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

## Runtime modes

Set `ORBITALSHIELD_LAB_MODE` when starting the backend. Each mode uses the same P1 workflow endpoints.

| Mode | Workflow and key state |
| --- | --- |
| `p6` | Default for native startup. The integrated P6 lab runs protection, incident handling, baseline recovery, independent validation, and evidence-backed reporting. Each run has its own lab state and key inventory. |
| `pqc` | Civilian P2/P4/P6 slice through Retest, using P4’s authenticated PQC exchange. |
| `qkd_emulated` | Civilian slice through Retest, using P6’s emulated inventory. P5’s diagnostic inventory is measured separately. |
| `disabled` | P1 storage and API boundaries. Operations that require an unavailable adapter return `503`. |

In `p6` mode, `POST /api/lab/demo` runs the full workflow against a built-in fictional topology and creates a new run. Choose `gateway_quarantined`, `satellite_loss`, or `qkd_unavailable` using the `incident_type` query parameter. Gateway quarantine is the default. For the dashboard, the response supplies the run’s `crypto_map`, `key_providers`, and recorded events. Scan and test evidence can be opened with `GET /api/runs/{run_id}/evidence/{evidence_ref}`. SQLite preserves those proofs and the reported results across restarts. Active in-memory sessions and key inventories are recreated when the backend restarts. [P6 backend integration](../docs/p6-backend-integration.md)

## P5 key status and outage handling

P1’s `GET /api/keys/status` keeps its provider-list contract. The read-only P5 status, audit, and metrics endpoints under `/api/keys/qkd` describe the process-level P5 manager built from the P2 fixture. In `p6` mode, use the demo response’s key and crypto snapshots for the selected run. Its QKD incidents apply to that run’s inventory independently of the P5 diagnostic fixture.

In the civilian slice and core runtime, a P5 link ID such as `QKD-GW-FRA` can serve as the imported `KeyProvider.id` and the target for `qkd_unavailable`. The adapter applies P5's audited offline and reserve-drain operations before the workflow records the incident. With native P4 prerequisites unavailable, detailed P5 status can report `pqc_configured: false` while emulated QKD remains available.

## Civilian slice and Compose checks

The civilian slice selects an eligible Emergency Services route from the P2 fixture and its recorded Galileo assessment. Run it in-process with `python -m orchestration.demo --mode pqc` or use `--mode qkd_emulated` for the emulated-QKD path. To exercise a running backend configured in civilian mode, pass `--url http://127.0.0.1:8000`. The command drives Import → Detect → Protect → Retest over the P1 API and prints the two P6 observations, actual cipher and key source, receiver outcome, evidence reference, recorded Galileo status, and P5 link status.

```bash
ORBITALSHIELD_BUILD_TARGET=p1-base ORBITALSHIELD_LAB_MODE=disabled bash scripts/p1-check-compose.sh
bash scripts/p1-check-integration.sh
```

The first script checks health, OpenAPI, the unavailable integration boundary, and SQLite persistence across container recreation. The second builds the full image with native liboqs, runs its Python suites with networking disabled, and exercises the civilian slice against its loopback API. Both scripts use separate Compose projects and clean up their test volumes.
