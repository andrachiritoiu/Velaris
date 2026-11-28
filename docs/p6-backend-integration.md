# C3-ORBIT P6 Backend Integration

The team's FastAPI backend runs the P6 simulation through its persisted workflow. The lab sends fictional telemetry through synthetic satellite, gateway, terminal, and client roles. AES-256-GCM and the authenticated P4 handshake execute locally, and P5 supplies paired keys from its emulated QKD pools. The observer checks path and receiver evidence before reporting delivery.

## P1–P8 handoff

| Workstream | What it needs from P6 and what the integration returns |
| --- | --- |
| P1 backend and orchestration | P6 implements the existing scan, protect, retest, incident, execution, and validation adapters. P1 owns the topology version, step order, run ID, retry ID, and SQLite results. |
| P2 topology and Galileo | The lab preserves imported route IDs, route and component capacities, and shared failure domains. Matching P2 topologies use the upstream sidecar and cached Galileo assessment when evaluating recovery routes. The bundled small scenario uses its configured fictional failure domains. |
| P3 recovery planning | The initial protection step uses `baseline-v1`. After an incident, the P3 CP-SAT optimizer uses P2 and P6 route eligibility, exact shared capacity, retained sessions, and fresh P5 key budgets by provider. It prioritizes service restoration and uses shorter RTOs to break otherwise equal choices. P6 rechecks the plan during execution. |
| P4 authenticated PQC | P4 completes ML-KEM-768 and ML-DSA-65 authentication and key confirmation. P6 uses the directional session keys for the data plane, with per-session sequence numbers and AES-GCM nonces. |
| P5 QKD and key management | Each new QKD session consumes matching one-time P5 endpoint keys. The engine checks source availability and client policy before key acquisition. P5 outages affect their corresponding gateway pools. Provider metadata stays public and the key material stays in the lab. |
| P6 simulation and validation | Each probe carries a unique delivery ID. The independent observer checks the path, session, receiver, expected outcome, and payload digest. The retest verifies rejection of a modified synthetic frame and a replay. |
| P7 dashboard | The console supports a one-click P6 scenario and a staged workflow with the recorded civilian fixture. It renders topology, wire previews, key-provider state, incident, allocations, verified recovery, and links to evidence. |
| P8 results and reporting | Results and sanitized evidence are stored in SQLite. Reports reuse recorded verdicts, source information from the plan, and measured restoration times for affected clients with verified recovery. Cost stays unknown when the fixture supplies no pricing. |

## Run locally on Windows

From the repository root, install the pinned requirements. Follow the P4 native setup or point `OQS_INSTALL_PATH` to an existing liboqs 0.16.0 installation. This machine has that installation in `.venv/liboqs`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.integration.txt
$env:OQS_INSTALL_PATH = (Resolve-Path .\.venv\liboqs).Path
$env:ORBITALSHIELD_LAB_MODE = 'p6'
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

In a second terminal, start the dashboard and open the local Vite address. [Native P4 setup](PQC.md#6-native-prerequisites)

```powershell
Set-Location .\p7-dashboard
npm.cmd ci
npm.cmd run dev
```

Select gateway quarantine, satellite loss, or QKD outage and run the lab. Use the staged controls to step through the same workflow with the dashboard's recorded civilian topology. The API also supports the one-click synthetic scenarios directly.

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

### Test your own ground infrastructure

In the dashboard, open **Step by step → Build topology**. Add satellites, ground gateways, terminals, and client services. For each client, choose a key policy and one route with initial traffic. Add extra routes as standby paths. Gateways can share a ground site or use separate emulated QKD links.

Choose **Import and scan traffic**. The lab generates a synthetic test message for each configured initial route. It reports plaintext when the hops observe the known message and reports AES-256-GCM only when the receiver accepts an authenticated frame and the observer matches the payload. If the configured key source is unavailable or disallowed by policy, the scan marks encryption inconclusive. Standby routes have no baseline observation.

For a plaintext finding, review the suggested cipher and the available policy-approved key source. Use **Protect** to apply the lab’s route and key selection, then **Retest** to verify the new traffic. Use **Scan evidence** and **Evidence** to compare the receiver records. You can reopen the builder, adjust a policy or provider, and import the changes as a new run.

### Generate the SOC and incident response brief

After a scan, select **Generate SOC brief**. The same control is available after incident handling and recovery. The brief includes findings, evidence links, service status, measured restoration times against RTO where available, and response actions with owners and completion checks. The dashboard can download a text copy for review. The API is `POST /api/runs/{run_id}/response-brief`. Each brief identifies the run revision it used.

The playbook brief works immediately. To enable optional AI prioritization on the native backend, run Ollama locally on `127.0.0.1:11434` with `OLLAMA_NO_CLOUD=1` in the Ollama server environment. Set `ORBITALSHIELD_SOC_MODEL` to an installed local model tag in the Uvicorn environment and restart the backend. The dashboard requests the model automatically when you generate a brief. API consumers can request it with `?use_model=true`. The local model receives only fixed finding categories, evidence availability flags, service priorities and statuses, and playbook actions. It can rank existing facts and actions within their phase. Receiver evidence and recovery decisions stay under application and operator control. A timeout or invalid response returns the playbook brief with the model marked unavailable. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Ollama local-only mode](https://github.com/ollama/ollama/blob/main/docs/faq.mdx) · [SOC playbook](../reports/soc_playbook.md) · [NIST incident response guidance](https://csrc.nist.gov/pubs/sp/800/61/r3/final)

### Frontend handoff

| Screen | Components and data flow |
| --- | --- |
| Topology builder | `TopologyBuilder.jsx` collects the editable draft. `customTopology.js` converts the draft to the existing `Topology` contract. `stagedLab.js` imports it and runs the scan. |
| Scan and retest | `LabResults.jsx` renders the baseline finding, candidate key source, independent retest, and stored evidence. Keep inconclusive and standby states visible. `GET /api/topology/risks` accepts the selected `topology_version`. |
| Security validation | `SecurityReport.jsx` renders the selected run's security checks and JSON/PDF export links. `GET /api/simulations/{run_id}/security-report` returns the validation report or its pending state. |
| SOC brief | `ResponseBrief.jsx` renders the brief and exports its text. `POST /api/runs/{run_id}/response-brief` supplies the facts, service status, evidence references, actions, and analysis mode. Keep the recorded run revision visible. |

The detailed QKD panel on the shared UI shows the reference fixture. For the selected run's provider state, consume `/api/keys/status?run_id=…` or the full demo response's `key_providers`. The frontend globe can display the imported topology through the existing `SpaceMap` props. Its site placement is illustrative for custom assets without coordinates.

### Run the recorded civilian crypto checks

The team CLI supports two in-process modes. The staged check measures plaintext and then verifies fresh protected delivery over the same route with each key source. These modes stop at Retest. The full recovery cycle uses `p6` mode. [P1 runtime modes](../api/WORKFLOW.md#runtime-modes)

```powershell
.\.venv\Scripts\python.exe -m orchestration.demo --mode pqc
.\.venv\Scripts\python.exe -m orchestration.demo --mode qkd_emulated
.\.venv\Scripts\python.exe -m pytest -q -rs
```

## Evidence and scope

`scan_evidence` maps baseline route IDs to their evidence. Staged scans and observer results carry `evidence_ref` and an inline `observation`. The evidence endpoint returns the expected settings, chronological hop records, receiver verdict, and any validation failures. The run report and evidence remain queryable after a restart. Sessions and the live lab are in-process, so start a fresh demo after restarting an interrupted run. All links and incidents are fictional. Observed restoration time measures the local lab from incident to first accepted payload.

Run the end-to-end API checks with `python -m pytest -q tests/backend/test_live_lab.py`. Those tests cover all three incidents and retrieve the stored evidence after reconnecting. [Live lab regression tests](../tests/backend/test_live_lab.py)

## Local verification

- The merged app reported `761 passed, 1 xfailed, 1 warning` on Windows with native liboqs 0.16.0, OR-Tools 9.15.6755, and NetworkX 3.6.1. The expected failure covers report generation when every backup route is unusable. The warning concerns Starlette's HTTPX test client.
- Seven P8 contract tests passed using actual `/api/results` and `/api/reports` responses from the native run. [P8 reporting contract](api_reporting_contract.md)
- Native Uvicorn and Vite completed all three scenarios through the dashboard proxy. Each scenario saved five passing observer checks and returned a matching PQC delivery proof.
- The dashboard's 10-route civilian fixture completed every staged API step. After gateway quarantine, CP-SAT returned three allocations and the receiver confirmed three deliveries.
- Headless Chrome verified the full demo previews and evidence links, advanced every staged dashboard action, and reopened the saved report after reload.
- Headless Chrome also built a custom topology, scanned both plaintext and encrypted traffic, verified the protection retest, and downloaded a SOC brief with working evidence links. The local model contract was tested with mocked responses.
- The merged dashboard rendered the WebGL globe and the reference QKD panel in Chrome. Both security validation report exports opened successfully through the dashboard proxy.
- The imported P2 fixture contained 13 routes. After gateway quarantine, the backend verified four retained allocations and the report cited 11 evidence records. The emergency client lacked residual capacity on its eligible backup paths.
- The recorded Galileo civilian CLI observed plaintext and then accepted a protected delivery in both `pqc` and `qkd_emulated` modes.
- The production dashboard build and Compose configuration check passed. The Windows Docker daemon was unavailable for the image build on this machine.
