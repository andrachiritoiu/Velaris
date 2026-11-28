# Demo Readiness — OrbitalShield C3-ORBIT

**Audit date:** 2026-11-28  
**Audited commit:** `48d6cbd` (latest `origin/master` at audit time)  
**Companion document:** [End-to-end audit](END_TO_END_AUDIT.md)  
**Verdict:** **READY WITH FIXES** — engineering assessment, score **84/100**

The core demonstration works. Fix the QKD dashboard scope and refresh stale reports before presenting.

## What actually works

Verified in source, tests, live HTTP, and a browser:

- `p6` mode runs the complete Import → Detect → Protect → Retest → Incident → Optimize → Execute → Validate → Report workflow.
- `POST /api/lab/demo` runs that workflow against the built-in synthetic topology and returns the run, findings, incident, P3 plan, P6 receipt, observer results, report, events, crypto map, key providers, and scan evidence.
- All three incidents work: gateway quarantine, satellite loss, and QKD unavailable.
- The P3 CP-SAT optimizer produces deterministic plans with capacity, policy, key-budget, and incident constraints.
- P4 performs real ML-KEM-768 and ML-DSA-65 operations through liboqs, derives keys with HKDF-SHA256, and binds sessions to a link.
- P6 performs real AES-256-GCM frame protection, rejects tampered frames and replay, and stores independent receiver evidence.
- P8 report generation is wired in `p6` mode, includes the disclaimer file, and reports observed restoration only where evidence supports it.
- The Full demo and all nine Step by step stages completed in Chrome. No application errors occurred during the successful runs; the QKD panel logs 502 proxy errors if the backend is stopped.
- The full Python suite passed: **726 passed, 1 warning, 0 skipped**.
- The frontend production build passed with Vite 8.4.0.

## What is simulated

- **QKD.** P5 is a software BB84-style emulator with `random.Random` key material. It is not physical QKD. The UI labels it `EMULATED`.
- **P6 lab.** The network, clients, routing, faults, and timing are an in-process synthetic simulation. AES-GCM, ML-KEM, ML-DSA, and HKDF inside it are real library calls.
- **Frontend preview.** Before a run, the dashboard shows a static fictional topology with a `FICTIONAL TOPOLOGY PREVIEW` label.
- **Visuals.** The star field, holograms, and packet animation are presentation only.

## What is not implemented

- Real satellite, radio, or ground-segment control.
- Physical QKD hardware or certified QKD.
- Authentication or authorization on the API. The demo is loopback-only.
- A QKD detail panel bound to the active run. It currently displays the app-wide P5 diagnostic manager (see the audit’s F-01).
- A user-facing route picker that drives the scan. The scan operates on the lab’s configured primary routes.
- A verified Docker image build on the audit machine. Docker Compose configuration validates, but the local Docker daemon was unavailable.
- A clean frontend test/lint gate and a clean Pyright run.

## What must be fixed before the demo

1. **QKD panel scope (highest impact).** Pass the active run’s QKD manager to the router and send `run_id` from the dashboard. Otherwise the panel shows three global `QKD-GW-*` links while the active run reports `qkd:gw-primary` unavailable.
2. **Blank QKD inventory.** `crypto.qkd_keys_available` is `None` in integrated mode, so the results panel renders a blank count. Hide the field or derive it from the run snapshot.
3. **Stale reports.** Do not present `reports/before_after.md`, `reports/certificate_lab_run.md`, or `docs/open_items.md` as current: they still say no optimizer, no report generation, or every lab step returns 503.
4. **Stale counts.** The README and P6 integration doc say 721 tests; the audited suite is 726. Refresh the final numbers.
5. **QKD panel error state.** If the first QKD fetch fails, the panel currently renders nothing. It also polls every 5 seconds without backoff, so a stopped backend produces repeated 502s in the browser console. Show a loading/error state with retry and backoff.

Optional but useful: add a route picker or explicitly describe the scan as automated, and add a small frontend smoke test.

## How to run the verified demo

### Prerequisites

- Python 3.12 with the repository venv active.
- Node.js 20.19+ / 22.12+ and npm.
- Native liboqs 0.16.0 for P4 and the default `p6` PQC recovery path.
- Ports `8000` (backend) and `5173` (Vite) available.

### Install

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.integration.txt
```

The integration requirements include the P1 API, P4/P5, NetworkX, OR-Tools, and the P3 optimizer. Follow `docs/PQC.md` for the native liboqs setup if `import oqs` does not already work.

```powershell
cd p7-dashboard
npm ci
```

### Start backend

From the repository root:

```powershell
$env:ORBITALSHIELD_LAB_MODE = "p6"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Verify:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Expected: `{"status":"ok"}`.

### Start frontend

In a second terminal:

```powershell
cd p7-dashboard
npm run dev
```

Open `http://127.0.0.1:5173`.

### Full demo

1. Select **Gateway quarantine**, **Satellite loss**, or **QKD unavailable**.
2. Select **Run lab demo**.
3. Confirm the workflow reaches **Report generated**.
4. Inspect the receiver checks, recovery outcomes, and evidence links.

The default built-in demo protects with emulated QKD for the emergency client, then recovers the affected emergency route over PQC. The QKD-only command client remains blocked.

### Step by step

1. Choose **Step by step**.
2. Select **Import example**.
3. Advance through **Scan**, **Protect**, **Retest**, **Inject incident**, **Optimize recovery**, **Execute plan**, **Validate**, and **Generate report**.
4. Each step is a real API call; reload-safe run IDs are kept in browser storage while the backend still holds the run.

### API reproduction

```powershell
$demo = Invoke-RestMethod -Method Post `
  -Uri 'http://127.0.0.1:8000/api/lab/demo?incident_type=gateway_quarantined'

$demo.run
$demo.plan.allocations
$demo.report.restorations

$check = $demo.results |
  Where-Object { $_.test_name -like 'recovery:*' } |
  Select-Object -First 1
$ref = [Uri]::EscapeDataString($check.evidence_ref)
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/runs/$($demo.run.run_id)/evidence/$ref"
```

Expected: run `reported`/`completed`; a PQC emergency allocation; a report; an evidence document with `passed: true` and an `ACCEPTED` receiver verdict.

## What to show as the working security flow

Use this sequence; it is backed by the audited run:

1. **Plaintext detection.** The P6 scan observes the synthetic canary and records scan evidence.
2. **Protection.** QKD-emulated or PQC key establishment produces a fresh session; P6 encrypts with AES-256-GCM.
3. **Retest.** A fresh receiver accepts the protected payload; an altered frame is rejected and a duplicate is rejected.
4. **Incident.** Gateway quarantine, satellite loss, or QKD exhaustion changes route/key feasibility.
5. **Recovery.** P3 produces a plan; P6 executes it and validates actual receiver delivery.
6. **Report.** P8-generation includes evidence references, restorations, limitations, and disclaimers.

The product demonstrates a protected communication workflow in a synthetic lab. It does not change a real network’s security posture.

## Claims the team must avoid

- **Do not say “real QKD” or “quantum key distribution” without “emulated.”** The implementation uses a BB84-style software RNG, not photons or hardware.
- **Do not say the demo controls or secures a real satellite, ground station, or client.** All entities are fictional and in-process.
- **Do not claim FIPS certification or production security.** The algorithms are standardized, but liboqs and the Python packages are not certified modules.
- **Do not call the dashboard QKD panel “run-specific”** until F-01 is fixed; it currently shows the app-wide diagnostic manager.
- **Do not quote 721 tests or 32 ms as final numbers.** The audited suite is 726 passed; P6 local timing varies run to run.
- **Do not present `reports/before_after.md` or `reports/certificate_lab_run.md` as current evidence.** They predate the integrated optimizer/report workflow.
- **Do not present lab milliseconds as operational recovery time, SLA, or satellite latency.**

## Known limitations

- QKD is simulated; P5’s PRNG is not cryptographically secure.
- The API is unauthenticated and must remain loopback-only for the demo.
- P6 sessions and live lab state are in memory; SQLite persists runs, results, evidence, and reports. A restart requires a new lab run.
- The dashboard’s QKD panel is not run-scoped at this commit.
- The Docker image build was not verified locally; only the Compose configuration was checked.
- No frontend tests, lint gate, or clean type-check result exists.
- No project `LICENSE` file exists.

## Pre-demo checklist

- [ ] Start backend in `p6` mode and confirm `/health`.
- [ ] Start Vite and confirm the dashboard loads.
- [ ] Run all three incident scenarios.
- [ ] Complete the nine-step manual workflow once.
- [ ] Open one scan evidence link and one recovery evidence link.
- [ ] Confirm the report says `PQC` for the recovered emergency route and `QKD_KEY_UNAVAILABLE` for the blocked QKD-only client.
- [ ] Confirm the QKD panel is described as app-wide diagnostics until F-01 is fixed.
- [ ] Replace or hide the stale reports named above.
- [ ] Update the test count to the final commit’s result.
- [ ] Keep the API on `127.0.0.1`.
- [ ] Say “emulated QKD” and “synthetic lab” in the pitch.
