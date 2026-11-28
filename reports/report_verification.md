# P8 verification: report against receiver observations

Code: `master` `a6c6a34` · Independent run in a Linux sandbox, 28 Nov 2026 · Synthetic lab, QKD emulated, native liboqs.
Evidence: `evidence/run-a6c6a34/`. Results below include the P8 change to `make_report` described here.

## Verdict
| Question | Verdict |
|---|---|
| Does the generated report match what the receiver recorded? | **PASS**, 17 of 17 checks in each of the three incidents |
| Team and P8 tests | 746 passed, 0 failed, 1 expected failure (G1). Before the P8 change: 721 team tests passed |
| Is a report produced when no client can be recovered? | **FAIL** (G1) |
| Does the API itself reject a false report? | **FAIL** (G2). P8's tests detect it; the API does not |

## The 17 checks
One saved report equal to the generated one; results equal `GET /api/results`; evidence references equal the result references;
every reference can be fetched and is the SHA-256 of its content; verdict, delivery, outcome, route and hops agree between result,
proof and lab event journal; payload match agrees with the digests; no SLA claim without a time; every time has a passing recovery
check on the planned route, avoids the incident target, recomputes from the journal and has the right SLA value; report and
evidence survive a restart.

Verdicts and chosen routes were the same in two separate runs.

## Changed by P8
`orchestration/adapters/lab_planning.py`, `make_report`: new lines in `limitations`.
- What a restoration time measures, including operator waiting time.
- One line for every client without a time: verified delivery but no time, or not restored with the rejected routes.

Before this, a blank time could mean either "never interrupted" or "not restored". No schema change.

## Open findings
| ID | Severity | Finding | Suggested fix | Owner |
|---|---|---|---|---|
| G1 | High | With every backup unavailable the plan is empty, validation returns `409` and no report can be generated. This is the case the SOC playbook is for | Allow validation of an empty or failed recovery to reach reporting, with failures shown | P1 |
| G2 | Medium | A faulty report hook (0.001 s for every client, `sla_met: true`, no limitations) is accepted with `201` | Require a passing recovery observation per timed client, and the disclaimers | P1 |
| G3 | Medium | Restoration time ends at the validation step. With a 3 s pause the 2 s objective shows `Missed` | In the demo, validate right after execute; later, probe during execution | P6, P7 |
| G4 | Medium | The report does not cite the "before" (plaintext) proofs, and no `GET` returns findings | Add findings or their references to the report | P1 |
| G5 | Low | `data_cipher` and `key_source` in an observation come from the configured session, not the receiver verdict | Label as session metadata | P6 |
| G6 | Low | `data_cipher` is `aes_256_gcm` in `p6` mode and `AES-256-GCM` in civilian modes | Use one spelling | P1, P6 |
| G7 | Low | `estimated_cost` is empty: no pricing model | Only add one with agreed, labelled assumptions | P8 |

## Earlier findings (commit `183dbe4`)
Report, execution and validation are now wired; the optimizer answers; satellite loss is applied to the lab; reports and evidence
survive a restart. `CL-MIL` is covered by the larger topology, not by the one-click demo.

## Not claimed
Times are from an in-process fictional lab. The dashboard was not tested in a browser by P8. This is not a certification.

## Reproduce
```bash
python -m pytest
PYTHONPATH=.:backend python reports/evidence/run-a6c6a34/verify_report.py
PYTHONPATH=.:backend python reports/evidence/run-a6c6a34/probe_gaps.py
```
`probe_gaps.py` replaces the report hook only to test whether the API rejects a false report.
