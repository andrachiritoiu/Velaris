# Security Evidence Report

## Purpose

The Security Evidence Report turns the project's security checks into a machine-readable and human-readable assurance artifact. It is generated from actual local P4/P5/P6 operations, not from predefined success flags.

The report is a **laboratory evidence record**, not production certification. QKD remains emulated in software, and the SHA-256 digest is an integrity check rather than a digital signature.

## Architecture

```text
P6 report stage / report API
        |
        v
SecurityEvidenceService  (security_evidence/service.py)
   |-- SecurityValidationRunner  (runner.py)
   |       |-- P4 ML-KEM / ML-DSA handshake
   |       |-- P6 AES-256-GCM Traffic
   |       |-- P5 KeyManager + P4 fallback provider
   |       `-- measured perf_counter_ns durations
   |-- canonical digest  (integrity.py)
   |-- SQLite security_reports table  (orchestration/storage.py)
   `-- JSON and PDF exporters  (exporters.py)
        |
        v
GET /api/security/reports*  /api/simulations/{id}/security-report
        |
        v
P7 SecurityReport component
```

### Components

| Component | Responsibility |
| --- | --- |
| `security_evidence/models.py` | Versioned Pydantic report schema and status enums |
| `security_evidence/runner.py` | Executes the six evidence-producing checks against isolated real operations |
| `security_evidence/integrity.py` | Canonical JSON serialization and SHA-256 digest compute/verify |
| `security_evidence/exporters.py` | JSON and PDF projections of the same report model |
| `security_evidence/service.py` | Report generation, run metadata, persistence, retrieval |
| `security_evidence/api.py` | Read-only report/export API |
| `p7-dashboard/src/components/SecurityReport.jsx` | Report UI integrated after the simulation |

## Evidence collection workflow

1. A P6 simulation reaches the P8 report stage. `LabAdapters.report` calls `SecurityEvidenceService.generate_for_run` with the terminal stage/status overrides because the workflow has not yet committed `reported` when the adapter returns.
   - A failed `p6` stage also calls the service through `Workflow(on_failure=...)` after persisting the failed/unavailable state, so a FAIL/PARTIAL report is produced without a separate user request. An incomplete run can still be reported through the simulation-report endpoint.
2. The service loads the persisted run and topology from SQLite, derives source/destination/link metadata from the run plan, and runs the validation runner.
3. Each check performs an isolated real operation. It records PASS/FAIL/BLOCKED/NOT_IMPLEMENTED/NOT_TESTED/NOT_APPLICABLE plus sanitized observed values and measured duration.
4. The overall status is derived from the checks **and** simulation completion:
   - failed run → `FAIL`;
   - incomplete run → `PARTIAL`;
   - all checks PASS → `PASS`;
   - failed checks → `FAIL`;
   - blocked/unimplemented/untested checks → `BLOCKED` or `PARTIAL`.
5. The canonical report is hashed with SHA-256, persisted in the existing SQLite database, and returned.
6. The dashboard calls `GET /api/simulations/{simulation_id}/security-report`. If no report exists (for example a partial or failed run), the endpoint generates one from the persisted run; partial results are never converted to PASS.
7. JSON and PDF exports read the persisted report; both are projections of the same Pydantic model.

The validation checks run in isolated instances and do not mutate the active simulation's sessions or traffic. They are evidence of the implemented security operations, not a re-encryption of the simulation's exact wire traffic. P6's run-specific receiver evidence remains available under `/api/runs/{run_id}/evidence/{evidence_ref}`.

## Validation definitions

| Check ID | Actual operation | PASS requires |
| --- | --- | --- |
| `endpoint_authentication` | P4 ML-DSA-65 signed handshake with pinned `TrustStore` | Valid signature accepted; modified signature rejected; untrusted identity rejected |
| `payload_confidentiality` | P4 ML-KEM-768 shared secret and P6 AES-256-GCM | Intended receiver decrypts exact payload; unrelated key fails |
| `message_integrity` | P6 AES-256-GCM | Unmodified ciphertext accepted; altered ciphertext, invalid tag, and modified AAD rejected |
| `replay_rejection` | P6 `Receiver` replay window | First frame accepted; exact duplicate sequence rejected |
| `cross_link_isolation` | Two P4 authenticated sessions with different signed `link_id` values | Within-link keys match; cross-link keys differ; cross-link decryption fails |
| `qkd_pqc_fallback` | P5 `KeyManager` + P4 `EndpointRoutedPQCProvider` | Initial emulated QKD key; controlled exhaustion; authorized PQC fallback; new session; payload verified |

No check is marked PASS based on a configuration string. Algorithm usage in `cryptographic_configuration` is marked `used: true` only after the relevant operation has executed successfully.

## Status semantics

| Status | Meaning |
| --- | --- |
| `PASS` | The check executed and every expected observation held |
| `FAIL` | The check executed and an expected observation did not hold |
| `NOT_IMPLEMENTED` | The required mechanism does not exist |
| `NOT_TESTED` | The check was not executed |
| `BLOCKED` | A missing dependency/environment prevented execution |
| `NOT_APPLICABLE` | The check does not apply to the selected configuration |
| `PENDING` | UI-only pre-execution state; never persisted as a successful report |

The report-level status is derived; skipped, blocked, and unimplemented checks are never promoted to PASS.

## API

All routes are read-only except implicit generation when a simulation report is requested.

| Method/path | Result |
| --- | --- |
| `GET /api/security/reports` | List report summaries; optional `simulation_id` filter |
| `GET /api/security/reports/{report_id}` | Full report JSON |
| `GET /api/security/reports/{report_id}/export/json` | Report JSON attachment (digest included) |
| `GET /api/security/reports/{report_id}/export/pdf` | PDF download |
| `GET /api/simulations/{simulation_id}/security-report` | Latest report, or generate one from the persisted run |

Unknown reports/simulations return the existing typed `404 missing_resource` error. PDF renderer failure returns `502 integration_failed`. Generation is synchronous; there is no separate "in progress" endpoint. There is currently no API authentication; the demo is loopback-only and must not be exposed publicly.

## Report schema

Schema version `1` contains:

- `metadata`: report ID (`sec-<uuid>`), simulation ID (P1 run ID), UTC generation time, application version, git commit when available, scenario, source/destination/link, schema version, execution environment, simulation mode.
- `cryptographic_configuration`: algorithm, provider, `used`, and evidence text for ML-KEM-768, ML-DSA-65, AES-256-GCM, and HKDF-SHA256; plus `qkd_emulated`.
- `validation_checks`: the six checks, each with status, description, expected/observed behavior, evidence source, execution timestamp, duration, sanitized error, context, and non-secret details.
- `performance`: measured milliseconds for the operations actually executed; unavailable values are `null`.
- `overall_status`, `limitations`, `simulation_context`, `benchmark_evidence`, `schema_version`, and `digest`.

`benchmark_evidence` is optional and contains a non-sensitive summary of the newest saved classical-vs-PQC benchmark: benchmark ID, generation time, handshake medians and serialized bytes, iteration counts, and migration outcome. It never changes the security report's PASS/FAIL/PARTIAL status. See [the performance benchmark document](CRYPTOGRAPHIC_PERFORMANCE_BENCHMARK.md).

No private keys, raw QKD keys, shared secrets, session encryption keys, plaintext payloads, API credentials, or authentication tokens are included.

## Exports

### JSON

`export_json` serializes the persisted Pydantic report with sorted keys and indentation. It includes the digest. The digest itself is computed over canonical compact JSON with the `digest` field excluded.

### PDF

`fpdf2==2.9.0` renders the same report values into a professional PDF with identification, executive summary, cryptography, validation results, performance, limitations, and digest. When benchmark evidence is attached, a short performance-benchmark section is included. No static results template is used.

### Integrity verification

```python
from security_evidence.integrity import verify_digest

assert verify_digest(report)
assert verify_digest(json.loads(exported_json))
```

The digest detects accidental modification of the canonical report content. It does **not** prove authenticity, prevent deliberate modification, or replace ML-DSA signing. No report-signing identity/HSM workflow is currently provisioned, so the report is unsigned.

## Tests

```bash
.venv/Scripts/python.exe -m pytest tests/security_evidence -q
.venv/Scripts/python.exe -m pytest tests/backend/test_contracts.py -q
```

The new tests cover real check execution, duration capture, PASS/FAIL/PARTIAL mapping, JSON/PDF export, digest verification, persistence/retrieval, API retrieval, missing-report errors, and sensitive-field exclusion. The checks use real liboqs/P4, P5, and P6 operations; test doubles are not used to claim a PASS.

## Limitations

- QKD is emulated with a software PRNG; it is not physical quantum key distribution.
- Evidence checks are isolated local operations, not an attestation of the exact simulation session's network traffic.
- The report API has no authentication; keep it on loopback.
- The SHA-256 digest is not a signature or tamper-proof guarantee.
- The report is not a production security certification and does not establish operational satellite latency or availability.
- PDF support depends on the pinned `fpdf2` dependency.
- A run that is abandoned without a failing workflow stage and never reaches P8 requires the simulation-report endpoint to generate a PARTIAL report. A workflow stage failure triggers the failure callback automatically.
