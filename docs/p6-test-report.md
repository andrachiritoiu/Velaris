# C3-ORBIT P6 Test Report

**All 23 tests passed** on the Windows lab machine on 28 November 2026 at 15:14:52 UTC. Pytest completed in **0.40 seconds** and returned exit code **0**. The run used repository-root discovery without a test filter and collected 21 engine cases and 2 demo cases. [Full pytest output](../artifacts/p6-pytest-output.txt)

| Run detail | Value |
| --- | --- |
| Repository | `C:\stuff\cassini\fmi-space-project` |
| Branch and base commit | `bogdii` at `0a364db` |
| Runtime | Windows 11 x64, Python `3.14.3` |
| Test dependencies | pytest `9.2.0`, pluggy `1.7.0`, cryptography `50.0.2` |
| Results | 23 passed, 0 failed, 0 skipped |

The run used the P6 working tree before `bogdii` incorporated `master`. The test modules are now part of the combined branch. Use the explicit P6 test paths below to reproduce the scope of this earlier run. [Combined verification and P4 handoff](p4-p6-integration.md)

## Reproduce the full run

1. Open PowerShell at the root of the `bogdii` checkout. The repository is at `C:\stuff\cassini\fmi-space-project` on the lab machine.
2. Set up the virtual environment and run the two P6 test modules. The collection command lists the 23 cases covered by this report.

   ```powershell
   if (-not (Test-Path .\.venv\Scripts\python.exe)) {
       python -m venv .venv
   }
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt "pytest==9.2.0" "pluggy==1.7.0"
   $env:PYTEST_ADDOPTS = $null
   .\.venv\Scripts\python.exe -m pytest --collect-only -q tests/test_lab_engine.py tests/test_lab_demo.py
   .\.venv\Scripts\python.exe -m pytest -vv --color=no tests/test_lab_engine.py tests/test_lab_demo.py
   ```

3. To show the same protection and recovery behavior in a terminal and produce dashboard data, run the demo from the same directory.

   ```powershell
   .\.venv\Scripts\python.exe -m lab.demo --summary --output .\demo-run.json
   ```

Pytest reports whether the assertions pass. The demo runs a fresh scenario and prints configured routes, observations, receiver verdicts, and recovery outcomes. Its JSON contains the same run shown in the terminal.

## What the engine tests verify

The test IDs below come from `tests/test_lab_engine.py`. Every listed case passed. [Engine test source](../tests/test_lab_engine.py)

### Frame protection and freshness

| Test ID | What passing verifies | How to use it |
| --- | --- | --- |
| `test_plaintext_scan_then_protected_receiver_and_map` | The scanner reports no traffic, a visible plaintext canary, and no canary in the protected sample. The recipient accepts the original data from the protected frame, and the hop records agree on the path and wire digest. | Drive the Security Scanner's before and after views and check the displayed AES-256-GCM and emulated QKD metadata. |
| `test_invalid_frame_is_rejected_without_consuming_replay_state[wrong-key]` | A frame produced under a different AES key is rejected. The valid frame with the same sequence is still accepted. | Check that a mismatched session key cannot produce a delivery event. |
| `test_invalid_frame_is_rejected_without_consuming_replay_state[ciphertext]` | An altered ciphertext is rejected and the valid original still arrives. | Verify that corrupted payload bytes do not reach the application. |
| `test_invalid_frame_is_rejected_without_consuming_replay_state[tag]` | An altered authentication tag causes rejection without consuming the valid frame's sequence. | Verify the receiver's integrity verdict for a bad tag. |
| `test_invalid_frame_is_rejected_without_consuming_replay_state[metadata]` | A changed authenticated probe ID causes rejection, even when the frame body is unchanged. | Verify that delivery evidence is bound to the original probe metadata. |
| `test_invalid_frame_is_rejected_without_consuming_replay_state[oversize]` | The receiver rejects a frame beyond the lab's size limit and continues accepting valid traffic. | Check frame size enforcement and receiver continuity. |
| `test_invalid_frame_is_rejected_without_consuming_replay_state[sequence]` | The receiver rejects a negative sequence without affecting a valid delivery. | Check malformed sequence handling. |
| `test_replay_concurrency_and_out_of_order_window_then_rekey` | The receiver accepts an in-window out-of-order frame once, rejects a concurrent duplicate and a frame outside the 64-position replay window, and rejects traffic from the retired session after rekey. | Validate freshness handling during retries, delayed delivery, and session rotation. |

### Failures and recovery

| Test ID | What passing verifies | How to use it |
| --- | --- | --- |
| `test_satellite_loss_gateway_quarantine_and_shared_ground_domain` | Satellite loss invalidates a stale plan. Gateway quarantine and loss of the shared ground domain block impacted routes. A path through an independent gateway delivers a protected probe. | Show the topology impact, identify backups with shared dependencies, and confirm independent recovery. |
| `test_combined_fault_requires_new_delivery_for_each_recovery_claim` | After satellite loss, gateway quarantine, and QKD exhaustion, the eligible client receives a fresh matching payload in a new PQC session over the expected path. The QKD-only client remains blocked. | Use this as the acceptance case for the recovery timeline and the recovered-client indicator. |
| `test_75_mbps_capacity_fixture_separates_policy_and_capacity_exclusions` | A preset allocation fills the modeled 75 Mbps gateway. Government, emergency, and critical clients receive probes. The military client has no usable QKD key, and the commercial client cannot fit within the remaining capacity. | Verify that the dashboard shows distinct reasons for blocked clients. |

### Key lifecycle and peer authentication

| Test ID | What passing verifies | How to use it |
| --- | --- | --- |
| `test_qkd_link_down_stock_and_policy[True]` | A client that permits cached QKD continues using its existing session when the link goes down. The link and remaining key count are reported separately. | Check that the Quantum panel can show a down link with usable cached keys. |
| `test_qkd_link_down_stock_and_policy[False]` | A client that forbids cached QKD switches to PQC while a different client may still use cached QKD. Provisioning new QKD keys while the link is down is rejected. | Check that fallback reflects each client's policy. |
| `test_qkd_expiry_retires_session_and_prunes_remaining_stock` | Advancing the test clock to expiry removes cached stock and retires the session. Its prepared frame is rejected. | Exercise the expiry transition without waiting on wall-clock time. |
| `test_qkd_only_rekey_failure_preserves_the_current_valid_session` | A rekey request with an empty pool is blocked, and the still-valid QKD-only session continues delivering. | Verify service continuity after a failed rotation request. |
| `test_exhaustion_blocks_strict_client_and_qkd_return_rotates_flexible_client` | A QKD-only client stays blocked after exhaustion. A flexible client delivers using ML-KEM-768 with ML-DSA-65 authentication, then moves to a new QKD session after QKD returns and stock is replenished. Its old frame is rejected. | Demonstrate authorized fallback, QKD return, and another verified delivery after rotation. |
| `test_pqc_pinned_identity_verification_fails_closed` | A mismatched pinned identity prevents the PQC session from activating. | Verify that peer authentication failure is surfaced before sending traffic. |
| `test_peer_revocation_retires_live_session_and_prevents_fallback` | Revocation retires an active PQC session and prevents activation over an alternative path to the same revoked peer. | Verify that rerouting preserves the trust decision. |
| `test_unavailable_pqc_fails_closed` | An intentionally unavailable crypto backend produces `CRYPTO_UNAVAILABLE`. | Exercise the integration error state for missing PQC support. |

### Planning and concurrency

| Test ID | What passing verifies | How to use it |
| --- | --- | --- |
| `test_parallel_execution_competes_for_one_key_and_retries_are_idempotent` | The final QKD key goes to one of two competing executions. Repeating the original plan returns its prior result. Reusing the same execution ID with different content is rejected. | Check backend retries and concurrent requests against shared key inventory. |
| `test_reject_wrong_component_kind_and_duplicate_client_allocations` | The engine rejects gateway quarantine addressed to a satellite and rejects a plan that selects two routes for one client. | Validate backend inputs before submitting incidents or allocations. |

## What the demo tests verify

Both cases come from `tests/test_lab_demo.py`. [Demo test source](../tests/test_lab_demo.py)

| Test ID | What passing verifies | How to use it |
| --- | --- | --- |
| `test_demo_exports_real_scanner_recovery_and_receiver_results` | JSON includes all four stages, wire previews, altered-frame and replay rejection, the blocked client, and the PQC recovery confirmed by the matching receiver verdict and hop events. | Use the JSON as the backend and frontend integration fixture. |
| `test_cli_prints_machine_paths_and_exports_the_same_run` | The terminal summary shows configured and observed paths, and its run ID matches the exported JSON. | Rehearse the demo and give the dashboard the corresponding data for the same run. |

## Use the results in integration and reporting

- **P1 backend.** Run the full suite before changing route execution, incident handling, or key allocation. Preserve the distinct result codes such as `STALE_PLAN`, `PEER_AUTHENTICATION_FAILED`, `QKD_KEY_UNAVAILABLE`, and `CAPACITY_EXCEEDED` in API responses.
- **P7 dashboard.** Read `topology` and `crypto_map` for route and key state, the stage scans for the before-and-after comparison, and `events` for the timeline. Join hop observations and receiver verdicts on `delivery_id`. Use `recovered_deliveries` for the verified recovery count. [Dashboard integration guide](p6-lab.md#connect-the-dashboard)
- **P8 reporting.** Attach the pytest transcript as regression evidence and cite the scenario JSON for observed demo outcomes. The pytest duration measures suite execution. Demo recovery time measures elapsed time inside the lab from quarantine to accepted delivery. The 75 Mbps case checks allocations against a modeled bottleneck.
