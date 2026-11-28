# SOC Response Playbook (lab exercise only)

Owner: P8 · Reviewers: P5, P6 · **Not for use on any real network.** It supports a contingency drill and a cyber recovery and response plan in the synthetic lab.

Roles: SOC analyst (SOC), network operations (NetOps), key management (Keys), service assurance (Assurance), incident manager (IM).

## Standing rules
1. Unknown is not safe: a new route is unverified until the observer sees delivery.
2. Never lower a client's security policy automatically.
3. Never log or share keys, secrets or plaintext payloads.
4. Record time, action and evidence for every step.

## First five actions for any incident
| # | Action | Role |
|---|---|---|
| 1 | Record events, targets and times | SOC |
| 2 | List affected clients and shared dependencies | NetOps |
| 3 | Check QKD link state and key stock (metadata only) | Keys |
| 4 | Build a recovery plan from eligible routes on the current state | NetOps |
| 5 | Declare an IM lead if two or more backups for one client fail, or a priority-5 client is unrestored | SOC |

## Playbooks (trigger names as they appear in the code)

| ID | Trigger and severity | Actions in order (role) | Do not | Escalate to | Exit when |
|---|---|---|---|---|---|
| PB-01 Plaintext | `PLAINTEXT_DETECTED` · HIGH | Mark route not secure (SOC); protect (Keys); retest (SOC) | Mark fixed before retest | IM | `NO_CANARY_OBSERVED` and receiver `ACCEPTED` |
| PB-02 Satellite loss | `satellite_loss` / `SATELLITE_LOSS` · HIGH | Remove its routes (NetOps); recompute capacity (NetOps); re-plan (NetOps); validate (SOC) | Assume a backup is independent | IM | Delivery verified, or a recorded reason per client |
| PB-03 Gateway quarantined | `gateway_quarantined` / `GATEWAY_QUARANTINE` · CRITICAL | Quarantine in model (SOC); exclude routes (NetOps); new sessions elsewhere (Keys); validate (SOC) | Reuse sessions that crossed it | IM | No allocation uses it; delivery verified |
| PB-04 QKD unavailable | `qkd_unavailable` / `QKD_LINK_DOWN` · HIGH | Check usable stock (Keys); apply each client policy (Keys); authorised PQC with a new session (Keys); validate (SOC) | Treat PQC as allowed by default | Assurance | Every client delivered within policy or recorded blocked |
| PB-05 No key for a QKD-only client | `QKD_KEY_UNAVAILABLE`, `POLICY_FORBIDS_SOURCE` · CRITICAL | Keep blocked (SOC); record reason (SOC); notify service owner (IM); request keys (Keys) | Downgrade to PQC or plaintext | IM | New keys, new session, delivery verified |
| PB-06 Simultaneous backup failure | Two or more backups of one client unavailable, or graph `NO_ROUTE` · CRITICAL | See sequence below | Promise restoration beyond capacity | IM | Priority applied; unrestored clients notified |
| PB-07 QKD restored | `QKD_LINK_UP`, `QKD_KEYS_PROVISIONED` · MEDIUM | Re-evaluate policy (Keys); re-plan (NetOps); approve any displacement (IM); rotate session (Keys); validate (SOC) | Silently displace a restored service; reuse old keys | IM | New session verified; old frame rejected |
| PB-08 Validation failed | `INVALID_FRAME`, `REPLAY_REJECTED`, `SESSION_MISMATCH` on a real probe · CRITICAL | Stop using the route (NetOps); preserve evidence (SOC); re-plan (NetOps) | Retry until it passes without recording failures | IM | Delivery verified on a good route, or client recorded unrestored |
| PB-09 Peer trust failure | `PEER_AUTHENTICATION_FAILED`, `PEER_TRUST_REVOKED`, `CRYPTO_UNAVAILABLE` · CRITICAL | Send nothing (SOC); retire sessions (Keys); investigate identity (IM) | Fail open, or switch path to the same revoked peer | IM | Trusted identity re-established and verified |
| PB-10 Plan or capacity rejected | `STALE_PLAN`, `CAPACITY_EXCEEDED`, `ROUTE_UNAVAILABLE` · HIGH | Rebuild the plan on current state (NetOps); apply priority (NetOps) | Execute a stale plan | Assurance | Current plan executed and verified |
| PB-11 Timing or shared dependency | `FALSE_REDUNDANCY`, `SPOF`, Galileo timing `UNKNOWN` or degraded · MEDIUM | Treat dependent routes as one failure unit (NetOps); record data source and time (SOC); choose an independent path (NetOps) | Substitute unmarked mock data | Assurance | Independent path confirmed or limitation reported |

## PB-06 sequence: simultaneous backup failure
1. Freeze changes to the lab configuration and record its version.
2. Identify the common cause: power, timing site, node or key supply.
3. Remove every route that depends on it.
4. Filter remaining routes by status, quarantine, terminal compatibility and key policy.
5. Allocate by priority within satellite, gateway and key limits.
6. Record one reason per unrestored client and notify its owner role.
7. Execute, observe delivery, and only then report restored.
8. Schedule re-evaluation when capacity or keys change.
