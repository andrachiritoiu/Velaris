<div align="center">

<img src="docs/images/logo.png" alt="VELARIS logo" width="140"/>

# V E L A R I S

### Satellite links that stay secure when the sky fails.

**A quantum-safe satellite continuity and cyber-recovery laboratory for the ground segment.**
*Turning signals into decisions.*

<br/>

[![CASSINI Hackathon](https://img.shields.io/badge/12th%20CASSINI%20Hackathon-Challenge%20%231-1b1464?style=for-the-badge)](https://www.cassini.eu)
[![EU Space](https://img.shields.io/badge/EU%20Space-Galileo%20%2B%20Copernicus-003399?style=for-the-badge)](#-eu-space-integration)
[![PQC](https://img.shields.io/badge/PQC-ML--KEM--768%20%2B%20ML--DSA--65-ff6b35?style=for-the-badge)](#-cryptography)
[![Tests](https://img.shields.io/badge/tests-772%20passed%20%C2%B7%201%20xfail-2ea44f?style=for-the-badge)](#-testing)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?logo=vite&logoColor=white)
![Tailwind](https://img.shields.io/badge/Tailwind-3.4-06B6D4?logo=tailwindcss&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![OR-Tools](https://img.shields.io/badge/OR--Tools-CP--SAT-4285F4?logo=google&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
![NetworkX](https://img.shields.io/badge/NetworkX-3.6-orange)
![liboqs](https://img.shields.io/badge/liboqs-0.16.0-purple)

<br/>

<a href="https://www.youtube.com/watch?v=P7OxxDWqjO8">
  <img src="docs/images/01_landing.png" alt="VELARIS landing page" width="900"/>
</a>

</div>

---

## Demo video

> **55 seconds: Detect → Protect → Simulate → Recover → Verify.** Click the preview to watch the full video on YouTube.

<div align="center">

[![Watch the VELARIS demo](docs/images/demo_preview.gif)](https://www.youtube.com/watch?v=P7OxxDWqjO8)

### [**Watch the full demo on YouTube**](https://www.youtube.com/watch?v=P7OxxDWqjO8)

</div>

---

## Table of contents

- [The idea in one minute](#the-idea-in-one-minute)
- [Why this matters](#-why-this-matters)
- [What VELARIS does: Detect · Protect · Recover · Validate](#what-velaris-does)
- [Screenshots from the live console](#the-console-in-action)
- [Key results](#key-results)
- [Architecture](#architecture)
- [Cryptography](#cryptography)
- [Topology, risk analysis and recovery optimization](#topology-risk-analysis-and-recovery-optimization)
- [EU Space integration](#-eu-space-integration)
- [Technology stack](#technology-stack)
- [Repository layout](#repository-layout)
- [Getting started](#getting-started)
- [API overview](#api-overview)
- [Testing](#testing)
- [Benchmarks](#benchmarks)
- [Fictional clients](#fictional-clients)
- [Business potential](#business-potential)
- [References and licenses](#references-and-licenses)

---

##  The idea in one minute 

Satellite services depend on a **ground segment** that can fail or be attacked independently of the spacecraft. Operators need a safe way to rehearse the questions that matter during an incident:

- Which routes are *genuinely* independent, and which only look redundant?
- Which clients can fall back to post-quantum cryptography when quantum keys run out?
- What happens when a gateway is quarantined or a satellite is lost?
- Did the receiver **actually accept** a fresh protected message?
- What **evidence** proves that service was restored?

**VELARIS** answers all of them in one isolated, repeatable exercise: a synthetic space segment, a documented incident, a policy-constrained recovery, and receiver-observed evidence.

> **Security is not assumed. It is verified.**

VELARIS is a hackathon prototype built for the **12th CASSINI Hackathon: EU Space for Peace and Resilience** (27-29 November 2026), targeting **Challenge #1: Cybersecurity for Space-Based Strategic Enablers**. It is deliberately a *laboratory*: it does not control satellites, radios or live networks.

---

## 🌍 Why this matters

| | |
|---|---|
| **50%** | of observed GEO satellite links carried **unencrypted IP traffic** (39 GEO satellites, 411 transponders). *ACM CCS 2025, "Don't Look Up".* This describes the observed sample, not all satellite traffic. |
| **48 h** | The December 2024 OneWeb outage, attributed by the operator to a ground-segment software issue. |
| **Months** | The Intelsat IS-33e loss (October 2024) triggered a months-long customer restoration sequence. |
| **HNDL** | *Harvest Now, Decrypt Later*: encrypted traffic can be intercepted and stored today, and decrypted by a future quantum computer. |
| **2026 → 2030** | The EU post-quantum roadmap asks Member States to start migration by end of 2026 and to protect high-risk critical infrastructure by 2030. |

**Target users:** satellite operators and ground-segment providers, government and emergency-communications teams, critical-infrastructure operators and commercial service providers. *All clients and organisations in this repository are fictional.*

---

## What VELARIS does

An **interactive digital twin** of a satellite network, with four phases recorded as **nine ordered, evidence-linked backend stages**.

<table>
<tr>
<td width="25%" valign="top">

### 1. Detect
*See what's exposed before anyone else does.*

- Find unencrypted communications
- Discover single points of failure
- Expose **false redundancy** (shared timing/gateway dependencies)
- Evaluate redundancy & recovery capacity

</td>
<td width="25%" valign="top">

### 2. Protect
*Quantum-safe, before quantum arrives.*

- ML-KEM-768 key establishment
- ML-DSA-65 authenticated handshake
- Emulated BB84 QKD + policy-controlled PQC fallback
- Confidentiality, integrity, replay protection

</td>
<td width="25%" valign="top">

### 3. Recover
*Reroute in seconds, not days.*

- Inject satellite loss, gateway quarantine, QKD outage
- **CP-SAT optimal plan** under capacity, priority and crypto-policy constraints
- Restore service *without* violating security policy

</td>
<td width="25%" valign="top">

### 4. Validate
*Proof, not promises.*

- **Independent observer** verifies delivery at the receiver
- Evidence references persisted in SQLite
- Evidence-backed security & continuity reports (JSON/PDF)

</td>
</tr>
</table>

### The nine-stage workflow

```mermaid
flowchart LR
    A[Import] --> B[Detect] --> C[Protect] --> D[Retest]
    D --> E[Incident] --> F[Optimize] --> G[Execute] --> H[Validate] --> I[Report]
    classDef det fill:#3b2f8f,color:#fff,stroke:#ffd166
    classDef pro fill:#1b6ca8,color:#fff,stroke:#ffd166
    classDef rec fill:#c1440e,color:#fff,stroke:#ffd166
    classDef val fill:#1f7a4d,color:#fff,stroke:#ffd166
    class A,B det
    class C,D pro
    class E,F,G rec
    class H,I val
```

| Phase | Stage | Endpoint |
|---|---|---|
| Import | `imported` | `POST /api/topology/import` |
| Detect | `detected` | `POST /api/security/scan` |
| Protect | `protected` | `POST /api/security/protect` |
| Protect / retest | `retested` | `POST /api/security/retest` |
| Incident | `incident` | `POST /api/incidents` |
| Recover / plan | `planned` | `POST /api/recovery/optimize` |
| Recover / execute | `recovered` | `POST /api/recovery/execute` |
| Validate | `validated` | `POST /api/recovery/validate` |
| Report | `reported` | `POST /api/reports/generate` |

The workflow enforces stage order and topology-version consistency: wrong stage → `409`, missing integration → `503`, adapter failure → `502`. A passing retest requires an **expected value, an observed value, a completion time and an evidence reference**. Every imported route starts `UNVERIFIED`.

---

## The console in action

A React space console with an interactive **Canvas 2D globe**, live connection state, before/after evidence and one-click exports. Here is the full story, from first scan to verified recovery.

<div align="center">

### 1. The network at a glance
*The globe shows satellites, gateways and EU Space assets (Galileo PNT, Copernicus EO) with every link still **unassessed**.*

<img src="docs/images/02_network_globe.png" alt="Network globe with Galileo and Copernicus overlays" width="900"/>

<br/><br/>

### 2. EU Space data that actually matters
*Real cached **Galileo** navigation data (27/30 usable satellites, SHA-256 provenance, timing sites TS-BUC and TS-LUX) next to **Copernicus** Sentinel-2 scene metadata, with honest labels on what each one influences.*

<img src="docs/images/03_eu_space_data.png" alt="EU Space data: Copernicus and Galileo" width="900"/>

<br/><br/>

### 3. Detect: readable traffic found
*A **critical** finding: an unencrypted communication on `SAT-C → Bucharest → Emergency services`, with the observed canary, the recommended AES-256-GCM protection and a link to the scan evidence.*

<img src="docs/images/04_detect_finding.png" alt="Detect: unencrypted communication finding" width="900"/>

<br/><br/>

### 4. Protect: only mechanisms the backend really supports
*ML-KEM-768, emulated QKD and AES-256-GCM are offered according to the client's policy. One click on **Apply protection**.*

<img src="docs/images/05_protection_config.png" alt="Quantum-safe protection configuration" width="900"/>

<br/><br/>

### 5. Validate: secured, and proven at the receiver
*The retest observer confirms **AES-256-GCM** with an emulated-QKD key and a receiver `ACCEPTED`. The before/after table shows every security property that changed, and the link turns gold.*

<img src="docs/images/06_secured_verified.png" alt="Secured and verified connection with before/after table" width="900"/>

<br/><br/>

### 6. Recover: a satellite is lost
*`SAT-A` goes unavailable. Affected connections flip to **Unavailable** on the globe and the optimizer re-plans recovery under capacity and key-policy constraints.*

<img src="docs/images/07_satellite_failure.png" alt="Satellite failure on the globe" width="900"/>

</div>

---

## Key results

| Metric | Result |
|---|---|
| Automated tests | **772 passed, 1 expected failure** (773 collected) |
| Recovery optimizer vs naive failover *(satellite loss + QKD exhausted)* | **50% more clients restored**, with **0 policy violations** |
| CP-SAT solve time (representative scenario) | **1.47 ms** (up to 43 ms on 40-client random problems) |
| Full authenticated PQC handshake | **1.602 ms** median (12,151 bytes on the wire) |
| QKD → PQC fallback (P4/P5/P6, 100 samples) | **1.861 ms** median, **100/100** payloads verified |
| Classical (X25519/Ed25519) vs PQC handshake | 0.816 ms vs 2.247 ms · 532 B vs 12,104 B |
| Galileo timing assessment | Real recorded RINEX data, **SHA-256 re-verified on every read** |

> All timings are single-machine, in-process laboratory measurements, **not** satellite link latency, network RTO or SLA measurements.

### Optimizer vs baselines: `satellite_loss_qkd_exhausted` (110 Mbps demand, 75 Mbps available)

| Strategy | Clients restored | Priority points | Mbps | Policy violations | Solve (ms) |
|---|---|---|---|---|---|
|  **CP-SAT optimizer** | **3 / 5** | **12** | **75 / 110** | **0** | 1.47 |
| Greedy baseline | 1 / 5 | 5 | 30 / 110 | 0 | 0.03 |
| Naive failover | 2 / 5 | 10 | 50 / 110 | 1 | 0.02 |

---

## Architecture

```mermaid
flowchart TB
    subgraph UI["P7 · Dashboard (React + Vite + Tailwind, Canvas 2D)"]
      D1[Full demo] --- D2[Step by step] --- D3[Evidence & exports]
    end

    subgraph API["P1 · Backend (FastAPI + SQLite + OpenAPI)"]
      W[Workflow engine<br/>stage order · topology versions]
      S[(SQLite<br/>runs · evidence · reports)]
      W --- S
    end

    subgraph SPACE["P2 · Graph & EU Space"]
      G[NetworkX route graph<br/>failure domains · max-flow]
      GAL[Galileo RINEX<br/>health · geometry · timing]
    end

    subgraph OPT["P3 · Recovery optimizer"]
      CP[OR-Tools CP-SAT<br/>+ greedy / naive baselines]
    end

    subgraph CRYPTO["P4 · P5 · Cryptography & keys"]
      PQC[ML-KEM-768 · ML-DSA-65<br/>HKDF-SHA256 handshake]
      QKD[BB84-style QKD emulator<br/>key pools · policy · audit]
    end

    subgraph LAB["P6 · Lab & validation"]
      ENG[AES-256-GCM data plane<br/>replay window · incident injection]
      OBS[Independent observer<br/>receiver evidence]
    end

    subgraph REP["P8 · Reporting"]
      R[Evidence reports · SOC playbook<br/>continuity certificate]
    end

    UI --> API
    API --> SPACE
    API --> OPT
    API --> CRYPTO
    API --> LAB
    LAB --> CRYPTO
    OPT -. live key availability .-> CRYPTO
    LAB --> OBS --> S
    API --> REP
```

**Eight workstreams, one exercise:**

| ID | Workstream | Responsibility |
|---|---|---|
| **P1** | Backend & integration | FastAPI, SQLite workflow, OpenAPI contract, Docker, live adapters |
| **P2** | Graph & EU Space | NetworkX topology, failure domains, Galileo parsing & timing assessment |
| **P3** | Recovery optimization | CP-SAT model, baselines, scenarios, benchmark |
| **P4** | Post-quantum crypto | ML-KEM, ML-DSA, HKDF, handshake, sessions, PQC key provider |
| **P5** | QKD & key management | BB84-style emulator, key pools, policy, audit chain |
| **P6** | Cybersecurity & simulation | AES-GCM data plane, replay protection, observer, incidents |
| **P7** | Frontend | React console, Canvas 2D globe, live full demo |
| **P8** | Results & reporting | Reports, certificate template, SOC playbook, acceptance tests |

---

## Cryptography

> **No custom cryptographic algorithms are implemented.** Real library calls throughout, only **QKD is emulated**.

### P4: Post-quantum key establishment
- **ML-KEM-768** (FIPS 203): 1184 B public key · 2400 B private key · 1088 B ciphertext · 32 B shared secret.
- **ML-DSA-65** (FIPS 204): 1952 B public key · 4032 B private key · 3309 B signature. Authenticates both handshake messages with pinned identities.
- **HKDF-SHA256** (RFC 5869): derives directional 256-bit session keys and separate confirmation keys; the transcript hash is the salt, binding keys to the exact handshake and `link_id`.
- **Mutual HMAC confirmation** before any traffic key is released. Sessions have TTL, rotation, explicit close and **fail-closed** behaviour.
- Exposes a P5 `KeyProvider` (`source=PQC`) with **link-bound, one-time key delivery**.

### P5: Emulated QKD and key policy
A BB84-style software model: random bits and bases, sifting, QBER sampling, Cascade error correction, an HMAC-authenticated classical transcript and Toeplitz privacy amplification. Per-link one-time key pools, TTLs, and a **redacted HMAC-chained audit log**.

| Policy | Preference | If preferred source is unavailable |
|---|---|---|
| `QKD_ONLY` | QKD | **Blocked** (no PQC fallback) |
| `QKD_PREFERRED` | QKD, then PQC | PQC fallback with a **new session** |
| `PQC_ALLOWED` | PQC, then QKD | QKD fallback, or PQC by preference |

- A client's claim that a link is down is **ignored**; only measured link/pool state counts (anti-downgrade).
- An intercept-resend scenario raises QBER above the abort threshold and triggers an *eavesdropper-suspected* audit event.

### P6: AES-256-GCM data plane
- 96-bit nonce derived from the frame sequence · **AAD binds** route, probe, session and sequence.
- **64-frame replay window** rejects duplicates and stale sequences.
- Explicit receiver verdicts: `ACCEPTED`, `PLAINTEXT_CANARY`, `INVALID_FRAME`, `REPLAY_REJECTED`, `ROUTE_UNAVAILABLE`, …
- Altered frames, duplicated frames, sessions on quarantined paths and policy-blocked clients **fail closed**.

### QKD → PQC fallback: a policy decision, not an automatic downgrade

```mermaid
sequenceDiagram
    participant P5 as P5 Key Manager
    participant P4 as P4 PQC
    participant P6 as P6 Data Plane
    participant Rx as Receiver / Observer
    P5->>P5: Measure QKD link + pool (client claims ignored)
    P5-->>P4: Policy allows PQC → requires_new_session
    P4->>P4: ML-KEM-768 + ML-DSA-65 authenticated exchange
    P4-->>P6: New directional keys (HKDF-SHA256)
    P6->>Rx: Fresh AES-256-GCM frame
    Rx-->>P6: ACCEPTED (old frames rejected)
    P5->>P5: Audit source change (redacted)
```

### Security evidence reports
Each completed simulation auto-generates a report covering **endpoint authentication, payload confidentiality, message integrity, replay rejection, cross-link key isolation and QKD→PQC fallback**. Every status is derived from real operations: *a blocked or unimplemented check is never reported as PASS.* Reports are persisted in SQLite and exportable as **JSON** and **PDF**, with a SHA-256 digest over canonical JSON (integrity check, *not* a digital signature).

---

## Topology, risk analysis and recovery optimization

### P2: Graph and failure domains
Models satellites, gateways, terminals, clients, feeder links, user beams, access links and **failure domains**. The risk engine reports:

| Finding | Meaning |
|---|---|
| `NO_ROUTE` | The client has no usable route |
| `SINGLE_ROUTE` | Only one usable route |
| `SPOF` | Several apparent routes share a single node |
| `FALSE_REDUNDANCY` | Routes share a failure domain or dependency (gateway, timing site, …) |
| `DATA_GAP` | Missing/invalid data; redundancy not assessed |

Capacity uses a **NetworkX max-flow** model over surviving gateways and satellites.

### P3: CP-SAT recovery plan
**Hard constraints:** at most one route per client · satellite/gateway/route capacity · exclude lost satellites, quarantined gateways, lost failure domains · a key source is used only if **client policy allows it and it is available at that gateway**.

**Objective (lexicographic):**
1. Maximize restored priority (strict mode: one priority-5 client outranks any number of lower-priority ones).
2. Keep the phase-1 optimum, then prefer previous route, preferred key source, client RTO, deterministic tie-break.
3. If CP-SAT fails → greedy plan with `SOLVER_FALLBACK`.

Every rejected route receives a reason such as `SATELLITE_LOST`, `NO_ALLOWED_KEY_SOURCE` or `CAPACITY_TAKEN_BY_HIGHER_PRIORITY`. The optimizer never sees key material, only provider IDs and availability.

---

## 🇪🇺 EU Space integration

<table>
<tr>
<td width="50%" valign="top">

### Galileo: *drives decisions*
- **Real** IGS/BKG broadcast navigation file (2026, day 331), cached with a **SHA-256 recomputed on every read**: a missing or mismatched file yields `UNKNOWN`, never a fabricated value.
- Decodes satellite **health**, computes **elevation/visibility** at two fictional timing sites.
- Result: `TS-BUC` and `TS-LUX` are VERIFIED, but `TS-LUX` has only six usable satellites. The shared timing dependency exposes the Government client's two routes as **`FALSE_REDUNDANCY`**, not true redundancy.
- Timing assessments can influence **gateway availability and recovery-route eligibility**.

</td>
<td width="50%" valign="top">

### Copernicus: *context*
- Sentinel-2 scene metadata through the **Copernicus Data Space Ecosystem**.
- Provides geospatial context and environmental visualization on the globe.
- Establishes the foundation for **future hazard-aware recovery**.
- *Honest scope:* Copernicus currently does **not** influence routing decisions.

</td>
</tr>
</table>

---

## Technology stack

| Layer | Technology | Version / notes |
|---|---|---|
| Language | **Python** | 3.12.8 verified |
| API | **FastAPI**, **Uvicorn**, **Pydantic** | 0.165.0 · 0.55.0 · 2.14.4 |
| Persistence | **SQLite** | JSON run snapshots, immutable topology versions, no external DB |
| Post-quantum | **liboqs / liboqs-python** | native 0.16.0 · wrapper 0.16.0.2 |
| Symmetric crypto | **PyCA cryptography** | 50.0.2 · HKDF-SHA256, AES-256-GCM |
| Graph | **NetworkX** | 3.6.1 · routes, failure domains, max-flow |
| Optimization | **Google OR-Tools CP-SAT** | 9.15.6755 |
| Frontend | **React**, **Vite**, **Tailwind CSS** | 19.3.1 · 8.4.0 · 3.4.17 |
| Rendering | **Canvas 2D** | No WebGL / 3D library |
| Reports | **fpdf2** | 2.9.0 · PDF export |
| Tests | **pytest** | 9.2.0 |
| Deployment | **Docker / Docker Compose** | multi-stage image, SQLite named volume |
| EU Space data | Galileo RINEX (BKG/IGS), Copernicus Data Space | cached + checksum-verified |

---

## Repository layout

```text
.
├── main.py                 # FastAPI app, routes, lifespan wiring
├── api/                    # OpenAPI contract and request/response models
├── models/                 # Shared topology, workflow, evidence models
├── orchestration/          # Workflow, SQLite store, P1 adapters, demo
├── backend/app/security/   # P4 PQC provider, handshake, sessions, P6 bridge
├── security/               # P5 QKD emulator, key manager, policies, audit, AES-GCM
├── security_evidence/      # Validation runner, report schema, JSON/PDF exporters
├── crypto_benchmark/       # Classical vs PQC profiles, statistics, network model
├── graph/                  # P2 route graph, failure domains, Galileo adapter
├── space/                  # Galileo RINEX parser, cache, geometry, timing
├── optimizer/              # P3 CP-SAT model, baselines, scenarios, benchmark
├── lab/                    # P6 simulation engine and terminal demo
├── validation/             # Independent delivery/evidence observer
├── p7-dashboard/           # React + Vite + Tailwind console
├── reports/                # P8 templates, SOC playbook, certificate
├── data/ fixtures/         # Synthetic topology + cached Galileo data
├── benchmarks/ tests/      # Benchmark harness · 773 tests
├── docs/                   # Design, integration and test documentation
└── Dockerfile · docker-compose.yml · requirements*.txt
```

---

## Getting started

### Prerequisites
Python **3.12** (64-bit) · Node.js **20.19+ / 22.12+** · Git + C toolchain (only to build native liboqs) · Docker 28+ (optional). No API keys needed; after install, **no network access is required**.

### 1. Backend

```bash
python3 -m venv .venv
. .venv/bin/activate                  # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.integration.txt

python scripts/check_pqc_environment.py        # verify liboqs
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend

```bash
cd p7-dashboard
npm ci
npm run dev                           # → http://127.0.0.1:5173
```

### 3. Or just Docker 

```bash
docker compose up --build             # full workflow image, API on 127.0.0.1:8000
```

### 4. Run the full lab in a single call

```bash
curl -fsS -X POST 'http://127.0.0.1:8000/api/lab/demo?incident_type=gateway_quarantined'
# also: satellite_loss · qkd_unavailable
```

The `201` response contains the run, topology, findings, incident, **P3 plan**, **P6 receipt**, observer results, **P8 report**, events, crypto map and key-provider snapshot.

### Lab modes (`VELARIS_LAB_MODE`)

| Mode | What runs |
|---|---|
| `p6` *(default)* | The **full** Import → … → Report workflow |
| `pqc` | Civilian slice through Retest, P4 authenticated PQC |
| `qkd_emulated` | Civilian slice through Retest, emulated QKD |
| `disabled` | API/storage only; lab steps return `503` |

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `VELARIS_DB` | `.velaris/backend.sqlite3` | SQLite path |
| `VELARIS_LAB_MODE` | `p6` | `p6` · `qkd_emulated` · `pqc` · `disabled` |
| `VELARIS_PORT` | `8000` | Host port (Compose, loopback) |
| `VELARIS_BUILD_TARGET` | `p1-lab` | `p1-lab` full image · `p1-base` API-only |
| `VITE_API_TARGET` | `http://127.0.0.1:8000` | Frontend proxy target |
| `OQS_INSTALL_PATH` | `~/_oqs` | Native liboqs install root |

> The backend binds to loopback and has **no authentication layer**. Do not expose it publicly.

### Terminal-only demos

```bash
python benchmarks/pqc_benchmark.py            # PQC primitives, handshake, fallback
python -m crypto_benchmark --iterations 200   # classical vs post-quantum
python scripts/qkd_demo.py --seed 7           # QKD, policies, eavesdropper
python -m lab.demo --summary                  # detection → protection → recovery
python -m optimizer.benchmark                 # CP-SAT vs greedy vs naive
python -m orchestration.demo --mode pqc       # civilian P1 slice
```

---

## API overview

Swagger UI at `/docs`, schema at `/openapi.json`, committed contract at `api/openapi.json`.

| Area | Endpoints |
|---|---|
| System | `GET /health` |
| Topology | `GET /api/topology` · `POST /api/topology/import` · `GET /api/topology/risks` |
| Runs & evidence | `GET /api/runs/{run_id}` · `GET /api/runs/{run_id}/evidence/{evidence_ref}` |
| Lab demo | `POST /api/lab/demo?incident_type=…` |
| Security | `POST /api/security/scan` · `/protect` · `/retest` |
| Keys | `GET /api/keys/status` · `/api/keys/qkd/status` · `/audit` · `/metrics` |
| Incidents | `POST /api/incidents` |
| Recovery | `POST /api/recovery/optimize` · `/execute` · `/validate` |
| Reports | `GET /api/results` · `POST /api/reports/generate` · `GET /api/reports` |
| Security evidence | `GET /api/security/reports[/{id}]` · `…/export/json` · `…/export/pdf` |
| Crypto benchmark | `POST/GET /api/security/benchmarks[/{id}]` · `…/export/json` · `…/export/csv` |

---

## Testing

```bash
python -m pytest -q
```

| Suite | Collected | Result |
|---|---|---|
| P4 PQC | 160 | ✅ 160 passed |
| P5 QKD & key management | 262 | ✅ 262 passed |
| P1 backend / workflow / live lab | 62 | ✅ 62 passed |
| P2 graph | 121 | ✅ 121 passed |
| P2 Galileo / space | 36 | ✅ 36 passed |
| P3 optimizer | 28 | ✅ 28 passed |
| P6 lab engine, demo, observer, QKD bridge | 48 | ✅ 48 passed |
| P8 acceptance | 39 | ✅ 38 passed · 1 xfailed |
| Security evidence | 6 | ✅ 6 passed |
| Cryptographic benchmark | 11 | ✅ 11 passed |
| **Full repository** | **773** | **✅ 772 passed · 1 xfailed** |

*Verified on 2026-11-28: Windows 11, CPython 3.12.8, native liboqs 0.16.0.* The single `xfail` is a documented open product gap (a no-route recovery returns `409` and produces no report), and it is **not** counted as a passing check.

---

## Benchmarks

### P4 post-quantum primitives (100 iterations, median)

| Operation | Median | p95 |
|---|---|---|
| ML-KEM-768 keygen / encaps / decaps | 89.6 µs / 90.05 µs / 36.5 µs | 127.1 / 200.6 / 41.8 µs |
| ML-DSA-65 keygen / sign / verify | 146.1 µs / 299.25 µs / 93.4 µs | 199.8 / 794.4 / 105.5 µs |
| HKDF-SHA256 derivation | 8.6 µs | 9.0 µs |
| **Complete authenticated handshake** | **1.602 ms** | 2.674 ms |
| Session establishment / rotation | 1.674 ms / 1.622 ms | 2.325 / 2.595 ms |
| **QKD → PQC fallback** | **1.861 ms** | 2.982 ms |

### Classical vs post-quantum (200 iterations, 20 warm-up)

| Metric | Classical | PQC |
|---|---|---|
| Handshake median | 0.816 ms | 2.247 ms |
| Handshake p95 | 1.289 ms | 3.462 ms |
| Serialized handshake | 532 B | 12,104 B |
| AES-256-GCM 1 MiB encryption | 1.059 ms | 1.009 ms |

> The takeaway: PQC costs a few extra milliseconds and ~11 KB per handshake, while bulk encryption cost stays the same. Network scenarios in the dashboard are **models**, not measurements.

---

## Fictional clients

| Client | Priority | Demand | Allowed key sources |
|---|---|---|---|
| Military Command `CL-MIL` | 5 | 20 Mbps | QKD only |
| Government `CL-GOV` | 4 | 25 Mbps | QKD preferred, PQC fallback |
| Emergency Services `CL-EMS` | 5 | 30 Mbps | QKD preferred, PQC fallback |
| Critical Infrastructure `CL-CI` | 3 | 20 Mbps | PQC preferred, QKD fallback |
| Commercial Services `CL-COM` | 1 | 15 Mbps | PQC preferred, QKD fallback |

**The demo story:** a gateway is quarantined and QKD keys are exhausted. `emergency` recovers on a backup route with a **PQC** key and verified delivery, while the **QKD-only** `command` client correctly **stays blocked**. Five clients need 110 Mbps, but only 75 Mbps remain, and the optimizer decides who gets restored *and* stays policy-compliant.

---

## Business potential

The global satellite encryption market was estimated at **$5.2B in 2024**, projected to reach **$12.2B by 2033** (DataIntelo; broader than VELARIS' scope). The EU PQC roadmap creates additional urgency.

**First target accounts:** European satcom integrators and ground-station providers (Telespazio, KSAT) → satellite operators (SES, Eutelsat, Hispasat) → aerospace & defence (Airbus, Thales Alenia Space). *Prospects only, not confirmed partners.*
**Who pays:** Service Assurance / CISO / Engineering.

| Offer | Price (proposed, excl. VAT) |
|---|---|
| 6-week cybersecurity & resilience pilot | €10,000 |
| One-time infrastructure integration | €20,000 |
| Standard software licence | €30,000 / year |
| Quantum Assurance add-on | €10,000 / year |
| Enterprise on-premises licence | €90,000 / year |
| Future government & defence edition | €250,000 / year |

**Go-to-market:** interviews → paid pilot → integration → renewal. **On-premises first**: sensitive infrastructure data stays in the customer's environment; EU-hosted cloud for non-sensitive assessments.

| Year | Phase | Paid pilots | Active licences | Projected revenue |
|---|---|---|---|---|
| 2027 | Validate | 2 | 0 | €20,000 |
| 2028 | Commercialise | 4 | 1 | €75,000 |
| 2029 | Scale | 6 | 3 | €170,000 |

*Pricing and projections are proposed commercial targets, not contracted revenue.*

---

## References and licenses

- [FIPS 203 (ML-KEM)](https://csrc.nist.gov/pubs/fips/203/final) · [FIPS 204 (ML-DSA)](https://csrc.nist.gov/pubs/fips/204/final) · [RFC 5869 (HKDF)](https://www.rfc-editor.org/rfc/rfc5869) · [NIST SP 800-38D (GCM)](https://csrc.nist.gov/pubs/sp/800/38/d/final) · [NIST PQC project](https://csrc.nist.gov/projects/post-quantum-cryptography)
- *Don't Look Up*, ACM CCS 2025 · European Commission, *Coordinated Implementation Roadmap for the Transition to PQC* (23 June 2025)
- [Open Quantum Safe liboqs](https://openquantumsafe.org) · [PyCA cryptography](https://cryptography.io) · [FastAPI](https://fastapi.tiangolo.com) · [Pydantic](https://docs.pydantic.dev) · [NetworkX](https://networkx.org) · [Google OR-Tools](https://developers.google.com/optimization) · [React](https://react.dev) · [Vite](https://vite.dev) · [Tailwind CSS](https://tailwindcss.com)
- [CASSINI Hackathons](https://www.cassini.eu) · BKG/IGS broadcast navigation data · Copernicus Data Space Ecosystem

**License:** no project `LICENSE` file is present yet. Add one before redistributing. Third-party dependencies remain under their own licenses; Galileo data remains subject to the source archive's terms.

---

<div align="center">

### *Anticipate failure. Protect communications. Preserve mission continuity.*

**[Watch the demo](https://www.youtube.com/watch?v=P7OxxDWqjO8)** · **[🌐 Taikai project page](https://taikai.network)** · **[Source code](https://github.com/cosmincreato/velaris)**

<sub>VELARIS · 12th CASSINI Hackathon · EU Space for Peace and Resilience · All clients and organisations are fictional.</sub>

</div>
