# C3-ORBIT P4 and P6 Encrypted Lab Integration

`bogdii` includes the 79 commits in `master` through `f08ec94`, plus the P6 simulation lab. The P4-backed demo completed authenticated PQC key establishment and delivered a fresh AES-256-GCM payload to the emergency client over the backup route. The QKD-only command client remained blocked after emulated QKD exhaustion.

The combined repository suite returned **518 passed in 27.03 seconds** on Windows with Python `3.14.3` and native liboqs `0.16.0`. The P4–P5 tests used the current endpoint-local provider and completed alongside the P4–P6 payload test. Pytest reported one Starlette deprecation warning for the HTTPX test client. [Combined pytest output](../artifacts/p4-p6-pytest-output.txt)

## Algorithms in the combined branch

- **P2 topology.** The graph joins feeder and user-beam links through shared satellites, then filters routes by node health, failure domains, timing status, and policy-compatible key sources. A NetworkX maximum-flow calculation estimates the feeder network's capacity. Cached Galileo data feeds the timing assessment. [Route evaluation and capacity](../graph/routes.py) · [Galileo provenance](galileo_provenance.md)
- **P4 key establishment.** The liboqs handshake uses ML-KEM-768 and pinned ML-DSA-65 identities. It binds the endpoint identities and the algorithm suite to the transcript, derives directional keys with HKDF-SHA-256, and confirms key possession before the data-plane handoff. [P4 handshake](../backend/app/security/handshake.py)
- **P5 key management.** The emulated BB84 pipeline includes a channel model, decoy-state statistics, Cascade error correction, an authenticated classical transcript, and Toeplitz hashing for privacy amplification. P5 builds links from P2 topology, issues keys from per-link pools, and can use P4's PQC provider. Its eligibility data exposes availability and budgets for a future optimizer. [P5 emulator](qkd-emulator.md) · [P4 key provider](../backend/app/security/pqc_provider.py) · [Route eligibility](../security/qkd_eligibility.py)
- **P6 execution.** The lab executes supplied allocations in order, checks route health, capacity, policy and key availability, and verifies delivery through the simulated path. The demo supplies the route candidates. The future optimizer can use P5's eligibility and budget metadata when selecting those candidates. [P6 engine](../lab/engine.py)

P5 maps a one-element `[PQC]` preference list to `PQC_ALLOWED`, whose policy table also permits QKD fallback. If the common backend supports strict PQC-only clients, preserve the single allowed source across that boundary. [P5 policy mapping](../security/policies.py)

## P4 interface for P6

`LabEngine` accepts a `PqcTrafficProvider` through `pqc_exchange`. Its `establish(sender, receiver, context)` method returns a P6 traffic session after authenticating both endpoints. The P4 adapter binds the lab context to the handshake session ID, completes P4's signed exchange and key confirmation, then gives the initiator's outgoing AES key and the responder's matching incoming AES key to P6. P6 retains frame construction, sequence numbers, GCM nonce allocation, replay checks, and receiver evidence. The adapter is the boundary between the two existing implementations. [P4 adapter](../backend/app/security/p6_transport.py) · [P6 frame protection](../security/encryption.py)

The demo provisions synthetic endpoint identities in-process. The shared backend can later provide its endpoint identities and trust store, and use the imported P4 session manager for session lifetime and rotation. The lab currently runs its own emulated QKD stock alongside the imported P5 key manager. [P4 session manager](../backend/app/security/session.py)

## Run the P4-backed demo and tests

Install dependencies from `requirements.txt` and make native liboqs `0.16.0` available as described in the P4 setup. The test machine used the checksum-verified MSYS2 Windows package. Set `OQS_INSTALL_PATH` to the native install directory if it differs from the liboqs wrapper's default. [Native setup](PQC.md#6-native-prerequisites) · [MSYS2 liboqs package](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-liboqs)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONPATH = (Resolve-Path .\backend).Path
.\.venv\Scripts\python.exe -m lab.demo --p4 --summary --output .\demo-run.json
.\.venv\Scripts\python.exe -m pytest -vv --color=no backend/tests/test_p4_p6_lab.py tests/security/test_qkd_p4_integration.py
.\.venv\Scripts\python.exe -m pytest -vv --color=no
```

The demo prints `pqc_recovery | ACCEPTED`, `Receiver payload matches | yes`, and `Verified recoveries | 1`. The JSON groups the accepted receiver verdict and observed backup hops under the same `delivery_id`.
