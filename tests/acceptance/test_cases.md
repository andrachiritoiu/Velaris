# Acceptance Test Cases: C3-ORBIT

Owner: P8. Status at `master` `a6c6a34` plus P8 changes, independent re-run: **746 passed, 1 expected failure** (`reports/evidence/run-a6c6a34/`).

## Verdict rules
- **PASS** = the named automated tests passed, for the module scope shown. It does not mean the case works end to end through the API and dashboard.
- **PARTIAL** = part of the expected behaviour is shown. **NOT_RUN** = nothing to run yet.
- Evidence comes from test output or the observer. A mock is never recorded as PASS. Lab only.

## Mandatory tests

| ID | Expected | Team tests (evidence) | Status |
|---|---|---|---|
| `PLAINTEXT_RETEST` | Readable before; protected and received after | `test_plaintext_scan_then_protected_receiver_and_map` | PASS (lab) |
| `WRONG_KEY_OR_TAMPERED` | Rejected, nothing delivered | `test_invalid_frame_is_rejected_without_consuming_replay_state[wrong-key, ciphertext, tag, metadata]` | PASS (lab) |
| `REPLAY` | Duplicate rejected | `test_replay_concurrency_and_out_of_order_window_then_rekey` | PASS (lab) |
| `QKD_OFFLINE_POLICY` | PQC only if allowed; QKD-only blocked | `test_exhaustion_blocks_strict_client_and_qkd_return_rotates_flexible_client`, `test_qkd_only_policy_blocks_fallback` | PASS (modules) |
| `GATEWAY_COMPROMISED_EXCLUDED` | No allocation uses it | `test_satellite_loss_gateway_quarantine_and_shared_ground_domain`, graph `test_s2` | PASS (modules). Does not show detection of compromises |
| `QKD_RECOVERY_REEVALUATION` | Re-evaluated; new session; old frame rejected | `test_rekey_after_qkd_returns`, lab exhaustion/return test above | PASS (modules) |

## Additional tests

| ID | Expected | Team tests | Status |
|---|---|---|---|
| `PQC_SHARED_SECRET` | Authenticated ML-KEM-768; wrong peer rejected | `test_directional_keys_match`, `test_wrong_responder_rejected`, `test_pqc_pinned_identity_verification_fails_closed` | PASS (modules) |
| `DOWNGRADE_BLOCKED` | Refused | `test_algorithm_downgrade_rejected`, `test_response_algorithm_downgrade_rejected`, `test_downgrade_blocked_when_session_on_qkd` | PASS (modules) |
| `FALSE_REDUNDANCY_DETECTED` | Shared dependency reported | graph `test_s0`, `evidence/graph-scenarios.json` (CL-GOV: 3 routes, 1 effective) | PASS (graph) |
| `GALILEO_DECISION_EFFECT` | Real data changes eligibility | `test_real_data_verifies_both_sites_and_keeps_provenance`, `test_real_data_strict_threshold_degrades_lux_only`, `test_integration_degraded_s5` | **PARTIAL**: real data verifies both sites at threshold 4; a change appears only with a stricter threshold or a simulated what-if |

## P8 tests in this folder
`test_acceptance_contract.py` (format and evidence rules; mock or saved responses), `test_acceptance_lab.py` (lab demo scenario)
and `test_acceptance_receiver.py` (live integrated reports against the receiver journal; needs native liboqs).

```bash
python -m pytest tests/acceptance
```
Check live responses: `RESULTS_FILE=results.json REPORTS_FILE=reports.json python -m pytest tests/acceptance`

## Manual checks

| ID | Check | Status |
|---|---|---|
| M-01 | Key status exposes metadata only, through the API | PASS for the demo response (ID, source, status) |
| M-02 | Satellite loss changes capacity and routes | PASS through the API: recovery avoids the lost satellite |
| M-03 | Capacity, one route per client, policy, key budgets respected by the planner | Team tests passed |
| M-04 | Plan recalculated after QKD loss and delivery verified | PASS through the API (`qkd_unavailable`) |
| M-05 | Baseline and optimizer compared on equal terms | Done, planned allocations only (`reports/before_after.md`) |
| M-06 | All 8 steps in the UI, real data | NOT_RUN by P8 |
| M-07 | Live `/api/results` and `/api/reports` pass the P8 tests | PASS |
| M-08 | No secrets or payloads in logs, responses, screenshots | PARTIAL: responses carry synthetic previews of the test marker or ciphertext; logs and screenshots not reviewed |
| M-09 | Same configuration twice gives same verdicts | PASS (three incidents, two runs) |
| M-10 | Pitch and business case documented, numbers traceable | In progress |

## Open gaps
See `reports/report_verification.md`. The mandatory table above lists module tests; those tests were part of the full run.
