# C3-ORBIT P6 simulation lab

The Python engine models a satellite-to-client path through a gateway and terminal. Each run has its own topology, session state, QKD inventory and event journal. The transport forwards laboratory frame bytes in-process. It models path availability and capacity allocations. It measures local event times through a monotonic clock, with a replaceable clock for tests.

## Run the standalone P6 acceptance suite

Run these commands from the repository root with Python 3.11 or later and a virtual environment active.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_lab_engine.py tests/test_lab_demo.py
```

## Run the demo

From the repository root with the virtual environment active, run the bundled scenario. This command shows the machine paths in the terminal and saves data from the same run for the dashboard.

```sh
python -m lab.demo --summary --output demo-run.json
```

The same demo can use P4's imported authenticated handshake. [P4 and P6 integration](p4-p6-integration.md)

The scenario shows the plaintext canary, protected delivery over emulated QKD, rejection of altered and replayed frames, gateway quarantine, and QKD exhaustion. The emergency client recovers over its backup route using PQC. The command client's QKD-only policy blocks recovery. The JSON comes from a fresh lab run. Event times are relative to the start of the local run and the recovery duration starts at gateway quarantine.

To demonstrate the behavior behind the four stages, run the focused acceptance cases.

```sh
python -m pytest -v tests/test_lab_engine.py -k "plaintext_scan or invalid_frame or replay_concurrency or combined_fault"
```

## How the lab represents machines

| Role | Lab behavior |
| --- | --- |
| Satellite sender | `prepare_probe()` creates a frame carrying the synthetic canary or encrypts the payload at the sending endpoint. |
| Gateway and terminal | `deliver()` represents forwarding on the configured path and records a `FrameObservation` per hop with a wire digest and canary indication. |
| Client receiver | Resolves the active session, checks authentication and freshness, and records a digest of each accepted payload. |
| Scanner and demo analysis | `scan_plaintext()` reads hop observations. The demo joins hop observations to the receiver result by `delivery_id` and compares the accepted digest against the expected payload. |

`Topology` holds the components and clients. A `Route` selects one satellite, gateway, and terminal for a client. The fixture's primary and backup gateways belong to distinct failure domains. Machine roles and link failures run inside one Python process today. The terminal summary prints both the configured routes and the path observed for each probe.

## Connect the dashboard

Use the backend's FastAPI `app` object to expose a demo endpoint. Each request starts one isolated lab run. The endpoint and CLI use the same JSON contract.

```python
from lab.demo import run_demo

@app.post("/api/lab/runs")
def run_lab_demo():
    return run_demo()
```

The FastAPI handler can return the result dictionary directly. [FastAPI response basics](https://fastapi.tiangolo.com/tutorial/first-steps/#step-5-return-the-content)

| Dashboard area | Response fields |
| --- | --- |
| Infrastructure graph | `topology.components`, `topology.routes`, and the selected stage's `crypto_map.routes` |
| Security scanner | `stages[].scan` and `stages[].probes`, including the synthetic plaintext or bounded ciphertext `wire_preview` when present |
| Quantum panel | `stages[].crypto_map.qkd_link_up`, `qkd_keys_available`, and each route's active algorithm metadata |
| Incident and recovery | `events` in ascending `index`, `stages[].execution.allocations`, and `recovered_deliveries` with observed backup delivery and recovery duration |

The response records `schema_version` and `run_id`. The frontend can render each stage from the returned result and use a shared `delivery_id` to link a probe, its path observations, and its receiver verdict. Store the response under `run_id` on the backend when the UI needs to reopen a completed run. The bundled scenario uses predefined route allocations and local lab timings.

## Engine interface

| Operation | Behavior |
| --- | --- |
| `LabEngine(topology, plaintext_routes=..., qkd_keys=...)` | Starts an isolated run. A plaintext fixture permits the synthetic canary on one configured route per client until that client is protected. |
| `probe(route_id, payload, probe_id=...)` | Prepares and delivers a probe in one operation. `prepare_probe()` and `deliver()` can be called separately to test replay, handover and corruption. |
| `scan_plaintext(route_id, after=...)` | Returns observed canary detections, traffic with no observed canary, or no traffic. The scanner measures the synthetic marker. A receiver verdict establishes whether a particular protected probe was accepted. |
| `protect(route_id, key_source=..., rotate=...)` | Activates one route. The client policy supplies the source preference unless the caller specifies an authorized source. `rotate=True` requests a fresh session and requires fresh source material. |
| `inject(incident)` and `provision_qkd(count)` | Changes fixture state and records a new incident epoch. Satellite loss, gateway quarantine and failed shared domains affect every route referencing the corresponding resource. |
| `create_plan(requests)` and `execute(plan)` | Accepts ordered P3 or operator allocations. Execution rechecks epoch, route health, policy, capacity, and keys. A retry with the same plan returns its original result. |
| `crypto_map()` | Returns a snapshot with route states, peer IDs, failure domains, ordered source policy, eligible sources, active algorithm metadata, and QKD link and pool status. The typed snapshot can be serialized with `json.dumps(dataclasses.asdict(snapshot))`. |

The lab supports unidirectional AES-256-GCM data traffic. HKDF-SHA-256 derives context-bound traffic and key-confirmation keys. The PQC path uses real ML-KEM-768 and pre-provisioned lab ML-DSA-65 identities, with mutual confirmation before activation. The QKD path draws a cryptographically random, expiring key from a simulated pool with one key consumed per new session. A client's `allow_cached_qkd` flag governs use of unexpired cached material while the QKD link is down. Stock exhaustion affects new sessions. Existing sessions follow their TTL, policy, and route health. [ML-KEM library documentation](https://cryptography.io/en/50.0.2/hazmat/primitives/asymmetric/mlkem/) · [ML-DSA library documentation](https://cryptography.io/en/stable/hazmat/primitives/asymmetric/mldsa/)

## Observer handoff

Use `events(after=last_index)` for an ordered, in-memory snapshot. A `FrameObservation` contains a hop ID, timestamp, frame digest, and canary indication. A `ReceiverVerdict` contains the destination, outcome, and accepted payload digest. Use `delivery_id` to join the hops and receiver result for a specific transit attempt, including separate attempts to deliver the same probe. The run ID, topology version, incident epoch, route ID, session ID, and probe ID provide the decision context. Choose a fresh synthetic payload and compare its expected digest with the receiver's accepted digest.

Compare incident and delivery timestamps from the same run to measure the time to the first accepted recovery probe. An activated route is `UNVERIFIED`. The observer will use the event journal and allocation result to determine proof and persistence. The engine keeps keys and raw payloads outside the journal and cryptographic map. Network paths, throughput limits, trust roots and incidents belong to the lab fixture.
