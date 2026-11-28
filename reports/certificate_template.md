# Continuity Evidence Certificate (template)

> **Not an accredited certification.** Snapshot of one isolated, synthetic lab run. Unmeasured values stay `[NOT YET MEASURED]`. A filled lab example is in `certificate_lab_run.md`.

## A. Identity (from `GET /api/reports`)
| Field | Value | Field name |
|---|---|---|
| Run ID | `[NOT YET MEASURED]` | `run_id` |
| Topology version | `[NOT YET MEASURED]` | `topology_version` |
| Generated at | `[NOT YET MEASURED]` | `generated_at` |
| Code commit | `[NOT YET MEASURED]` | not in API |
| **Verdict for listed tests** | `[NOT YET MEASURED]` | derived (see `docs/api_reporting_contract.md`) |

## B. Incident
| Type | Target | Time |
|---|---|---|
| `satellite_loss` / `gateway_quarantined` / `qkd_unavailable` | `[NOT YET MEASURED]` | |

## C. Client outcomes (from plan and lab record)
| Client (fictitious) | ID | Priority | Mbps | Allowed sources | Outcome / reason | Key source | RTO objective / observed (s) | SLA met |
|---|---|---|---|---|---|---|---|---|
| Military Command | CL-MIL | 5 | 20 | QKD | `[NYM]` | | 300 / | |
| Government | CL-GOV | 4 | 25 | QKD, PQC | `[NYM]` | | 300 / | |
| Emergency Services | CL-EMS | 5 | 30 | QKD, PQC | `[NYM]` | | 300 / | |
| Critical Infrastructure | CL-CI | 3 | 20 | PQC, QKD | `[NYM]` | | 300 / | |
| Commercial Services | CL-COM | 1 | 15 | PQC, QKD | `[NYM]` | | 300 / | |

`[NYM]` = not yet measured.

## D. Tests (`results[]`)
| `test_name` | Expected | Observed | Verdict | `evidence_ref` |
|---|---|---|---|---|
| `[NOT YET MEASURED]` | | | | |

## E. Cryptography
Key establishment: `[NYM]` · Peer authentication: `[NYM]` · Derivation: `[NYM]` · Data cipher: `[NYM]`

## F. EU Space data
Galileo source, hash and retrieval time: `[NYM]` (`data/galileo/provenance.json`) · Navigation message authentication: none (OSNMA not implemented) · Decision affected: `[NYM]` · Real or simulated: `[NYM]`

## G. Shared dependencies
`[NYM]` (P2 risk findings)

## H. SOC response
Playbooks triggered: `[NYM]` (`soc_playbook.md`)

## I. Evidence index
| Ref | File | SHA-256 |
|---|---|---|
| | | |

## J. Cost estimate
`[NYM]` (`estimated_cost`) · Assumptions: `[NYM]`

## K. Limitations
- Synthetic topology and clients; results do not transfer to real networks.
- Excluding a gateway marked compromised does not show that compromises are detected.
- Tests cover the listed cases only.
- Run-specific: `[TO CONFIRM]`

## L. Disclaimers
Copy all five strings from `reports/disclaimers.json`.
