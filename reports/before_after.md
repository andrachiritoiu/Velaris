# Before and After Report

Synthetic lab, QKD emulated. Commit `65599ef`. Two different "before and after" views; do not mix them.

## 1. Protection: before and after (measured, one saved run)
Source: `evidence/lab-demo-p4.json`, run `2dbfe740c7164b21836293341f687a3e`.

| Indicator | Before | After |
|---|---|---|
| Scanner on `emergency-primary` | Plaintext detected | Test marker not observed |
| Intended receiver | Accepts a readable marker | Accepts the matching protected message |
| Altered frame | not tested | Rejected |
| Duplicate frame | not tested | Rejected |

## 2. Incident and recovery (measured, same run)
| Client (fictitious) | After incident | After recovery |
|---|---|---|
| `emergency` | Primary path unavailable | Delivery verified on backup, PQC |
| `command` (QKD only) | Gateway quarantined, no QKD key | Blocked: `QKD_KEY_UNAVAILABLE` |

Recovered with verified delivery: **1 of 2**. Quarantine to accepted delivery: **3.3 ms lab time** (in-process).

## 3. Capacity and policy case (automated test, predefined allocation order)
`test_75_mbps_capacity_fixture_separates_policy_and_capacity_exclusions`, passed: one 75 Mbps gateway, QKD down and exhausted.

| Client | Mbps | Priority | Outcome |
|---|---|---|---|
| Government | 25 | 4 | Delivery accepted |
| Emergency Services | 30 | 5 | Delivery accepted |
| Critical Infrastructure | 20 | 3 | Delivery accepted |
| Military Command | 20 | 5 | Blocked: `QKD_KEY_UNAVAILABLE` |
| Commercial Services | 15 | 1 | Blocked: `CAPACITY_EXCEEDED` |

This shows constraints and distinct reasons. It is **not** an optimizer result: the order was given to the lab.

## 4. Baseline vs optimized plan
**`[NOT YET MEASURED]`.** No optimizer code was found on the checked branches at the time of this run.

| Indicator | Baseline | Optimized |
|---|---|---|
| Services restored | `[NYM]` | `[NYM]` |
| Priority points restored | `[NYM]` | `[NYM]` |
| Capacity used (Mbps) | `[NYM]` | `[NYM]` |
| SLA breaches | `[NYM]` | `[NYM]` |

Rules: fix the baseline before seeing results; same topology, incident, capacity and policy; report ties and failures; if the optimizer does not land, delete this section from the pitch.

## Disclaimers
QKD is emulated. Lab, topology, clients and messages are synthetic. No customer is confirmed. Programme budgets are not TAM. This report is not an accredited certification.
