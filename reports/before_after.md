# Before and After Report

Synthetic lab, QKD emulated. Code: `master` `a6c6a34` plus the P8 report notes. Source folder: `evidence/run-a6c6a34/`.
Clients are fictitious. Times are in-process lab times, not network recovery times. Run IDs and timings change on every run.

## 1. Protection: before and after (observed, integrated `p6` lab)
Source: `report-verification.json`, scenario `gateway_quarantined`.

| Indicator | Before | After |
|---|---|---|
| Both primary routes | Plaintext test marker readable on the path | Marker not observed |
| Intended receiver | Accepts a readable marker | Accepts the matching protected message (AES-256-GCM, emulated QKD key) |
| Altered frame | not tested | Rejected (`INVALID_FRAME`) |
| Duplicate frame | not tested | Rejected (`REPLAY_REJECTED`) |

The altered and duplicate frame checks run on one route (`emergency-primary`). The "before" proofs are in the scan response;
the report does not cite them.

## 2. Incident and recovery (observed, one run per incident)

| Incident | Client | After recovery | Incident to accepted delivery | Objective |
|---|---|---|---|---|
| Gateway quarantined | `command` (QKD only) | **Not restored**: `command-backup` QKD_KEY_UNAVAILABLE; `command-primary` ROUTE_UNAVAILABLE | none | not stated |
| Gateway quarantined | `emergency` | Delivery verified on `emergency-backup`, PQC | 31.2 ms | Met (2 s) |
| Satellite loss | `command` (QKD only) | **Not restored**: `command-backup` QKD_KEY_UNAVAILABLE; `command-primary` ROUTE_UNAVAILABLE | none | not stated |
| Satellite loss | `emergency` | Delivery verified on `emergency-backup`, PQC | 19.3 ms | Met (2 s) |
| QKD unavailable | `command` (QKD only) | **Not restored**: `command-backup` QKD_KEY_UNAVAILABLE; `command-primary` QKD_KEY_UNAVAILABLE | none | not stated |
| QKD unavailable | `emergency` | Delivery verified on `emergency-backup`, PQC | 21.0 ms | Met (2 s) |

Result in each of the three runs: **1 of 2 clients restored**.

## 3. Larger topology (`data/topology_demo.p1.json`, gateway `GW-FRA` quarantined)
Source: `gap-probes.json`, `p2_fixture`.

| Client | Outcome |
|---|---|
| `CL-EMS`, `CL-GOV`, `CL-CI` | Delivery verified after the incident. No restoration time recorded: the lab did not count them as interrupted |
| `CL-MIL` | Not restored: backups `CAPACITY_EXCEEDED`, primary `ROUTE_UNAVAILABLE` |
| `CL-COM` | Not restored: its route is `ROUTE_UNAVAILABLE` |

## 4. Capacity and policy case (automated test, predefined allocation order)
`test_75_mbps_capacity_fixture_separates_policy_and_capacity_exclusions`: one 75 Mbps gateway, QKD down and exhausted.
Government (25 Mbps), Emergency Services (30) and Critical Infrastructure (20) are delivered; Military Command (20) is blocked with
`QKD_KEY_UNAVAILABLE` and Commercial Services (15) with `CAPACITY_EXCEEDED`. This is **not** an optimizer result.

## 5. Baseline vs optimized plan (**planned allocations only**)
Source: `benchmark.json`. Strict priority mode, synthetic topology. These plans were not executed.
Each cell: clients planned / total, priority points, Mbps.

| Scenario | Optimizer | Greedy baseline | Naive baseline |
|---|---|---|---|
| `satellite_loss` | 2/5, 10, 50 | 2/5, 10, 50 | 2/5, 10, 50 |
| `satellite_loss_qkd_exhausted` | 3/5, 12, 75 | 1/5, 5, 30 | 2/5, 10, 50, **1 violation** |
| `gateway_quarantined` | 2/5, 10, 50 | 2/5, 10, 50 | 2/5, 10, 50 |
| `qkd_unavailable_frankfurt` | 4/5, 15, 90 | 4/5, 15, 90 | 4/5, 15, 90 |

- The optimizer differs from the greedy baseline in one of these four named scenarios. In the other three they tie.
- In that scenario the naive baseline breaks a policy rule: it plans PQC for the QKD-only client.
- In the random-seed scenarios the optimizer does not lead on every column; strict mode ranks priority first.

## Disclaimers
- QKD is emulated in software; no physical quantum key distribution is performed.
- The laboratory, topology, clients and messages are synthetic and isolated; no live network is controlled or tested.
- No customer is confirmed.
- Government and programme budgets are market signals, not the startup's TAM or revenue.
- This Continuity Evidence Certificate is not an accredited certification or proof of regulatory compliance.
