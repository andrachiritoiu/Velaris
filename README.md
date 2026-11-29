# VELARIS

**Turning signals into decisions.**

A quantum-safe satellite continuity and cyber-recovery laboratory for the ground segment.

VELARIS is a hackathon prototype built for the 12th CASSINI Hackathon. It models a fictional satellite service end to end: detect insecure traffic, protect it with post-quantum or emulated QKD key material, inject a ground-segment incident, restore service under capacity and policy constraints, verify delivery at the receiver, and preserve evidence for a continuity report.

The project is deliberately a **laboratory**, not an operational satellite system. It does not control satellites, radios, or live networks. QKD is emulated in software. The cryptographic algorithms are real, but the deployment, credentials, topology, and clients are synthetic.

> **Status:** All eight workstreams are present. The default `p6` lab mode runs the full Import -> Detect -> Protect -> Retest -> Incident -> Optimize -> Execute -> Validate -> Report workflow against a built-in synthetic topology. The civilian `pqc` and `qkd_emulated` modes run through Retest. See [Implemented and integrated status](#implemented-and-integrated-status).

## Mission, Vision, Purpose

| | |
| --- | --- |
| **Mission** | To protect critical infrastructure through intelligent security assessment, threat awareness and guided response. |
| **Vision** | A world where every critical connection is visible, understood and resilient. |
| **Purpose** | Turning complex threats into clear decisions and effective action. |

## Contents

- [Mission, Vision, Purpose](#mission-vision-purpose)
- [Challenge alignment](#cassini-hackathon-alignment)
- [Problem](#problem)
- [Solution](#proposed-solution)
- [Workflow](#detect-protect-recover-validate)
- [Architecture](#system-architecture)
- [Technology stack](#technology-stack)
- [Repository layout](#repository-layout)
- [Installation](#installation)
- [Configuration](#environment-variables)
- [Running the application](#running-the-application)
- [API](#api-overview)
- [Cryptography and QKD](#cryptography-architecture)
- [Topology and optimization](#network-topology-and-recovery-optimization)
- [QKD-to-PQC fallback](#qkd-to-pqc-fallback)
- [Testing](#testing)
- [Benchmarks](#measured-performance)
- [Demonstration](#step-by-step-demonstration)
- [Team roles](#team-roles-and-contributions)
- [Limitations](#limitations-and-future-improvements)
- [References](#references-and-licenses)

## CASSINI Hackathon alignment

The 12th CASSINI Hackathon, **EU Space for Peace and Resilience**, takes place on 27-29 November 2026. This project targets challenge **#1, Cybersecurity for Space-Based Strategic Enablers**. The challenge calls for a space-based contingency drill and a cyber recovery and response plan. VELARIS addresses that with an isolated, repeatable exercise: a synthetic space segment, a documented incident, a policy-constrained recovery, and receiver-observed evidence.

Galileo is used as an input to a decision, not as decoration. The repository contains a cached, checksum-verified Galileo broadcast navigation file. P2 decodes satellite health and geometry, assesses two fictional timing sites, and uses the result to identify a false-redundancy risk: two routes that look independent share the same timing dependency.

Primary challenge source: [CASSINI 12th edition](https://www.cassini.eu/hackathons/node/105). The P8 research and claim labels are in [docs/research.md](docs/research.md).

## Problem

Satellite services depend on a ground segment that can fail or be attacked independently of the spacecraft:

- Ground-segment software and timing faults can take a service offline. The December 2024 OneWeb outage lasted about 48 hours and was attributed by the operator to a ground-segment software issue.
- Satellite loss forces operators to restore customers on remaining capacity. The Intelsat IS-33e loss in October 2024 produced a months-long restoration sequence for affected customers.
- A 2025 study of observed GEO links reported that about half of the observed links carried cleartext IP traffic. That is a finding about the observed sample, not a claim about all satellite traffic.
- Long-lived confidential data is exposed to harvest-now-decrypt-later collection. The EU post-quantum roadmap asks Member States to begin migration by the end of 2026 and to protect critical infrastructure as soon as possible, and no later than 2030.

Operators and responders need a safe way to rehearse the questions that matter during an incident: Which routes are genuinely independent? Which clients can use PQC instead of QKD? What happens when a gateway is quarantined or a QKD pool is exhausted? Did the receiver actually accept a fresh protected message? What evidence supports the claim that service was restored?

**Target users:** satellite operators and ground-segment providers, government and emergency communications teams, critical-infrastructure operators, and commercial service providers. All clients and organizations in this repository are fictional.

## Proposed solution

VELARIS combines eight workstreams into a single exercise:

| Capability | Implementation |
| --- | --- |
| Topology and workflow | Typed FastAPI backend, SQLite persistence, immutable topology versions, ordered run stages, OpenAPI contract |
| Space-risk analysis | NetworkX route graph, failure-domain analysis, capacity max-flow, SPOF and false-redundancy detection |
| EU Space data | Cached Galileo RINEX data with SHA-256 provenance, health decoding, orbital geometry, timing-site assessment |
| Post-quantum cryptography | ML-KEM-768, ML-DSA-65, HKDF-SHA256, authenticated handshake, TTL-bound sessions, P5 `KeyProvider` |
| QKD and key policy | BB84-style software emulator, one-time key pools, QKD/PQC policy decisions, redacted audit chain |
| Secure data plane | AES-256-GCM frames, sequence-derived nonces, AAD binding, replay window, receiver evidence |
| Recovery optimization | OR-Tools CP-SAT plan with capacity, policy, incident, and key-availability constraints; greedy/naive baselines |
| Dashboard and reporting | React space console, continuity certificate template, SOC playbook, evidence-oriented reports |

### Implemented and integrated status

| Feature | Status on 2026-11-28 |
| --- | --- |
| Topology import, run state, SQLite, OpenAPI, Docker API image | Implemented and verified |
| P2 graph risks + Galileo timing assessment | Implemented; integrated into the P1 demo via `graph_risks` |
| P5 QKD emulator, key manager, policies, audit, QKD API | Implemented and tested |
| P4 ML-KEM/ML-DSA/HKDF handshake and P5 provider | Implemented and tested |
| P6 AES-256-GCM lab, replay rejection, receiver evidence | Implemented and tested |
| Detect -> Protect -> Retest through the P1 API | Implemented and verified in the `pqc` and `qkd_emulated` civilian modes |
| Full workflow through `POST /api/lab/demo` | Implemented and verified in `p6` mode for all three incident types |
| P4-backed PQC path through the P1 API | Implemented and verified on Windows with native liboqs 0.16.0; `pqc` mode reaches Retest |
| P3 recovery optimizer | Implemented and integrated in `p6` mode; standalone benchmark also available |
| P6 recovery execution and validation | Implemented and integrated in `p6` mode; an independent observer persists evidence |
| P8 report generator | Integrated in `p6` mode through the P6 workflow; P8 templates and acceptance tests remain |
| Security evidence reports | Implemented; auto-generated at the P8 report stage, persisted in SQLite, exposed via JSON/PDF API and a dashboard panel |
| Classical vs PQC performance benchmark | Implemented; real X25519/Ed25519 and ML-KEM-768/ML-DSA-65 profiles, SQLite/API/CLI, JSON/CSV export, dashboard charts |
| P7 dashboard | Implemented; Full demo and Step by step use the live P1 API, with a local topology preview before a run |

**Not implemented:** production network transport, live satellite control, real QKD hardware, accredited certification, or operational deployment.

## Detect, Protect, Recover, Validate

The operational story is four high-level phases. The backend records them as nine ordered stages so that every step is tied to an immutable topology version and a run.

- **Detect:** See what's exposed before anyone else does.
- **Protect:** Quantum-safe, before quantum arrives.
- **Recover:** Reroute in seconds, not days.
- **Validate:** Proof, not promises.

| Phase | Backend stages | Endpoint | Current demo status |
| --- | --- | --- | --- |
| Import | `imported` | `POST /api/topology/import` | Implemented |
| Detect | `detected` | `POST /api/security/scan` | Implemented |
| Protect | `protected` | `POST /api/security/protect` | Implemented |
| Protect / retest | `retested` | `POST /api/security/retest` | Implemented |
| Incident | `incident` | `POST /api/incidents` | Implemented; gateway quarantine, satellite loss, and QKD outage |
| Recover / plan | `planned` | `POST /api/recovery/optimize` | P3 CP-SAT, integrated in `p6` mode |
| Recover / execute | `recovered` | `POST /api/recovery/execute` | P6 execution, integrated in `p6` mode |
| Validate | `validated` | `POST /api/recovery/validate` | Independent observer, integrated in `p6` mode |
| Report | `reported` | `POST /api/reports/generate` | P8 report conventions, integrated in `p6` mode |

The P1 workflow enforces stage order and topology-version consistency. A request for the wrong stage receives `409`. A missing integration at the correct stage receives `503`. An adapter failure receives `502`. Passing retests require an expected value, an observed value, a completion time, and an evidence reference.

`p6` is the full workflow. `pqc` and `qkd_emulated` are civilian slices that use P2, P4/P5, and P6 through Retest. The `POST /api/lab/demo` shortcut runs the entire `p6` workflow in one request and returns the run, plan, receipt, results, report, recorded events, crypto state, and key-provider snapshot.

## System architecture

```mermaid
flowchart LR
  Operator["SOC / operator"] --> P7["P7 React space console"]
  P7 -->|"HTTP / OpenAPI via Vite proxy"| P1["P1 FastAPI + SQLite workflow"]

  P1 -->|"graph_risks / eligibility"| P2["P2 network graph + route risk"]
  Galileo["Cached Galileo RINEX<br/>SHA-256 provenance"] --> P2
  P1 -->|"scan / protect / retest"| P6["P6 simulation lab + AES-256-GCM"]
  P1 -->|"key status / incidents"| P5["P5 QKD emulator + KeyManager"]
  P5 <-->|"KeyProvider, source = PQC"| P4["P4 ML-KEM-768 / ML-DSA-65 / HKDF"]
  P4 -->|"session keys"| P6
  P6 -->|"receiver verdicts / evidence"| P1

  P1 -->|"optimize (p6 mode)"| P3["P3 CP-SAT recovery optimizer"]
  P1 -->|"report (p6 mode)"| P8["P8 evidence / reporting"]

  Native["native liboqs 0.16.0"] --> P4
```

Solid arrows are implemented in the default `p6` mode. `pqc` and `qkd_emulated` are civilian slices through Retest. P4's library path uses native liboqs; P6's standalone lab uses Python `cryptography` ML-KEM/ML-DSA primitives, and the `--p4` lab option swaps in P4's authenticated handshake.

## Technology stack

| Layer | Technology | Version / notes |
| --- | --- | --- |
| Language | Python | 3.12.8 verified; Docker uses 3.12 |
| API | FastAPI, Uvicorn | 0.165.0, 0.55.0 |
| Validation | Pydantic | 2.14.4 |
| Persistence | SQLite | JSON run snapshots, no external database |
| PQC | liboqs, liboqs-python | native 0.16.0, Python wrapper 0.16.0.2 |
| Symmetric crypto | PyCA `cryptography` | 50.0.2; HKDF-SHA256, AES-256-GCM, ML-KEM/ML-DSA in the P6 lab path |
| Graph | NetworkX | 3.6.1 |
| Optimization | Google OR-Tools CP-SAT | 9.15.6755 |
| Frontend | React, Vite, Tailwind CSS | React 19.3.1, Vite 8.4.0, Tailwind 3.4.17 |
| Frontend rendering | Canvas 2D | No WebGL or 3D library |
| Tests | pytest | 9.2.0 |
| PDF report export | fpdf2 | 2.9.0 |
| Deployment | Docker, Docker Compose | multi-stage image; SQLite named volume |

## Repository layout

```text
.
├── main.py                         # FastAPI app, routes, lifespan wiring
├── api/                            # OpenAPI contract and request/response models
├── models/                         # Shared topology, workflow, evidence models
├── orchestration/                  # Workflow, SQLite store, P1 adapters, demo
├── backend/
│   ├── app/security/               # P4 PQC provider, handshake, sessions, P6 bridge
│   └── tests/                      # P4 tests (160)
├── security/                       # P5 QKD emulator, key manager, policies, audit,
│                                   # P6 AES-GCM, P5/P4 bridge, QKD API
├── security_evidence/              # Security validation runner, report schema,
│                                   # SQLite report service, JSON/PDF exporters, API
├── crypto_benchmark/               # Classical vs PQC profiles, statistics, network
│                                   # model, SQLite/API/CLI, JSON/CSV exporters
├── graph/                          # P2 route graph, failure domains, Galileo adapter
├── space/                          # Galileo RINEX parser, cache, geometry, timing
├── optimizer/                      # P3 CP-SAT model, baselines, scenarios, benchmark
├── lab/                            # P6 simulation engine and terminal demo
├── validation/                     # Independent P6 delivery/evidence observer
├── data/                           # Synthetic topology and cached Galileo data
├── fixtures/                       # P1/P2 demo topology, risks, eligible routes
├── benchmarks/                     # P4 benchmark harness and committed results
├── tests/                          # P5, P1, P2, P3, P6 observer, P8, security evidence
├── reports/                        # P8 templates, disclaimers, evidence, SOC playbook
├── docs/                           # Workstream design, integration, and test documentation
├── p7-dashboard/                   # React + Vite + Tailwind console
├── scripts/                        # Environment, QKD, Galileo, P1 validation scripts
├── Dockerfile
├── docker-compose.yml
├── requirements.p1.txt
├── requirements.p3.txt
├── requirements.txt                # P4/P5/P2 shared pin set
├── requirements.integration.txt    # P1 + P2/P3/P4/P5 + OR-Tools
└── requirements-dev.txt            # Standalone P6 lab
```

## Installation

### Prerequisites

- **Python 3.12** (64-bit). The repository is verified with CPython 3.12.8. Python 3.10+ is the declared minimum for `liboqs-python`; Python 3.13 was not verified.
- **pip** and a virtual environment.
- **Node.js 20.19+ or 22.12+**, npm. Verified with Node 26.13.1 and npm 11.20.0; Vite 8.4.0 declares `^20.19.0 || >=22.12.0`.
- **Git** and a C toolchain if you want to build native liboqs.
- **Docker 28+** and Docker Compose if you use the container path. Verified Docker 28.5.1.
- **Native liboqs 0.16.0** for P4 and the default `p6` PQC recovery path. Without it, PQC features and P4 tests are unavailable; the `qkd_emulated` civilian slice still runs.

The application and tests do not need network access after dependencies and the cached Galileo file are present. Only the initial package installation, the optional native liboqs build, and the one-off Galileo fetch need the network.

### Python environment

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.integration.txt
```

Linux/macOS:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.integration.txt
```

`requirements.integration.txt` includes the P1 API, P4/P5 dependencies, NetworkX, OR-Tools, and the P3 optimizer. For only the standalone P6 lab, `requirements-dev.txt` is sufficient.

### Native liboqs

`liboqs-python` is a ctypes wrapper and needs the native shared library. On first `import oqs`, the wrapper may download and build liboqs 0.16.0. This needs Git, CMake, and a working C compiler. The default install location is `~/_oqs`; set `OQS_INSTALL_PATH` if you install elsewhere.

The full P4 build instructions, including the verified Windows/MSYS2 and Visual Studio variants, are in [docs/PQC.md](docs/PQC.md). Verify the environment with:

```bash
python scripts/check_pqc_environment.py
```

The Docker `p1-lab` target builds liboqs 0.16.0 automatically and does not require a host toolchain.

## Environment variables

No API keys, credentials, or private keys are required. Do not commit `.env` files or key material; `.env`, `.env.*`, `*.pem`, and `*.key` are ignored.

| Variable | Used by | Default | Purpose |
| --- | --- | --- | --- |
| `VELARIS_DB` | P1 backend | `.velaris/backend.sqlite3` | SQLite database path. Compose uses `/var/lib/velaris/backend.sqlite3`. |
| `VELARIS_LAB_MODE` | P1 backend | `p6` | `p6`, `qkd_emulated`, `pqc`, or `disabled`. `p6` runs the full workflow; the civilian modes stop at Retest; `disabled` makes lab steps return `503`. |
| `VELARIS_PORT` | Docker Compose | `8000` | Host port bound to loopback. |
| `VELARIS_BUILD_TARGET` | Docker Compose | `p1-lab` | `p1-lab` is the full workflow image; `p1-base` is the API-only image. |
| `VITE_API_TARGET` | P7 frontend | `http://127.0.0.1:8000` | Backend target for the Vite `/api` and `/health` proxy. |
| `OQS_INSTALL_PATH` | P4 / P1 probe | `~/_oqs` | Native liboqs installation root. |

The backend binds to loopback by default. The demo has no authentication layer and must not be exposed publicly.

## Running the application

### Backend API only

`main:app` starts in `p6` mode by default. To run only the storage and API boundary, disable the lab explicitly:

```bash
VELARIS_LAB_MODE=disabled python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Health, topology, run state, and QKD metadata are available, but lab steps return `503` until an integration is enabled.

### Full integrated lab (default)

With native liboqs available:

```bash
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

This is `VELARIS_LAB_MODE=p6`. It binds P2 graph risks, P3 CP-SAT planning, P4 PQC, P5 QKD, P6 execution/observation, and P8 report conventions. `POST /api/lab/demo` runs the complete workflow in one request.

### Civilian PQC and QKD slices

Windows PowerShell:

```powershell
$env:VELARIS_LAB_MODE = "pqc"        # or "qkd_emulated"
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Linux/macOS:

```bash
VELARIS_LAB_MODE=pqc python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

These modes run the P2/P4/P5/P6 civilian slice through Retest. `pqc` uses P4's authenticated exchange; `qkd_emulated` uses the P6 emulated inventory. Neither mode performs recovery planning or report generation.

### Frontend

In a second terminal:

```bash
cd p7-dashboard
npm ci
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Vite proxies `/api` and `/health` to `VITE_API_TARGET`. To point at another backend:

```bash
VITE_API_TARGET=http://127.0.0.1:18000 npm run dev
```

Production build:

```bash
npm run build
npm run preview
```

### Docker Compose

The default Compose target is the full `p1-lab` image with `VELARIS_LAB_MODE=p6`:

```bash
docker compose up --build
```

The image builds native liboqs 0.16.0 and includes P2, P3, P5, P6, and the validation observer. For the API-only image:

```bash
VELARIS_BUILD_TARGET=p1-base VELARIS_LAB_MODE=disabled \
  docker compose up --build
```

The API is exposed at `127.0.0.1:8000`; SQLite is stored in the `backend-state` volume.

Validation scripts are provided for Linux/WSL/Git Bash:

```bash
VELARIS_BUILD_TARGET=p1-base VELARIS_LAB_MODE=disabled bash scripts/p1-check-compose.sh
bash scripts/p1-check-integration.sh
```

These Docker scripts were not re-run while preparing this README.

### In-process and full-workflow demos

The civilian slices can run in-process without a server:

```bash
python -m orchestration.demo --mode pqc
python -m orchestration.demo --mode qkd_emulated
```

Both print JSON with the run state, before/after receiver observations, graph risks, provider status, and Galileo timing records. They stop at `retested` / `completed`. The `pqc` path was verified on Windows with native liboqs 0.16.0.

For the full workflow, start the backend in `p6` mode and call the demo endpoint:

```bash
curl -fsS -X POST 'http://127.0.0.1:8000/api/lab/demo?incident_type=gateway_quarantined'
```

The `201` response contains the run, topology, findings, incident, P3 plan, P6 receipt, observer results, P8 report, recorded events, scan evidence references, crypto map, and key-provider snapshot. The other incident types are `satellite_loss` and `qkd_unavailable`.

## API overview

The running service exposes Swagger UI at `/docs`, the schema at `/openapi.json`, and the committed contract at [api/openapi.json](api/openapi.json). Field-level definitions are in [api/CONTRACTS.md](api/CONTRACTS.md); workflow and adapter boundaries are in [api/WORKFLOW.md](api/WORKFLOW.md).

| Area | Endpoints |
| --- | --- |
| System | `GET /health` |
| Topology | `GET /api/topology`, `POST /api/topology/import`, `GET /api/topology/risks` |
| Runs | `GET /api/runs/{run_id}`, `GET /api/runs/{run_id}/evidence/{evidence_ref}` |
| Lab demo | `POST /api/lab/demo` with optional `incident_type` |
| Security | `POST /api/security/scan`, `POST /api/security/protect`, `POST /api/security/retest` |
| Keys | `GET /api/keys/status` with optional `run_id`, `GET /api/keys/qkd/status`, `GET /api/keys/qkd/audit`, `GET /api/keys/qkd/metrics` |
| Incidents | `POST /api/incidents` |
| Recovery | `POST /api/recovery/optimize`, `POST /api/recovery/execute`, `POST /api/recovery/validate` |
| Results and reports | `GET /api/results`, `POST /api/reports/generate`, `GET /api/reports` |
| Security evidence | `GET /api/security/reports`, `GET /api/security/reports/{report_id}`, `GET /api/security/reports/{report_id}/export/json`, `GET /api/security/reports/{report_id}/export/pdf`, `GET /api/simulations/{simulation_id}/security-report` |
| Cryptographic benchmark | `POST /api/security/benchmarks`, `GET /api/security/benchmarks`, `GET /api/security/benchmarks/{benchmark_id}`, `GET /api/security/benchmarks/{benchmark_id}/export/json`, `GET /api/security/benchmarks/{benchmark_id}/export/csv` |

Most run-scoped mutations use a `RunReference`:

```json
{
  "run_id": "the-run-id",
  "topology_version": "the-imported-version"
}
```

Every imported route starts `UNVERIFIED`. A `pass` result requires expected and observed values, a completion time, and an evidence reference. Error responses use:

```json
{
  "error": {
    "code": "dependency_unavailable",
    "message": "Protection integration is unavailable"
  }
}
```

HTTP statuses are `404` for missing resources, `409` for state/version conflicts, `422` for contract violations, `502` for adapter failures, and `503` for unavailable integrations.

In `p6` mode, `POST /api/lab/demo` accepts `gateway_quarantined`, `satellite_loss`, or `qkd_unavailable` and runs the entire workflow against the built-in synthetic topology. The evidence endpoint resolves a reference within its original run and returns the expected settings, chronological hop records, receiver verdict, and any validation failures. Scan and test results expose their own `evidence_ref` and inline observation.

### Security evidence reports

A completed `p6` simulation automatically produces a security evidence report through the P8 report stage. A failed `p6` workflow stage also triggers a FAIL/PARTIAL report through the workflow failure callback, and an incomplete run can be reported through the same endpoint. Reports are persisted in SQLite and are available through:

- `GET /api/simulations/{simulation_id}/security-report`
- `GET /api/security/reports?simulation_id=...`
- `GET /api/security/reports/{report_id}`
- `GET /api/security/reports/{report_id}/export/json`
- `GET /api/security/reports/{report_id}/export/pdf`

The report covers endpoint authentication, payload confidentiality, message integrity, replay rejection, cross-link key isolation, and QKD-to-PQC fallback. Each status is derived from actual P4/P5/P6 operations; a blocked or unimplemented check is never reported as PASS. The dashboard shows the report panel after the simulation, with expandable evidence, measured milliseconds (or `—` when an operation was not executed), and JSON/PDF actions.

The report includes a SHA-256 digest over canonical JSON content excluding the digest field. This detects accidental modification but is **not** a digital signature, proof of authenticity, or tamper-proof protection. QKD remains emulated. See [docs/SECURITY_EVIDENCE_REPORT.md](docs/SECURITY_EVIDENCE_REPORT.md).

### Cryptographic performance benchmark

`POST /api/security/benchmarks` runs the classical and PQC profiles synchronously and stores the result in SQLite. A saved report can be listed, fetched, or exported as JSON/CSV through the endpoints in the API table. The dashboard’s **Classical vs post-quantum** panel shows measured handshake latency, actual serialized sizes, an illustrative network model, payload comparisons, and the optional migration assessment. When a benchmark exists, the security evidence report includes a non-sensitive `benchmark_evidence` summary; it does not change the report’s security status.

Benchmark values are local measurements. Network latency is modeled, not measured. See [docs/CRYPTOGRAPHIC_PERFORMANCE_BENCHMARK.md](docs/CRYPTOGRAPHIC_PERFORMANCE_BENCHMARK.md).

## Cryptography architecture

### P4: ML-KEM-768, ML-DSA-65, and HKDF

P4 owns the post-quantum key-establishment layer in `backend/app/security/`.

1. **ML-KEM-768 (FIPS 203)** establishes a 32-byte shared secret. Standardized sizes are checked in tests and benchmarks: 1184-byte public key, 2400-byte private key, 1088-byte ciphertext, 32-byte shared secret.
2. **ML-DSA-65 (FIPS 204)** authenticates both handshake messages with pinned identities. Standardized sizes: 1952-byte public key, 4032-byte private key, 3309-byte signature.
3. The offer and response are canonical JSON payloads signed with ML-DSA-65. The transcript hash covers the session, peer identities, algorithm suite, and optional `link_id`.
4. **HKDF-SHA256 (RFC 5869)** derives directional 256-bit session keys and separate confirmation keys. The transcript hash is the HKDF salt, so the keys are bound to the exact handshake and link.
5. Mutual HMAC confirmation proves key possession before any traffic key is released. Sessions have a monotonic-clock TTL, rotation, explicit close, and fail-closed behavior.
6. P4 exposes a P5 `KeyProvider` (`source=PQC`) with link-bound, one-time key delivery. A P5 bridge routes a central `KeyManager` to endpoint-local providers.

P4 never performs bulk encryption and never logs, prints, or persists private keys or shared secrets. The `link_id` binding, added in P4-11.1, prevents a key established for one link from being retrieved through a link that shares the same endpoint pair.

### P5: emulated QKD and policy

> **QKD is emulated. There is no quantum hardware and no physics in this repository.** The emulator produces pseudo-random BB84-style statistics in an isolated lab. Do not describe it as physical QKD.

The P5 emulator models a BB84-like round: random bits and bases, sifting, QBER sampling, Cascade error correction, an HMAC-authenticated classical transcript, and Toeplitz privacy amplification. A clean seed-7 round in the documentation example produces 8192 raw qubits, 4084 sifted bits, about 1.5% sampled QBER, and 8 keys. The key manager provides per-link one-time pools, TTLs, status, redacted HMAC-chained audit events, and policy decisions:

| Policy | Preference | If the preferred source is unavailable |
| --- | --- | --- |
| `QKD_ONLY` | QKD | Blocked; no PQC fallback |
| `QKD_PREFERRED` | QKD, then PQC | PQC fallback with a new session |
| `PQC_ALLOWED` | PQC, then QKD | QKD fallback, or PQC by preference |

A client claim that a link is down is ignored; only measured link and pool state is used. A QKD-to-PQC change is audited and requires a fresh session. Keys are delivered at most once and error messages never reveal whether a key ID, link, or requester was wrong.

P5 limitations are explicit: key bits come from Python's `random.Random`, not a cryptographically secure source; the classical channel uses a pre-shared bootstrap key; there is no finite-key analysis; and the channel values are assumptions, not EAGLE-1 specifications. Details: [docs/qkd-emulator.md](docs/qkd-emulator.md).

### P6: AES-256-GCM data plane

P6 owns frames and receiver evidence in `security/encryption.py` and `lab/engine.py`.

- AES-256-GCM with a 96-bit nonce derived from the frame sequence.
- AAD binds the route, probe, session, and sequence.
- A 64-frame replay window rejects duplicates and stale sequences.
- The receiver returns an explicit verdict: `ACCEPTED`, `PLAINTEXT_CANARY`, `INVALID_FRAME`, `REPLAY_REJECTED`, `ROUTE_UNAVAILABLE`, and related outcomes.
- Evidence references use the delivery ID; observations include the route, observed hops, receiver event index, payload-match result, cipher, and key source.
- The independent observer in `validation/observer.py` checks the path, session, receiver, expected outcome, and payload digest. Passing evidence is stored in SQLite and can be retrieved through the run evidence endpoint.
- Altered frames, duplicated frames, sessions on quarantined paths, and policy-blocked clients fail closed.

### Cryptographic boundaries

| Owner | Responsibility |
| --- | --- |
| P4 | ML-KEM, ML-DSA, HKDF, handshake, session lifecycle, PQC provider |
| P5 | QKD emulation, key pools, policy, audit, source selection |
| P6 | AES-GCM frames, nonces, AAD, replay state, bulk encryption, receiver evidence |
| P1 | Workflow, persistence, API contracts, adapter wiring |
| P7 | Presentation only; no key material in the browser |
| P8 | Reporting and evidence conventions |

No custom cryptographic algorithms are implemented. P4 uses liboqs for ML-KEM/ML-DSA; P6's standalone lab uses the `cryptography` ML-KEM/ML-DSA primitives. liboqs and the Python packages are not FIPS-certified modules, and this project is not a formal protocol proof.

## Network topology and recovery optimization

### P2: topology, failure domains, and Galileo

The P2 graph represents satellites, gateways, terminals, clients, feeder links, user beams, access links, and failure domains. It enumerates candidate routes and evaluates them against node status, lost domains, timing status, client key policy, gateway/terminal key support, and QKD availability.

The risk engine reports:

- `NO_ROUTE` - the client has no usable route.
- `SINGLE_ROUTE` - only one route is usable.
- `SPOF` - multiple apparent routes share a single node.
- `FALSE_REDUNDANCY` - multiple routes share a failure domain or dependency.
- `DATA_GAP` - missing or invalid topology data; redundancy is not assessed.

Capacity is computed with a NetworkX max-flow model over surviving gateways and satellites. A failure-domain model prevents "two routes" from being counted as independent when they share a gateway, timing site, or other dependency.

Galileo data comes from a cached, real IGS/BKG broadcast navigation file for 2026 day 331. The SHA-256 in `data/galileo/provenance.json` is recomputed on every read; a missing, malformed, or mismatched file produces `UNKNOWN` rather than a fabricated timing value. The parser decodes Galileo health and computes satellite elevation at two fictional timing sites. In the demo, TS-BUC and TS-LUX are `VERIFIED`, but TS-LUX has only six usable satellites. The shared TS-LUX dependency is why the Government client's routes are reported as `FALSE_REDUNDANCY`, not true redundancy. Details: [docs/galileo_provenance.md](docs/galileo_provenance.md).

### P3: CP-SAT recovery plan

`optimizer/` turns the P1 topology, incident, and live key-provider status into a recovery problem. It never receives key material, only provider IDs and availability.

In `p6` mode, `orchestration/adapters/p6_optimizer.py` binds CP-SAT to P6's actual feasibility snapshot: exact shared capacity, retained sessions, fresh P5 key budgets by provider, and client RTO as a tie-break before the route ID. P6 rechecks the plan during execution.

Hard constraints:

- At most one route per client.
- Satellite, gateway, and route capacity.
- Exclude lost satellites, quarantined gateways, lost failure domains, and unavailable routes.
- A key source is used only if the client policy allows it and it is available at that gateway.
- PQC is treated as unlimited; QKD availability comes from P5 status when supplied.

Objective, in order:

1. Maximize restored priority. In `strict` mode, one priority-5 client outranks any number of lower-priority clients.
2. Keep the phase-1 optimum, then prefer the previous route, the preferred key source, and a deterministic tie-break.
3. If CP-SAT fails, return the greedy plan with `SOLVER_FALLBACK`.

Every rejected route receives a reason such as `SATELLITE_LOST`, `NO_ALLOWED_KEY_SOURCE`, or `CAPACITY_TAKEN_BY_HIGHER_PRIORITY`.

Representative result from `python -m optimizer.benchmark` on 2026-11-28, scenario `satellite_loss_qkd_exhausted` (110 Mbps demand, 75 Mbps available):

| Strategy | Clients restored | Priority points | Mbps | Policy violations | Solve (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| CP-SAT optimizer | 3/5 | 12 | 75/110 | 0 | 1.47 |
| Greedy baseline | 1/5 | 5 | 30/110 | 0 | 0.03 |
| Naive failover | 2/5 | 10 | 50/110 | 1 | 0.02 |

This is a lab scenario. The full table covers four named scenarios and five random seeds. Details and assumptions: [docs/recovery-optimizer.md](docs/recovery-optimizer.md).

## QKD-to-PQC fallback

The fallback path is a policy decision, not an automatic downgrade:

1. P5 measures the QKD link and pool. A client cannot declare a link down to force a fallback.
2. `QKD_ONLY` clients are blocked when QKD is unavailable. `QKD_PREFERRED` clients may fall back to PQC. `PQC_ALLOWED` clients prefer PQC to preserve scarce QKD keys.
3. A source change sets `requires_new_session`. P4 establishes a fresh ML-KEM-768 session, performs the ML-DSA-65-authenticated exchange, and derives new directional keys with HKDF-SHA256.
4. P6 opens a new AES-256-GCM session with the new keys. Old frames are rejected; the source change is audited.
5. P4's provider enforces the link binding and one-time delivery. P5 records the decision and the redacted audit event. P6 records receiver evidence.

Verified lab behavior:

- The P5 demo blocks the QKD-only client when the link is offline or the pool is drained, while flexible clients fall back to PQC.
- The QKD emulator's intercept-resend scenario raises QBER above the abort threshold and triggers an eavesdropper-suspected audit event.
- The P4/P5/P6 fallback benchmark measured a **1.861 ms median** across 100 in-process samples, with 100/100 payloads verified. This is not satellite latency.

The fallback path is implemented and verified. `orchestration.demo --mode pqc` and `--mode qkd_emulated` both reach Retest on Windows with native liboqs 0.16.0, and the default `p6` gateway-quarantine demo verifies a PQC-backed emergency delivery while the QKD-only command client stays blocked.

## Testing

Run the full suite from the repository root:

```bash
python -m pytest -q
```

Focused suites:

```bash
python -m pytest backend/tests -q          # P4
python -m pytest tests/security -q         # P5
python -m pytest tests/backend -q          # P1 workflow and live lab
python -m pytest tests/graph tests/space -q
python -m pytest tests/optimizer -q
python -m pytest tests/test_lab_engine.py tests/test_lab_demo.py tests/test_lab_observer.py tests/test_p6_qkd_bridge.py -q
python -m pytest tests/security_evidence -q
python -m pytest tests/crypto_benchmark -q
python -m pytest tests/acceptance -q
python -m pytest tests/backend/test_live_lab.py -q
```

### Verified results (2026-11-28)

Environment: Windows 11 build 10.0.26300, CPython 3.12.8, native liboqs 0.16.0, liboqs-python 0.16.0.2, cryptography 50.0.2, NetworkX 3.6.1, OR-Tools 9.15.6755.

| Suite | Collected | Result |
| --- | ---: | --- |
| P4 PQC (`backend/tests`) | 160 | **160 passed** |
| P5 QKD and key management (`tests/security`) | 262 | **262 passed** |
| P1 backend/workflow and live lab (`tests/backend`) | 62 | **62 passed** |
| P2 graph (`tests/graph`) | 121 | **121 passed** |
| P2 Galileo/space (`tests/space`) | 36 | **36 passed** |
| P3 optimizer (`tests/optimizer`) | 28 | **28 passed** |
| P6 lab engine, demo, observer, QKD bridge | 48 | **48 passed** |
| P8 acceptance (`tests/acceptance`) | 39 | 38 passed, 1 xfailed |
| Security evidence (`tests/security_evidence`) | 6 | **6 passed** |
| Cryptographic benchmark (`tests/crypto_benchmark`) | 11 | **11 passed** |
| **Full repository** | **773** | **772 passed, 1 xfailed** |

No tests are skipped on this host. The one expected xfail is `tests/acceptance/test_acceptance_receiver.py::test_total_backup_failure_still_produces_a_report`; it records an open product gap where a no-route recovery returns `409` and produces no report. It is not counted as a passing security check.

The suite emits one Starlette deprecation warning about the HTTPX test client. There is no coverage measurement because `pytest-cov` is not installed.

## Measured performance

### P4 cryptographic benchmark

Harness: `benchmarks/pqc_benchmark.py`. Results: `benchmarks/results/pqc_benchmark.json`. Method: `time.perf_counter_ns`, 5 warm-up iterations, 100 measured iterations, median reported. All values are single-machine, in-process laboratory measurements, not operational satellite latency.

| Operation | Median | p95 |
| --- | ---: | ---: |
| ML-KEM-768 key generation | 89.6 us | 127.1 us |
| ML-KEM-768 encapsulation | 90.05 us | 200.6 us |
| ML-KEM-768 decapsulation | 36.5 us | 41.8 us |
| ML-DSA-65 key generation | 146.1 us | 199.8 us |
| ML-DSA-65 signing | 299.25 us | 794.4 us |
| ML-DSA-65 verification | 93.4 us | 105.5 us |
| HKDF-SHA256 derivation | 8.6 us | 9.0 us |
| Complete authenticated handshake | 1.602 ms | 2.674 ms |
| Session establishment | 1.674 ms | 2.325 ms |
| Session rotation | 1.622 ms | 2.595 ms |
| QKD-to-PQC fallback | 1.861 ms | 2.982 ms |

The handshake transmits 12,151 bytes across offer payload/signature, response payload/signature, and confirmation MAC. Standardized key and signature sizes are asserted by the benchmark; a mismatch aborts the run. Re-run with:

```bash
python benchmarks/pqc_benchmark.py
```

The committed results are from Windows 11, Intel64 Family 6, 12 logical CPUs, Python 3.12.8, liboqs 0.16.0. Use them for relative laboratory comparison only.

### Classical vs post-quantum benchmark

The `crypto_benchmark` package runs an isolated classical profile (X25519, Ed25519, HKDF-SHA256, AES-256-GCM) and a PQC profile (ML-KEM-768, ML-DSA-65, HKDF-SHA256, AES-256-GCM) through the same two-message authenticated exchange. It records real timings, actual serialized sizes, payload results, a clearly separate illustrative network model, and an informational migration assessment. The API, CLI, dashboard panel, JSON/CSV exports, and SQLite persistence are implemented.

Measured on 2026-11-28 with 20 warm-up and 200 measured iterations:

| Metric | Classical | PQC |
| --- | ---: | ---: |
| Handshake median | 0.816 ms | 2.247 ms |
| Handshake p95 | 1.289 ms | 3.462 ms |
| Serialized handshake | 532 B | 12,104 B |
| ML-KEM encapsulation / decapsulation | — | 0.199 / 0.079 ms |
| AES-256-GCM 1 MiB encryption median | 1.059 ms | 1.009 ms |

With no thresholds configured, the migration outcome is `informational`. Network scenarios are models, not measured satellite links. A benchmark result is not a production-readiness or certification claim. The new profile is not the same code path as the P4-12 harness; compare classical and PQC only within one run of this benchmark. Run it with `python -m crypto_benchmark` or `POST /api/security/benchmarks`. Full method, measured tables, and limitations: [docs/CRYPTOGRAPHIC_PERFORMANCE_BENCHMARK.md](docs/CRYPTOGRAPHIC_PERFORMANCE_BENCHMARK.md). Raw evidence: [JSON](benchmarks/results/crypto_benchmark_2026-11-28.json) · [CSV](benchmarks/results/crypto_benchmark_2026-11-28.csv).

### Recovery and lab measurements

`python -m optimizer.benchmark` reports CP-SAT solve times in the low milliseconds for the demo scenarios (1.47 ms for the representative satellite-loss/QKD-exhausted plan in the table above) and up to 43 ms for the tested 40-client random problems. The standalone P6 lab demo reports in-process recovery in the low milliseconds (32 ms in the verified run); this is local event time, not a network RTO or an SLA measurement.

## Step-by-step demonstration

### Option A: terminal-only, in-process

```bash
# 1. Post-quantum primitives, sizes, handshake, session, fallback
python benchmarks/pqc_benchmark.py

# 1b. Classical vs post-quantum authenticated profile comparison
python -m crypto_benchmark --iterations 200 --warmup 20 \
  --json benchmarks/results/crypto_benchmark_$(date +%F).json \
  --csv benchmarks/results/crypto_benchmark_$(date +%F).csv

# 2. QKD emulator, policies, fallback, eavesdropper, satellite pass
python scripts/qkd_demo.py --seed 7 --no-color

# 3. P6 plaintext detection, protection, replay rejection, recovery
python -m lab.demo --summary

# 4. P3 optimizer versus greedy and naive baselines
python -m optimizer.benchmark

# 5. Civilian P1 slices through Retest
python -m orchestration.demo --mode pqc
python -m orchestration.demo --mode qkd_emulated
```

The P6 demo shows the intended continuity story with fictional clients:

1. `emergency-primary` starts in plaintext; the scanner observes the synthetic canary.
2. Protection uses an emulated QKD key and AES-256-GCM. The receiver accepts a fresh frame; altered and duplicated frames are rejected.
3. A gateway quarantine and QKD exhaustion make the primary route unavailable.
4. `emergency` recovers on `emergency-backup` with a PQC key source and verified payload delivery. `command` is QKD-only and remains blocked.
5. The run records receiver evidence and a recovery duration. The P6 lab reports 1 verified recovery and 32 ms of in-process lab time.

The `orchestration.demo` verified output reaches `retested` / `completed`, records `PLAINTEXT_CANARY` before protection, `ACCEPTED` with `AES-256-GCM` after protection, and reports graph risks including CL-GOV `FALSE_REDUNDANCY`, CL-CI `SPOF`, and CL-COM `SINGLE_ROUTE`. The `pqc` run uses source `pqc`; the other uses `qkd_emulated`.

### Option B: full workflow through the API and dashboard

Start the backend in the default `p6` mode and the frontend as described above.

1. Run `POST /api/lab/demo?incident_type=gateway_quarantined`. The `201` response contains a completed run, P3 plan, P6 receipt, observer results, and P8 report.
2. In the dashboard's **Full demo**, choose gateway quarantine, satellite loss, or QKD unavailable and select **Run lab demo**. It displays the incident, wire previews, recovery allocations, accepted receiver evidence, and the generated report.
3. Use **Step by step** to import the civilian example and advance one API call at a time: Scan, Protect, Retest, inject incident, Optimize, Execute, Validate, Generate report.
4. Follow an evidence reference with `GET /api/runs/{run_id}/evidence/{evidence_ref}`. The evidence remains in SQLite after the in-memory lab session is gone.

The dashboard's API client is in `p7-dashboard/src/lib/api.js`; the workflow order is mirrored there and in `orchestration/workflow.py`.

### Fictional clients

The full synthetic topology contains five clients. The P1 civilian slice excludes the military client.

| Client | Priority | Demand | Allowed key sources |
| --- | ---: | ---: | --- |
| Military Command (`CL-MIL`) | 5 | 20 Mbps | QKD only |
| Government (`CL-GOV`) | 4 | 25 Mbps | QKD preferred, PQC fallback |
| Emergency Services (`CL-EMS`) | 5 | 30 Mbps | QKD preferred, PQC fallback |
| Critical Infrastructure (`CL-CI`) | 3 | 20 Mbps | PQC preferred, QKD fallback |
| Commercial Services (`CL-COM`) | 1 | 15 Mbps | PQC preferred, QKD fallback |

The clients, routes, satellites, gateways, terminals, and failure domains are fictional. The Galileo file is real recorded navigation data, but the timing sites and their operational role are demo assumptions.

## Team roles and contributions

| Workstream | Role | Main contributions |
| --- | --- | --- |
| P1 | Backend and technical lead | FastAPI, SQLite workflow, OpenAPI contract, Docker, live P6 adapters, integration demo |
| P2 | Graph and EU Space | NetworkX topology graph, route enumeration, failure-domain analysis, Galileo RINEX parsing and timing assessment |
| P3 | Recovery optimization | CP-SAT model, baselines, scenario generator, benchmark, P6 feasibility adapter, RTO tie-break |
| P4 | Post-quantum cryptography | ML-KEM-768, ML-DSA-65, HKDF-SHA256, authenticated handshake, sessions, P5 provider, security tests, classical/PQC performance benchmark |
| P5 | QKD and key management | BB84-style emulator, key pools, policies, anti-downgrade rules, audit chain, QKD API, fallback orchestration |
| P6 | Cybersecurity and simulation | Lab engine, AES-256-GCM frames, replay protection, independent observer, incident injection, evidence |
| P7 | Frontend | React/Vite/Tailwind console, Canvas 2D scene, live Full demo, staged Step by step workflow |
| P8 | Results and reporting | Reporting contract, generated evidence-backed reports, certificate template, SOC playbook, research, acceptance tests |

This README describes workstream responsibilities; it does not claim individual authorship beyond the repository history.

## Limitations and future improvements

### Limitations

- **Emulated QKD.** No photons, no quantum hardware, no device security. P5's key bits use Python's `random.Random`, not a CSPRNG. There is no finite-key analysis.
- **Laboratory cryptography.** ML-KEM-768 and ML-DSA-65 are genuine standardized algorithms, but liboqs and the Python packages are not FIPS-certified modules. This is not a formal protocol proof.
- **In-process simulation.** P6 uses an in-process transport and a monotonic clock. Timings are not satellite link latency, network RTO, or SLA measurements.
- **No live control.** The project does not control satellites, radios, terminals, or real networks. It does not detect live RF traffic or perform physical QKD.
- **Civilian versus full workflow.** `pqc` and `qkd_emulated` run only through Retest. Recovery planning, execution, validation, and reporting are implemented in `p6` mode.
- **Session state.** Active lab sessions and key inventories are in-memory and reset when the backend restarts. Runs, results, evidence, and reports persist in SQLite. An interrupted run may need a fresh lab before retrying.
- **Dashboard scope.** The initial topology preview is local; after a run, the map uses the backend topology. It is a visual console, not live operational telemetry.
- **Galileo scope.** The cached file is from 2026 day 331, not "now". GST/UTC offset and OSNMA authentication are not implemented. The FRA-to-Betzdorf timing distribution is a demo assumption.
- **Reporting scope.** P6 generates an evidence-backed report using P8 conventions, but it is **not** an accredited certification or proof of regulatory compliance. The security evidence report is an unsigned canonical-JSON digest, not a digital signature or tamper-proof record.
- **Container validation.** The Docker scripts and image build were not re-run for this README. The repository documentation reports a passing Compose configuration check; the Windows Docker daemon was unavailable for the image build during that integration work.
- **No project license.** The repository does not currently contain a `LICENSE` file.

### Future improvements

- Agree one route-to-link-to-key identifier contract across P1, P5, and P6, and pass it through the P4 handshake on every path.
- Add production transport, authentication, authorization, multi-tenant persistence, and real telemetry adapters.
- Add OSNMA-authenticated Galileo data and a current-epoch timing service.
- Replace the emulated QKD pool with a hardware-backed key-management interface and add finite-key analysis.
- Move secrets into a KMS/HSM, add memory-zeroization where the runtime permits it, and pursue a validated cryptographic module for production.
- Add CI with coverage, Docker image verification, and reproducible end-to-end tests.
- Extend the optimizer with explicit cost and setup-time modeling, then validate against customer scenarios.

## References and licenses

### Standards and algorithms

- [FIPS 203 - ML-KEM](https://csrc.nist.gov/pubs/fips/203/final)
- [FIPS 204 - ML-DSA](https://csrc.nist.gov/pubs/fips/204/final)
- [RFC 5869 - HKDF](https://datatracker.ietf.org/doc/html/rfc5869)
- [NIST Post-Quantum Cryptography project](https://csrc.nist.gov/projects/post-quantum-cryptography)
- [NIST SP 800-38D - GCM](https://csrc.nist.gov/pubs/sp/800/38/d/final)

### Project and data sources

- [CASSINI 12th Hackathon](https://www.cassini.eu/hackathons/node/105)
- [CASSINI Participant Playbook](https://www.cassini.eu/hackathons/sites/default/files/2026-09/Participant%20Playbook_12th%20CASSINI%20Hackathon.pdf)
- [BKG/IGS broadcast navigation data](https://igs.bkg.bund.de/root_ftp/IGS/BRDC/2026/331/BRDC00WRD_S_20263310000_01D_MN.rnx.gz)
- Local Galileo provenance and SHA-256: [data/galileo/provenance.json](data/galileo/provenance.json)

### Implementation references

- [Open Quantum Safe liboqs](https://github.com/open-quantum-safe/liboqs)
- [liboqs-python](https://github.com/open-quantum-safe/liboqs-python)
- [PyCA cryptography](https://github.com/pyca/cryptography)
- [FastAPI](https://fastapi.tiangolo.com/)
- [Pydantic](https://docs.pydantic.dev/)
- [NetworkX](https://networkx.org/)
- [Google OR-Tools](https://developers.google.com/optimization)
- [React](https://react.dev/)
- [Vite](https://vite.dev/)
- [Tailwind CSS](https://tailwindcss.com/)

### License

No project `LICENSE` file is present. Add one before redistributing the repository. All third-party dependencies remain under their own licenses, and the Galileo data remains subject to the source archive's terms.

### Documentation index

- [P4 PQC design, setup, and security analysis](docs/PQC.md)
- [Security evidence report](docs/SECURITY_EVIDENCE_REPORT.md)
- [Classical vs post-quantum performance benchmark](docs/CRYPTOGRAPHIC_PERFORMANCE_BENCHMARK.md)
- [P5 QKD emulator and key management](docs/qkd-emulator.md)
- [P6 simulation lab](docs/p6-lab.md)
- [P6 backend integration and live lab](docs/p6-backend-integration.md)
- [P4/P6 integration](docs/p4-p6-integration.md)
- [P2 Galileo provenance](docs/galileo_provenance.md)
- [P3 recovery optimizer](docs/recovery-optimizer.md)
- [API contract](api/CONTRACTS.md)
- [Workflow and adapter boundaries](api/WORKFLOW.md)
- [Reporting contract notes](docs/api_reporting_contract.md)
- [SOC playbook](reports/soc_playbook.md)
- [Continuity certificate template](reports/certificate_template.md)
- [P8 open items](docs/open_items.md)
