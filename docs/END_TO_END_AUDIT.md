# End-to-End System Audit — OrbitalShield C3-ORBIT

**Audit date:** 2026-11-28  
**Repository state:** `audit/end-to-end` based on `origin/master` at `48d6cbd` (latest fetched merge; includes README PR #50 and QKD/P7 follow-ups)  
**Scope:** entire repository — P1 through P8, backend, frontend, security modules, integrations, persistence, tests, benchmarks, deployment  
**Method:** source inspection, full test execution, live Uvicorn startup, browser-driven full and staged workflows, Vite production build, OpenAPI inspection, dependency/secret scans, type checking, and runtime API calls

This is an engineering assessment, not an independent certification. It reports what the repository actually does at the audited commit.

## 1. Executive summary

**Overall readiness score: 84 / 100** (engineering assessment, not an objective metric).

**Verdict: READY WITH FIXES.**

The core security demonstration is real and working:

- The default `p6` mode runs Import → Detect → Protect → Retest → Incident → Optimize → Execute → Validate → Report through the actual P1 API.
- The P3 CP-SAT optimizer is integrated into the P6 workflow.
- P4 performs real ML-KEM-768/ML-DSA-65 operations through liboqs and hands directional keys to P6.
- P6 actually encrypts frames with AES-256-GCM, rejects tampered frames and replay, and produces receiver evidence.
- P8 report generation is wired through the P6 workflow and includes the disclaimers.
- The React dashboard completed both the one-click Full demo and all nine manual stages in a browser.
- The full Python suite passed: **726 passed, 1 warning, 0 skipped**.

The main integration defect is in the dashboard’s QKD panel. The panel requests the app-wide P5 diagnostic manager, not the active P6 run. The run-aware QKD router capability was added and tested, but it is not mounted in `main.py`, and the frontend never sends a `run_id`. In the verified browser run the panel showed three global `QKD-GW-*` links while the active run reported `qkd:gw-primary` unavailable; a run-scoped QKD request returned `404`. This is misleading for judges because the panel looks like part of the incident view but is not.

Secondary issues are the blank QKD inventory line in the results panel, stale judge-facing reports, stale test counts in the README and integration doc, missing frontend tests/lint/type-cleanliness, and the local-only/no-authentication deployment model. None of these blocks the core demo, but the QKD panel and stale reports should be fixed before judging.

## 2. Actual system architecture

```mermaid
flowchart LR
  Browser["P7 React + Vite dashboard"] -->|"HTTP via Vite proxy"| P1["P1 FastAPI workflow + SQLite"]
  P1 -->|"graph_risks, route eligibility"| P2["P2 NetworkX graph + Galileo"]
  P1 -->|"optimize"| P3["P3 OR-Tools CP-SAT"]
  P1 -->|"scan, protect, retest, incident, execute, validate, report"| P6["P6 lab engine + validation observer"]
  P5["P5 emulated QKD + KeyManager"] -->|"paired emulated keys"| P6
  P4["P4 ML-KEM-768 / ML-DSA-65 / HKDF"] -->|"traffic keys"| P6
  P5 <-->|"KeyProvider"| P4
  P1 -->|"P8 report conventions"| P8["P8 report/disclaimer/evidence formats"]
  Browser -->|"QKD status/metrics/audit (currently app-wide)"| P5
```

The diagram reflects implemented code paths, not the intended org chart. Important distinctions:

- `main:app` defaults to `ORBITALSHIELD_LAB_MODE=p6`. In this mode `LabAdapters` binds P2 graph risks, P3 optimize, P6 scan/protect/retest/execute/validate, and P8 report generation.
- `pqc` and `qkd_emulated` are civilian slices that stop at Retest. They use the P2 fixture and the P6/P4/P5 path but do not run recovery or reporting.
- `POST /api/lab/demo` is a shortcut that imports the built-in two-client topology and runs all nine stages. It is not the same as importing the P2 civilian fixture and stepping manually.
- The P6 lab is an in-process simulation. Its AES-GCM, ML-KEM, ML-DSA, and HKDF operations are real library operations, but the network, clients, timing, and QKD pool are synthetic.
- The P7 preview topology is static local data until a backend run loads. The label **FICTIONAL TOPOLOGY PREVIEW** is accurate.

## 3. Module integration matrix

| Module | Implemented functionality | Depends on | Integration status | Evidence |
| --- | --- | --- | --- | --- |
| P1 backend / workflow | FastAPI routes, SQLite snapshots, stage ordering, evidence persistence, OpenAPI | P2, P3, P5, P6, P8 adapters | **PASS** for p6 workflow; p1-base mode intentionally returns 503 | `main.py`, `orchestration/workflow.py`, `orchestration/storage.py`; full suite and live API |
| P2 graph / EU Space | Route graph, failure domains, SPOF/false redundancy, Galileo cache/health/geometry | `data/galileo`, P1 topology | **PASS**; P6 `lab_planning.graph_risks` uses native P2 results when the topology matches the sidecar, otherwise a conservative imported-route fallback | `graph/`, `space/`, `orchestration/adapters/lab_planning.py:133-171`; browser risk panel |
| P3 optimizer | CP-SAT recovery planning, baselines, P6 feasibility adapter, RTO tie-break | OR-Tools, P1 models, P6 route state | **PASS** in p6 mode; standalone benchmark works | `optimizer/solver.py`, `orchestration/adapters/p6_optimizer.py`; live plan `p3-cp-sat-v1:*` |
| P4 PQC | ML-KEM-768, ML-DSA-65, HKDF-SHA256, signed handshake, sessions, P5 provider | liboqs, P5 `KeyProvider` | **PASS**; real liboqs operations and P5 bridge tests | `backend/app/security/`, `security/pqc_bridge.py`; 160 P4 tests |
| P5 QKD / key management | Emulated BB84, key pools, policies, audit, QKD API, P6 emulated provider | Python RNG, pydantic, P6 | **PASS for the lab**, but the dashboard detail panel is not run-scoped | `security/`, `security/p6_qkd.py`; emulated QKD tests; panel mismatch below |
| P6 lab / observer | In-process routes, AES-GCM frames, replay, faults, recovery, evidence, reporting data | P4/P5, P1 models, validation observer | **PASS** in p6 mode; standalone `lab.demo --summary` works | `lab/engine.py`, `validation/observer.py`, `orchestration/adapters/p6_workflow.py`; browser and tests |
| P7 frontend | Full demo, staged workflow, topology map, risks, results, evidence links, QKD panel | P1 HTTP API, Vite proxy | **PASS for core flows; PARTIAL for QKD panel and error states** | `p7-dashboard/src/`; browser full and nine-stage manual run |
| P8 reporting / QA | Report projection, disclaimer file, certificate templates, SOC playbook, acceptance tests | P6/P1 results and evidence | **PASS** for generated p6 reports; some historical reports are stale | `orchestration/adapters/lab_planning.py:290-333`, `reports/`, `tests/acceptance/` |

No module-to-module import cycles were found in the executed p6 path. The main integration boundary that is implemented but not connected is the QKD run manager described in Finding F-01.

## 4. Mock, simulation, and hardcoded-data inventory

| Item | Classification | Evidence and assessment |
| --- | --- | --- |
| QKD key generation | **SIMULATED — correctly labeled** | `docs/qkd-emulator.md:1-6`, `security/qkd_emulator.py`; the UI displays an `EMULATED` chip. No physical QKD is present. |
| P6 route/lab/incident model | **SIMULATED — correctly labeled** | `lab/engine.py`, built-in `p6-integrated-demo-v1` topology; synthetic canary at `lab/engine.py:32`; no live network. |
| P4 ML-KEM/ML-DSA/HKDF | **REAL** | liboqs and PyCA cryptography; tests compare actual encapsulated/decapsulated secrets and signatures. |
| P6 AES-256-GCM and replay | **REAL** | `security/encryption.py:86-150`; receiver evidence in `validation/observer.py`; tamper/replay browser evidence. |
| P2 Galileo timing | **REAL_RECORDED input + SIMULATED operational assumptions** | `data/galileo/provenance.json` SHA-256; `docs/galileo_provenance.md`; timing-site roles and FRA/Betzdorf distribution are assumptions. |
| P3 optimizer | **REAL** | `optimizer/solver.py`; benchmark and live `p3-cp-sat-v1:*` plans. |
| P7 initial topology | **HARDCODED STATIC PREVIEW — correctly labeled** | `p7-dashboard/src/data/topology.js`; `App.jsx:14,181` says “Fictional topology preview”. Backend data replaces it after a run. |
| P7 star field / holograms | **SIMULATED VISUAL ONLY** | `SpaceMap.jsx`, `DeviceHologram.jsx`; presentation, no security outcome. |
| QKD detail panel data | **REAL EMULATED DATA, WRONG SCOPE — integration gap** | `QkdPanel.jsx:71-74` calls app-wide endpoints; `main.py:251` mounts no run resolver; browser showed three global `QKD-GW-*` links while the run had `qkd:gw-primary`. |
| QKD panel “PQC fallback READY” | **REAL EMULATED/DIAGNOSTIC DATA, NOT RUN-SCOPED** | Same panel; the status belongs to the process-level P5 manager, not the P6 run. |
| `qkd_demo.py` PQC fallback when liboqs is absent | **MOCK — clearly labeled** | `scripts/qkd_demo.py:35,45,58,252` prints `PLACEHOLDER (not ML-KEM)`; only a fallback for missing native liboqs. |
| Test fake PQC providers | **TEST ONLY** | `tests/security/*`; never imported by the application runtime. |
| `reports/before_after.md` | **STALE / HARDCODED HISTORICAL** | Lines 37-44 still say no optimizer and use `[NYM]`; the current p6 workflow has P3 CP-SAT. |
| `reports/certificate_lab_run.md` | **STALE HISTORICAL** | Lines 3 and 24 say report generation is not connected and no optimizer was used; p6 now generates reports through `POST /api/reports/generate`. |
| `docs/open_items.md` | **STALE** | Line 8 says every lab step returns 503; p6 runs the full workflow. The document is explicitly pinned to old commit `65599ef`, which reduces but does not remove presentation risk. |
| Synthetic fixtures/topologies | **HARDCODED SYNTHETIC INPUTS — acceptable** | `data/topology_demo*.json`, `fixtures/`; documented as fictional. |
| Static evidence artifacts | **HISTORICAL EVIDENCE** | `reports/evidence/`, `artifacts/`; not live, and not refreshed for the audited commit. |

There is no evidence of a fabricated encryption success in the executed workflow. The dashboard’s success labels are driven by receiver evidence and observer checks, and the tampered/replay checks are explicitly rejected.

## 5. Frontend–backend connection matrix

| UI feature | Frontend source | Request | Backend endpoint | Backend logic | Real response displayed? | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Full demo / Run lab demo | `TopBar.jsx:54`, `App.jsx:94-120` | `POST /api/lab/demo?incident_type=...` | `main.py:103-109` → `LabAdapters.demo` | Imports built-in topology and runs all nine stages | Yes: run, findings, plan, evidence, report | **PASS** (browser verified) |
| Import example | `stagedLab.js:131-136` | `POST /api/topology/import` | P1 import | Persists topology and run | Yes | **PASS** |
| Scan | `stagedLab.js:57` | `POST /api/security/scan` | P6 `LabAdapters.scan` | Plaintext canary probe | Yes | **PASS** |
| Protect | `stagedLab.js:58-60` | `POST /api/security/protect` | P6 protect + P5/P4 | Creates sessions | Yes | **PASS** |
| Retest | `stagedLab.js:61-63` | `POST /api/security/retest` | P6 retest + tamper/replay | Receiver evidence | Yes | **PASS** |
| Incident | `stagedLab.js:64`; device selection `App.jsx:66-70` | `POST /api/incidents` | P1 + P6/P5 incident | Applies fault | Yes | **PASS** |
| Optimize | `stagedLab.js:65` | `POST /api/recovery/optimize` | P3 CP-SAT adapter | Produces plan | Yes | **PASS** |
| Execute | `stagedLab.js:66-69` | `POST /api/recovery/execute` | P6 executor | Executes and returns receipt | Yes | **PASS** |
| Validate | `stagedLab.js:70-72` | `POST /api/recovery/validate` | P6 independent observer | Recovery checks | Yes | **PASS** |
| Report | `stagedLab.js:73` | `POST /api/reports/generate` | P8 report projection | Report with limitations | Yes | **PASS** |
| Key status | `App.jsx:32`, `stagedLab.js:137-140` | `GET /api/keys/status?run_id=...` | `main.py:121-132` → `run_key_status` | Run-specific provider status | Yes | **PASS** (API verified) |
| Risks | `stagedLab.js:10`; `App.jsx:107` | `GET /api/topology/risks` | P2 graph hook | P2/fallback risks | Yes | **PASS** |
| Evidence links | `LabResults.jsx:8-13,43-56` | `GET /api/runs/{run_id}/evidence/{ref}` | `main.py:80-86` | SQLite evidence lookup | Yes | **PASS** (browser and HTTP verified) |
| QKD panel | `QkdPanel.jsx:63-89`; `App.jsx:231` | `GET /api/keys/qkd/{status,metrics,audit}` | P5 diagnostic router | App-wide KeyManager only | **NO for the active run** | **PARTIAL / integration gap** |
| Scenario select | `TopBar.jsx:49-53` | Query parameter on lab demo | P1/P6 | Three incidents | Yes | **PASS** |
| Replay / focus incident | `App.jsx:72-92,165`; `TopBar` | Client only | — | Animation and selection | Visual only | **PASS as presentation** |

Browser verification: the Full demo rendered the recorded topology, incident, findings, five receiver checks, recovery outcomes, key availability, and evidence links. The Step by step flow completed Import, Scan, Protect, Retest, Incident, Optimize, Execute, Validate, and Report. No application console errors were observed during the successful runs. After the backend was stopped, the QKD panel's 5-second poll logged repeated HTTP 502 proxy errors; that is the expected backend-offline state, but the panel has no backoff or visible error state. The only visible data defect during the run was the QKD panel mismatch and the blank QKD inventory value.

## 6. API and contract inconsistencies

- **OpenAPI matches the running app** for all 21 routes; `tests/backend/test_contracts.py::test_openapi_matches_running_app` passes.
- **QKD run-aware API is not mounted.** `security/qkd_api.py:53-95` supports an optional `get_run_manager` resolver and tests exercise it, but `main.py:251` calls `create_qkd_router(get_qkd_manager)` with no resolver. Consequently:
  - the app-wide QKD router exposes no `run_id` parameter in OpenAPI;
  - `GET /api/keys/qkd/status?run_id=<active-run>` returns `404`;
  - the dashboard cannot obtain run-specific QKD detail even if it sends the ID.
- **QKD inventory field is null in integrated mode.** `lab/engine.py:400-404` explicitly sets `qkd_link_up` and `qkd_keys_available` to `None` when an external `_qkd_exchange` is used. `LabResults.jsx:129` still renders `Emulated QKD inventory · {crypto.qkd_keys_available} keys`, producing a blank count.
- **QKD panel does not send a run reference.** `p7-dashboard/src/lib/api.js:52-54` has no `runId` argument and `QkdPanel.jsx:71-74` calls the endpoints without one. This is consistent with the app’s current contract but inconsistent with the PR #53 intent and the visible association with the active run.
- **QKD panel swallows load errors.** `QkdPanel.jsx:76-78` sets `unavailable`; `QkdPanel.jsx:88` returns `null` when no data exists. A first-load failure produces no visible panel or error message.
- **No frontend/backend path or method mismatches** were found in the actual UI actions; all 17 dashboard actions map to existing endpoints.
- **Test-count drift:** `README.md:552` and `docs/p6-backend-integration.md:72` report 721 tests; the audited commit reports **726**. The README also reports 32 ms for the standalone P6 demo; the latest run varied between 15 and 16 ms. These are documentation accuracy issues, not runtime defects.
- **Historical report assertions contradict current functionality:** `reports/before_after.md:37-44` says no optimizer was found; `reports/certificate_lab_run.md:3,24` says report generation is not connected and no optimizer was used; `docs/open_items.md:8` says every lab step returns 503.

## 7. Security and cryptography findings

### Positive controls

- No real secrets, API keys, private keys, or credentials were found in Git-tracked source during the static scan. Fake providers and fixed keys appear only in tests. The P4/P5 modules redact key material from repr, logs, model dumps, and API responses; tests explicitly assert no key leakage.
- P4 uses genuine liboqs ML-KEM-768 and ML-DSA-65 operations. P6 standalone uses genuine `cryptography` ML-KEM/ML-DSA primitives; the integrated p6 path uses P4’s authenticated liboqs exchange. AES-256-GCM and HKDF-SHA256 are library implementations, not custom cryptography.
- Key lifecycle is implemented, not merely documented: TTLs, rotation, explicit close, one-time P5 delivery, link binding, and fail-closed errors. The P4 suite covers cross-link isolation and secret-disclosure prevention.
- P6 rejects altered frames and duplicates, binds AAD to route/probe/session/sequence, and records independent receiver evidence. The browser run displayed `INVALID_FRAME` and `REPLAY_REJECTED` checks as passing controls.
- The backend and Vite server bind to loopback; Compose publishes `127.0.0.1`. This materially limits exposure of the unauthenticated API.

### Risks and limitations

- **No authentication or authorization.** Every API endpoint, including `/api/lab/demo`, evidence retrieval, and QKD audit metadata, is unauthenticated. This is acceptable only for the loopback lab. If the API is exposed beyond `127.0.0.1`, it is an immediate security issue. The README and Compose assumptions should be preserved.
- **No CORS middleware.** The Vite proxy avoids CORS, which is correct for the demo. Direct browser access to a different origin would not work, but that is not required.
- **QKD is emulated with `random.Random`.** P5’s key bits are not cryptographically secure and the docs say so. They must never be presented as physical QKD or production-grade key material. The QKD panel’s `EMULATED` chip is correct.
- **The QKD panel is a scope/accuracy issue, not a key-leak issue.** It exposes aggregate QBER, pool counts, and audit hashes, not key bytes. Its problem is that those values belong to the app-wide diagnostic manager rather than the run being displayed.
- **Evidence includes session IDs and hop metadata.** These are not encryption keys, but they are correlation handles. The evidence endpoint is unauthenticated on loopback; do not publish evidence from a non-isolated deployment.
- **Dependency supply chain.** Python dependencies are pinned. `p7-dashboard/package.json` uses `"latest"` ranges for React/Vite/PostCSS/autoprefixer; `package-lock.json` provides the reproducible resolution, but a clean `npm install` can drift. No `npm audit` or `pip-audit` result is available.
- **Type safety is not clean.** With the project venv, Pyright reports **27 errors** across workflow and P6 adapter code (for example `orchestration/adapters/p6_workflow.py:118,214,281,362,381-392` and `orchestration/workflow.py:128-129`). Runtime tests pass; many diagnostics are optional/import-path issues, but the result is not a clean type-check gate.
- **No frontend security boundary.** The dashboard is a presentation client; it holds no key material and calls only the local API. The static preview contains only fictional topology data.

## 8. Runtime and test verification

All commands were run from the repository root on Windows 11 build 10.0.26300, CPython 3.12.8, native liboqs 0.16.0, liboqs-python 0.16.0.2, cryptography 50.0.2, NetworkX 3.6.1, OR-Tools 9.15.6755.

| Verification | Command | Result |
| --- | --- | --- |
| Full Python suite | `.venv/Scripts/python.exe -m pytest -q` | **PASS** — 726 passed, 1 warning, 0 skipped, 35.26 s |
| P4 suite | `.venv/Scripts/python.exe -m pytest backend/tests -q` | **PASS** — 160 passed |
| P5 suite | `.venv/Scripts/python.exe -m pytest tests/security -q` | **PASS** — 262 passed |
| P1 backend/live suite | `.venv/Scripts/python.exe -m pytest tests/backend -q` | **PASS** — 58 passed |
| P2 graph suite | `.venv/Scripts/python.exe -m pytest tests/graph -q` | **PASS** — 121 passed |
| P2 Galileo/space suite | `.venv/Scripts/python.exe -m pytest tests/space -q` | **PASS** — 36 passed |
| P3 optimizer suite | `.venv/Scripts/python.exe -m pytest tests/optimizer -q` | **PASS** — 28 passed |
| P6 lab/observer/QKD bridge | `pytest tests/test_lab_engine.py tests/test_lab_demo.py tests/test_lab_observer.py tests/test_p6_qkd_bridge.py -q` | **PASS** — 48 passed |
| P8 acceptance suite | `.venv/Scripts/python.exe -m pytest tests/acceptance -q` | **PASS** — 13 passed |
| PQC environment | `.venv/Scripts/python.exe scripts/check_pqc_environment.py` | **PASS** — P4 environment validation READY |
| Dependency consistency | `.venv/Scripts/python.exe -m pip check` | **PASS** — no broken requirements |
| P3 benchmark | `.venv/Scripts/python.exe -m optimizer.benchmark` | **PASS** — optimizer restores 3/5 clients, priority 12, 75/110 Mbps, 0 violations in the representative scenario |
| P6 lab demo | `.venv/Scripts/python.exe -m lab.demo --summary` | **PASS** — 1 verified recovery; 15-16 ms local event time |
| PQC civilian demo | `.venv/Scripts/python.exe -m orchestration.demo --mode pqc` | **PASS** — stage `retested`/`completed`, source `pqc`, receiver `ACCEPTED`, `AES-256-GCM` |
| Uvicorn startup | `.venv/Scripts/python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000` with `ORBITALSHIELD_LAB_MODE=p6` | **PASS after installing missing pinned `uvicorn==0.55.0`**; health returned `{"status":"ok"}` |
| Live API demo | `POST /api/lab/demo?incident_type=gateway_quarantined` | **PASS** — HTTP 201, stage `reported`/`completed`, 5 results, 2 report rows |
| Evidence API | `GET /api/runs/{run_id}/evidence/{evidence_ref}` | **PASS** — HTTP 200, `passed: true` |
| Run-scoped P1 keys | `GET /api/keys/status?run_id=...` | **PASS** — run-specific `qkd:gw-primary` / `pqc:lab` statuses |
| Run-scoped QKD detail | `GET /api/keys/qkd/status?run_id=...` | **FAIL (expected gap)** — HTTP 404; app-wide QKD router has no resolver |
| Vite proxy | `GET http://127.0.0.1:5173/health` and proxied demo | **PASS** — proxy reached the backend and returned the real demo |
| Frontend build | `npm run build` in `p7-dashboard` | **PASS** — Vite 8.4.0, 31 modules, 280.72 kB JS / 18.55 kB CSS |
| Browser Full demo | Chrome DevTools, `http://127.0.0.1:5173` | **PASS** — all stages, five receiver checks, recovery outcomes, evidence links, report |
| Browser Step by step | Chrome DevTools | **PASS** — all nine stages completed against the P2 fixture |
| Compose config | `docker compose config --quiet` | **PASS** — valid configuration |
| Docker image build | `docker info` / build | **BLOCKED** — Docker Desktop Linux engine unavailable (`error during connect`) |
| Python type check | `.venv/Scripts/python.exe -m pyright --pythonpath .venv/Scripts/python.exe main.py api models orchestration backend/app security lab graph optimizer validation` | **FAIL** — 27 errors, 0 warnings; runtime tests unaffected |
| Frontend tests | `package.json` scripts | **NOT TESTED** — no test script and no test files |
| Frontend lint | no ESLint/config | **NOT TESTED** — no lint configuration |
| Coverage | `pytest-cov` absent | **NOT TESTED** — no coverage percentage available |
| Dependency vulnerability audit | `npm audit`/`pip-audit` not run | **NOT TESTED** — no result available |

The first Uvicorn launch failed because `uvicorn` was not installed in the local venv despite being pinned in `requirements.p1.txt`; installing `uvicorn==0.55.0` resolved it. A clean environment built from `requirements.integration.txt` should not have this gap.

## 9. End-to-end demonstration assessment

| Intended step | Actual status | Evidence |
| --- | --- | --- |
| 1. User opens the application | **Fully operational** | Chrome loaded the Vite console; no console errors |
| 2. Application displays network topology | **Fully operational** | Static fictional preview before a run; backend topology after a run |
| 3. Identifies insecure paths | **Fully operational** | Scan returns plaintext findings with evidence; browser displayed them |
| 4. User selects an insecure route | **Partially operational / not a route-selection control** | The UI allows device selection and incident targeting, but the scan/protect workflow operates on the lab’s configured primary routes; there is no route picker that drives the security evaluation |
| 5. Backend evaluates security configuration | **Fully operational** | P2 risks, P6 policy checks, P3 feasibility checks |
| 6. QKD simulation or configured key establishment | **Simulated QKD + real PQC** | P5 emulated QKD; P4 real ML-KEM/ML-DSA; both paths demonstrated |
| 7. Cryptographic encryption | **Fully operational (real AES-GCM)** | P6 frame encryption and directional keys |
| 8. Verify success | **Fully operational** | Receiver `ACCEPTED`, payload digest match, tamper/replay rejections |
| 9. Updated security information returned | **Fully operational** | Results, plan, report, evidence refs |
| 10. Dashboard displays actual outcome and metrics | **Partially operational** | Results/evidence/report display correctly; QKD panel is app-wide, and the QKD inventory count is blank |

**Does the product change network security?** No. It demonstrates a protected communication workflow in an isolated synthetic lab. It does not control or modify a real network, satellite, or terminal. The AES-GCM protection inside the lab is real; the operational effect outside the lab is not.

## 10. Prioritized findings

| ID | Severity | Module | Problem | Evidence | Impact | Proposed fix |
| --- | --- | --- | --- | --- | --- | --- |
| F-01 | **HIGH** | P7/P5/P1 integration | QKD detail panel reads the app-wide P5 diagnostic manager, not the active P6 run. Run-aware router support is not mounted. | `main.py:251`; `security/qkd_api.py:53-95`; `QkdPanel.jsx:71-74`; `api.js:52-54`; runtime browser showed 3 global links while the run had `qkd:gw-primary`; `GET /api/keys/qkd/status?run_id=...` returned 404 | Judges can see QKD state that contradicts the active incident; the new run-aware feature is effectively unused | Expose the run’s P5 `KeyManager` from `P5LabQkd`/`_RunLab`; pass a `get_run_manager` resolver to `create_qkd_router`; add `runId` to the QKD client calls; pass `recorded.run.run_id` from `App.jsx` |
| F-02 | **MEDIUM** | P7/P6 | Key availability line displays a blank QKD count in p6 mode. | `lab/engine.py:400-404` sets `qkd_keys_available=None` when an external exchange is used; `LabResults.jsx:129` renders it | Incomplete/credibility-damaging dashboard detail | Hide the line when null, or derive the count from the run’s `key_providers`/`P5LabQkd` |
| F-03 | **MEDIUM** | P8/P1 docs | Judge-facing reports and open-items doc contradict the implemented p6 workflow. | `reports/before_after.md:37-44` says no optimizer; `reports/certificate_lab_run.md:3,24` says reports are not connected and no optimizer; `docs/open_items.md:8` says every lab step returns 503 | A judge reading the reports may conclude the opposite of the live demo | Refresh or archive these documents; regenerate certificate/evidence from the current p6 demo; remove stale `[NYM]` claims |
| F-04 | **MEDIUM** | P7 | No frontend tests, no lint config, and a non-clean Pyright result. | `p7-dashboard/package.json` has only `dev`, `build`, `preview`; no test/lint files; Pyright 27 errors with 0 warnings | UI regressions and type drift are harder to catch before the demo | Add at least component/smoke tests and a lint/type-check command; fix or explicitly waive the Pyright diagnostics |
| F-05 | **LOW/MEDIUM** | Docs | Test counts and benchmark timing are stale. | `README.md:552` and `docs/p6-backend-integration.md:72` report 721; current suite is 726; README says 32 ms for P6 while latest run showed 15-16 ms | Small credibility loss; judges may ask why numbers differ | Update counts/timestamps from the final commit; distinguish measured ranges from single-run values |
| F-06 | **LOW** | P7 | QKD panel silently disappears on initial load failure, has no loading/error state, and polls every 5 s without backoff. | `QkdPanel.jsx:67-88` (poll and `null` return); after the backend was stopped, the browser logged repeated HTTP 502 proxy errors | Missing panel is indistinguishable from a broken backend; console noise during a backend outage | Render a compact error/loading panel with retry/backoff; stop polling while offline |
| F-07 | **LOW** | P1 | No authentication/authorization on any API route. | `main.py` routes have no auth dependency; no CORS/auth middleware in `main.py`; Compose binds `127.0.0.1` | Local demo is acceptable; accidental public exposure would expose demo mutations and evidence | Keep loopback binding; document explicitly; add auth if ever exposed |
| F-08 | **LOW** | P7 | The dashboard does not let the user select a specific insecure route to drive Scan; it scans the lab’s configured routes. | `App.jsx` selection drives incident target; `stagedLab.js:57` calls scan without a route parameter; P6 scan loops `lab.primary` | The demo is automated rather than route-interactive; this differs from the intended “user selects an insecure route” story | Add a route picker and pass a route filter, or document the automated scan clearly |
| F-09 | **LOW** | P6/P8 | Manual P2 satellite-loss run can show recovery evidence as passing while report rows have null observed restore times. | Browser manual run: recovery results pass; Recovery outcomes showed `—` for all clients; `p6_workflow.py:401` only records restore times for `affected_clients` | Confusing if judges interpret “Recovery outcomes” as proof of measured restoration | Explain “not affected / no observed restore time” in the UI, or only show recovery rows for actually affected clients |
| F-10 | **LOW** | P7 dependencies | `package.json` uses `"latest"` ranges for core frontend dependencies; lockfile is present. | `p7-dashboard/package.json:8-17`; `package-lock.json` pins resolved versions | A fresh `npm install` can drift; `npm ci` is required for reproducibility | Pin exact versions or use `npm ci` in all setup instructions |

## 11. Recommended fixes before judging

1. **Fix F-01 first.** Expose the active run’s P5 manager, pass a resolver to the QKD router, add `run_id` to the QKD client, and pass it from `App.jsx`. This removes the most visible contradiction.
2. **Fix F-02.** Do not render a blank QKD inventory count; use the run’s key-provider snapshot or hide the field when unavailable.
3. **Fix F-03.** Refresh or remove the stale judge-facing reports; regenerate the certificate from the current p6 demo.
4. **Fix F-05.** Update the README and integration doc test counts and the P6 timing statement from final-run evidence.
5. **Fix F-06.** Add a visible QKD panel loading/error state.
6. **Run the final demo three times** (gateway quarantine, satellite loss, QKD unavailable) using the exact judging browser/build, and verify the Full demo and Step by step paths on the final commit.
7. **Decide and document the route-selection story** (F-08): either add a route picker or explicitly call the scan automated.
8. **Do not expose the API beyond loopback.** If the judging setup needs remote access, add authentication and HTTPS first.

## 12. Audit artifacts

- `docs/DEMO_READINESS.md` — concise operational readiness, demo script, claims to avoid. Companion link: [Demo readiness](DEMO_READINESS.md).
- Full suite output: 726 passed, 1 warning, 0 skipped (2026-11-28).
- Browser run: Full demo and all nine Step by step stages completed; evidence links resolved.
- Live API: `/health` 200; `/api/lab/demo` 201; evidence 200; run-scoped P1 keys 200; run-scoped QKD detail 404.
- Frontend build: Vite 8.4.0, 31 modules, 280.72 kB JS, 18.55 kB CSS.
- Compose config: valid; Docker image build blocked by unavailable local Docker daemon.
