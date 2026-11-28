# OrbitalShield C3-ORBIT technical review

## P6 Cybersecurity & Simulation Engineering

**Review basis.** The supplied *OrbitalShield C3-ORBIT Final Quantum Technical Plan* defines P6 on p. 8, the shared contracts on pp. 11–12, and the demo and acceptance criteria on pp. 13–15. The local `bogdii` branch was at `0a364db` and contained two Markdown files when reviewed. Implementation and runtime acceptance remain unverified. The findings below identify design gaps, integration decisions, and executable acceptance criteria for the planned isolated lab.

**Signoff criterion.** Starting with an observed plaintext message, P6 must show secure delivery after protection and again after incident recovery. For each recovery claim, the observer must correlate a frame on the selected lab path with authenticated acceptance of the expected fresh message at the intended receiver. The report must also show that clients whose policies prohibit fallback remain blocked. A newly planned route starts in `UNVERIFIED` as specified on p. 11.

## Workflow review

| Workflow step | P6 review and evidence |
| --- | --- |
| 1. Configure infrastructure | P1/P2 validate stable IDs, route and failure-domain references, Mbps, RTO in seconds, and client policy. P6 records the starting topology and policy versions against the run. |
| 2. Protect communications | P6 extends the workflow with a plaintext scan before protection and a receiver-backed retest after protection. Exercise AES-256-GCM over the lab transport with QKD-emulated material and with a separate real ML-KEM-768 session. |
| 3. Simulate incidents | Drive satellite loss, gateway quarantine, QKD link down, and key-pool exhaustion as explicit lab state transitions. Run single faults first for attribution and a combined fault for the demo. Keep synthetic traffic and incident controls inside the lab. |
| 4. Detect impact | P6 observes plaintext on the lab path. P2 resolves shared failure domains and affected clients. A simulated compromise is an input to quarantine. A failed probe is an availability finding. Record both independently of any plaintext finding. |
| 5. Optimize recovery | P3 derives a plan from eligible routes, residual per-resource capacity, client SLA and priority, and key availability. P6 checks that the chosen allocations can execute against current state and records explicit exclusion reasons. |
| 6. Restore securely | P5 authorizes the source and reserves key capacity at execution. P4 authenticates the peer and establishes PQC material where permitted. P6 opens a fresh data session and verifies actual delivery. |
| 7. Validate recovery | Separately verify route traversal, intended receiver, session context, AEAD integrity, freshness and exact payload match. Record rejection outcomes with the same rigor as successful delivery. |
| 8. Report | P8 consumes P6 observations and P3 benchmark output. Report planned and verified allocations, policy and capacity exclusions, observed RTO, SLA, modeled cost, and the tested crypto configuration with evidence references. |

## Priority design findings

### 1. A planner result cannot establish secure delivery

P1 can orchestrate `scan`, `protect`, `retest`, and `execute`. The P6 observer needs its own read path to the lab frame observation point and a separate receiver verdict tied to the same probe ID and run. Derive the final verdict from those observations and the expected endpoint and policy. For the demo, the scanner can use a known synthetic plaintext marker observed on the lab transport. Classify absent traffic as inconclusive for the scan. After protection, require both a protected frame on the expected path and fresh authenticated delivery of the challenge. Keep keys, KEM secrets, and decrypted payloads out of observation records and reports.

Use a private lab network and resolve scan, incident, and execution targets from allowlisted topology IDs. Define where encryption starts and ends before instrumenting the lab. A forwarding gateway should handle protected frames without holding endpoint traffic keys. If a gateway terminates encryption, validate each protected leg and record the gateway as a trusted endpoint of that leg. The observer should see frame metadata and receiver outcomes without access to traffic keys.

### 2. Key establishment, peer identity, and data protection require separate checks

NIST FIPS 203 defines ML-KEM-768 for shared-secret establishment. P4 owns authenticated peer identity and confirmation that the endpoints hold matching key material. The plan allows ML-DSA as an optional signature mechanism and makes authentication mandatory. Record the actual authentication mechanism in every run and its trust basis. An MVP with a provisioned lab trust anchor should describe that mechanism explicitly. Run encapsulation and decapsulation at the two lab endpoints and demonstrate delivery under keys derived from their respective results. Keep the key-establishment mechanism, peer-authentication mechanism and data cipher as separate evidence fields. [NIST FIPS 203](https://csrc.nist.gov/pubs/fips/203/final) · [NIST FIPS 204](https://csrc.nist.gov/pubs/fips/204/final) · [NIST SP 800-227 §4.4](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-227.pdf#page=28)

Use library HKDF with separate context labels for the protocol version, endpoint identities, session, source, and traffic direction. Use library AES-256-GCM with 32-byte keys, 96-bit nonces unique per traffic key, and full 128-bit tags. Authenticate the frame header consistently, including the session ID and sequence number, and verify those values against trusted session context. Define nonce allocation across concurrent senders and restarts. A simple lab design uses a monotonic per-direction sequence and requires a fresh session key after sender state is lost. Authenticate each frame before updating receiver replay state, then check and record freshness atomically before application delivery. Keep separate replay state by session and direction. GCM validates integrity and authenticity of the frame under the traffic key. The receiver enforces freshness. [RFC 5869 §3.2](https://www.rfc-editor.org/rfc/rfc5869.html#section-3.2) · [NIST SP 800-38D](https://csrc.nist.gov/pubs/sp/800/38/d/final) · [RFC 5116 §§1.2, 3.1 and 5.2](https://www.rfc-editor.org/rfc/rfc5116.html)

### 3. QKD link state, key inventory, and session eligibility are distinct

The p. 11 `allowed_key_sources` field establishes permission. P5 must also define source preference for `QKD-preferred` and what happens to unexpired reservations and active sessions when the QKD link drops. Cover link down with inventory, offline with exhaustion, key expiry, and provider return separately. If a QKD-only client has no eligible key, record a policy or key availability block. If a flexible client can use PQC, authenticate and establish a new session before sending data. Treat peer authentication failure as an explicit failure. On QKD return, reevaluate the policy and rekey where required. Label the two paths **QKD-emulated key source** and **ML-KEM-768 key establishment**. Record the exact data cipher for both.

### 4. Revalidate at execution and before granting a recovery verdict

A gateway can be quarantined or the last key allocated after P3 produces a valid plan. Tie allocations to the topology version, incident epoch, client policy, expected peers, and key reservation. P1/P5 should validate eligibility when activating the route, reserve shared resources with concurrency control, and make an execution retry idempotent by `run_id` and allocation ID. A failed or superseded execution must release resources according to the reservation lifecycle. Retire sessions associated with quarantined peers or revoked key material. P6 should verify that receiver evidence still refers to the active route and incident epoch before marking recovery successful. Distinguish policy, capacity, unavailable key, stale plan, and validation failures in result data.

## P6 acceptance matrix

| Scenario | Required observation |
| --- | --- |
| Plaintext baseline and protection | The observer detects the synthetic canary before remediation. After protection the lab path carries a protected frame and the intended receiver accepts the fresh expected payload under the expected policy and session. |
| Wrong key, modified frame or metadata | The receiver rejects each controlled negative fixture. Delivery count stays zero for those probes, and rejection leaves replay state available for the valid frame. |
| Duplicate across retry or session change | Two concurrent submissions of the same valid frame produce one delivery and one replay rejection in that session. A retired-session frame is rejected after rekey or after restart under a new session. |
| Satellite loss and gateway quarantine | P2 marks the affected routes and any alternatives sharing the failed domain. Execution rejects a stale plan that still selects a quarantined path. An eligible alternative passes the receiver-backed retest. |
| QKD offline with usable inventory | The verdict follows the explicitly configured policy for usable stock and already-established sessions. Record key inventory state alongside source selection. |
| QKD offline and exhausted | A fallback-eligible client receives a fresh payload through an authenticated PQC-backed session. A QKD-only client receives no restored delivery and has a policy-related explanation. Repeat with a failed peer-authentication case. |
| QKD returns | Policy reevaluation is recorded. If migration is selected, a fresh session is verified and the prior session is retired. |
| Parallel recovery and retry | Concurrent allocations competing for one remaining key cannot both consume it. Repeating the same execution request preserves one allocation and one coherent result. |

For the p. 13 fixture, assume one 75 Mbps shared limit, enough PQC capacity, compatible routes for all flexible clients, and whole-demand allocations. The unique maximum total priority is **12** at **75 Mbps**. Government takes 25 Mbps, Emergency Services 30 Mbps, and Critical Infrastructure 20 Mbps. Military Command is blocked by its QKD-only policy after exhaustion. Commercial Services is eligible and loses on capacity and priority. This is a calculated test expectation. The actual fixture must also exercise per-satellite, per-gateway, and failure-domain constraints.

## Evidence, measurement, and handoff

- **Evidence record for P8.** Include `run_id`, scenario and strategy, topology and policy versions, incident epoch, client and route IDs, non-secret session and probe identifiers, key source, authentication method, AEAD, expected and observed outcomes, verdict, reason, timestamps, and evidence references. Store synthetic protected-frame evidence or its digest and a separate receiver verdict. Express the security result as the controls verified in the isolated lab. QKD is emulated throughout the demo.
- **Clock and benchmark.** Per client, measure recovery from the injected fault to first independently verified policy-compliant delivery. Record detection, solve, session establishment, and delivery milestones, and keep modeled propagation or estimated cost separate from measured lab timings. Use a shared monotonic measurement point or a documented clock correlation across processes. Compare baseline and optimizer from identical topology, fault schedule, demand, policies, key inventory and observer criteria. A probe demonstrates delivery. Demonstrated sustained Mbps needs a separate load measurement.
- **Integration order.** Agree on probe/evidence fields with P1/P8 and provider/session semantics with P4/P5 while preparing the isolated sender, forwarding emulator, receiver and observer. Deliver the plaintext-to-encrypted smoke test by the global T+8h checkpoint on p. 14. This precedes the end of the P6 AES integration task on p. 8. Implement the smallest provider-to-receiver path first and add replay, faults and the baseline comparison incrementally. Coordinate with P2/P3 on active route and failure-domain versions before the combined demo.
