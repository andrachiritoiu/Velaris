# Reporting API: P8 notes on P1's contract

**Source of truth:** `api/openapi.json`, `api/contracts.py`, `models/operations.py` (P1). This page adds P8's conventions and lists gaps. Checked against `master` commit `65599ef`.

## Endpoints

| Method and path | Parameter / body | Success |
|---|---|---|
| `GET /api/results` | optional `run_id` | `{"results": [TestResult]}` |
| `POST /api/reports/generate` | `{"run_id", "topology_version"}` | `201 Report` |
| `GET /api/reports` | optional `run_id` | `{"reports": [Report]}` |
| `GET /api/runs/{run_id}/evidence/{evidence_ref}` | run ID and evidence reference | observer metadata |

An empty list means nothing was saved. An unknown `run_id` returns `404 missing_resource`.

## TestResult
`run_id`, `topology_version`, `test_name`, `expected`, `observed`, `verdict` (`pass|fail|unknown|skipped`), `started_at`, `completed_at`, `evidence_ref`.
`pass` requires expected, observed, completion time and evidence reference.

## Report
`run_id`, `topology_version`, `generated_at`, `results[]`, `restorations[]` (`client_id`, `rto_seconds` = objective, `observed_restore_seconds`, `sla_met`), `estimated_cost` (`amount`, `currency`) or null, `evidence_refs[]`, `limitations[]`.

## Behaviour that matters for P8
- A report can be generated only in stage `validated`.
- If any retest or validation result is not `pass`, the workflow does not advance. The observations stay visible in `GET /api/results`. A run with a failed check therefore has results but no report.
- On generation P1 requires `report.results` to equal the saved results, every `evidence_refs` entry to come from them, known client IDs, and evidence for any observed restore time.

## P8 conventions (checked by `tests/acceptance/`)

| Convention | Rule |
|---|---|
| `test_name` | Use the IDs in `tests/acceptance/test_cases.md` |
| Expected block | A correct refusal is a pass: `expected` and `observed` both `"QKD_KEY_UNAVAILABLE"` |
| `pass` | `observed` equals `expected` (P1 enforces this for booleans only) |
| Disclaimers | All strings in `reports/disclaimers.json` appear in `limitations` |
| `sla_met` | Null without an observed time; otherwise `observed <= rto_seconds` |
| Evidence | Every passing result's `evidence_ref` is listed in `evidence_refs` |
| Mock data | Verdict `unknown`, observed null, and a `MOCK` line in `limitations` |

## Gaps (the certificate fills them from other evidence)

| Not in the contract | Handling for the MVP |
|---|---|
| Baseline vs optimized strategy | `reports/before_after.md` |
| Per-client outcome, key source, block reason | Certificate, from plan and lab record |
| Overall verdict | Derived: any `fail` = FAIL; any `unknown` or `skipped` = PARTIAL; else PASS for the listed tests only |
| Cryptography used, EU Space data provenance, SOC actions | Certificate sections |

## Live lab reporting

The default app runs the P6 simulation through P1's workflow. `POST /api/lab/demo` returns the completed run, plan, report, and observer results. Fetch the saved results and reports by `run_id`, and follow each evidence reference for the independent hop and receiver checks. P6 uses the P8 disclaimer file in generated reports. The reporting hook remains the P8 integration boundary. [Run the integrated lab](p6-backend-integration.md)

In `limitations`, the report also states what a restoration time measures and has one line starting `Client <id>:` for every
client without a time. A blank time is not success. P8's rules (`tests/acceptance/`) need, for each timed client, a passing
`recovery:<route_id>` observation, and all disclaimers.
