# C3-ORBIT P6 Backend Integration

The team's FastAPI backend runs the P6 simulation through its persisted workflow. The lab sends fictional telemetry through synthetic satellite, gateway, terminal, and client roles. AES-256-GCM and the authenticated P4 handshake execute locally, and P5 supplies paired keys from its emulated QKD pools. The observer checks path and receiver evidence before reporting delivery.

## P1–P8 handoff

| Workstream | What it needs from P6 and what the integration returns |
| --- | --- |
| P1 backend and orchestration | P6 implements the existing scan, protect, retest, incident, execution, and validation adapters. P1 owns the topology version, step order, run ID, retry ID, and SQLite results. |
| P2 topology and Galileo | The lab preserves imported route IDs, route and component capacities, and shared failure domains. Matching P2 topologies use the upstream sidecar and cached Galileo assessment when evaluating recovery routes. The bundled small scenario uses its configured fictional failure domains. |
| P3 recovery planning | The fallback `baseline-v1` adapter uses route eligibility, full client demand, per-resource capacity, priority, and P5 key budgets. It reserves live sessions before placing replacements. P6 rechecks and executes the selected routes. The optimizer hook accepts the same plan contract for P3's solver. |
| P4 authenticated PQC | P4 completes ML-KEM-768 and ML-DSA-65 authentication and key confirmation. P6 uses the directional session keys for the data plane, with per-session sequence numbers and AES-GCM nonces. |
| P5 QKD and key management | Each new QKD session consumes matching one-time P5 endpoint keys. The engine checks source availability and client policy before key acquisition. P5 outages affect their corresponding gateway pools. Provider metadata stays public and the key material stays in the lab. |
| P6 simulation and validation | Each probe carries a unique delivery ID. The independent observer checks the path, session, receiver, expected outcome, and payload digest. The retest verifies rejection of a modified synthetic frame and a replay. |
| P7 dashboard | The console starts a real backend run and renders topology, wire previews, key-provider state, incident, allocations, and verified recovery. It replays observed hops and links to the evidence for the same run. |
| P8 results and reporting | Results and sanitized evidence are stored in SQLite. Reports reuse recorded verdicts, source information from the plan, and measured restoration times for affected clients with verified recovery. Cost stays unknown when the fixture supplies no pricing. |

## Run locally on Windows

From the repository root, install the pinned requirements. Follow the P4 native setup or point `OQS_INSTALL_PATH` to an existing liboqs 0.16.0 installation. This machine has that installation in `.venv/liboqs`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements.p1.txt
$env:OQS_INSTALL_PATH = (Resolve-Path .\.venv\liboqs).Path
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

In a second terminal, start the dashboard and open the local Vite address. [Native P4 setup](PQC.md#6-native-prerequisites)

```powershell
Set-Location .\p7-dashboard
npm.cmd ci
npm.cmd run dev
```

Select gateway quarantine, satellite loss, or QKD outage and run the demo. The API also supports those same synthetic scenarios directly.

```powershell
$demo = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/lab/demo?incident_type=gateway_quarantined'
$demo.plan.allocations
$demo.report.restorations
$check = $demo.results | Where-Object { $_.test_name -like 'recovery:*' } | Select-Object -First 1
$ref = [Uri]::EscapeDataString($check.evidence_ref)
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/runs/$($demo.run.run_id)/evidence/$ref"
```

The other `incident_type` values are `satellite_loss` and `qkd_unavailable`. The default gateway demo verifies delivery of a fresh PQC-backed payload to the emergency client. The command client is QKD-only and stays blocked. The first wire preview shows the known canary. A later preview shows a bounded excerpt of the actual protected frame. [API contract](../api/CONTRACTS.md)

### Use a P2 topology

Import `data/topology_demo.p1.json` through `POST /api/topology/import` and pass its returned run reference to the individual workflow endpoints. The lab recognizes QKD provider associations through the gateway's ID, `qkd:<gateway_id>`, or P2's `QKD-<gateway_id>` naming. The scenario endpoint uses a smaller topology for repeatable demonstrations. [Workflow order](../api/WORKFLOW.md) · [P2 fixture](../data/topology_demo.p1.json)

## Evidence and scope

`scan_evidence` maps baseline route IDs to their evidence. Each observer result has its own reference. The evidence endpoint returns the expected settings, chronological hop records, receiver verdict, and any validation failures. The run report and evidence remain queryable after a restart. Sessions and the live lab are in-process, so start a fresh demo after restarting an interrupted run. All links and incidents are fictional. Observed restoration time measures the local lab from incident to first accepted payload.

Run the end-to-end API checks with `python -m pytest -q tests/backend/test_live_lab.py`. Those tests cover all three incidents and retrieve the stored evidence after reconnecting. [Live lab regression tests](../tests/backend/test_live_lab.py)

## Local verification

- The full pytest suite passed 675 cases on Windows with native liboqs 0.16.0 and NetworkX 3.6.1. Pytest reported one Starlette HTTPX test client deprecation warning.
- Seven P8 contract tests passed using actual `/api/results` and `/api/reports` responses from the native run. [P8 reporting contract](api_reporting_contract.md)
- Native Uvicorn and Vite completed all three scenarios through the dashboard proxy. Each scenario saved five passing observer checks and returned a matching PQC delivery proof.
- The imported P2 fixture contained 13 routes. After gateway quarantine, the backend verified four retained allocations and the report cited 11 evidence records. The emergency client lacked residual capacity on its eligible backup paths.
- The production dashboard build and Compose configuration check passed. The Windows Docker daemon was unavailable for the image build on this machine.
