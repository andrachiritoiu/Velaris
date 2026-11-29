"""Evidence-backed security report integration tests.

These tests use real P4/P5/P6 operations. No fake validation outcome is used.
"""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from main import create_app
from models.operations import RunStage, RunState, RunStatus
from models.topology import Topology
from orchestration.storage import StateStore
from security_evidence.exporters import export_json, export_pdf
from security_evidence.integrity import verify_digest
from security_evidence.runner import SecurityValidationRunner
from security_evidence.service import SecurityEvidenceService

TOPOLOGY_FILE = Path(__file__).resolve().parents[2] / "data" / "topology_demo.p1.json"
CHECK_IDS = {
    "endpoint_authentication",
    "payload_confidentiality",
    "message_integrity",
    "replay_rejection",
    "cross_link_isolation",
    "qkd_pqc_fallback",
}


def _topology() -> Topology:
    return Topology.model_validate(json.loads(TOPOLOGY_FILE.read_text(encoding="utf-8")))


def _store_with_run(tmp_path: Path, stage: RunStage, status: RunStatus) -> tuple[StateStore, str]:
    topology = _topology()
    run = RunState(
        run_id="security-evidence-test-run",
        topology_version=topology.topology_version,
        stage=stage,
        status=status,
    )
    store = StateStore(tmp_path / "security-evidence.sqlite3")
    store.create_run(
        run.run_id,
        run.topology_version,
        topology.model_dump(mode="json"),
        run.model_dump(mode="json"),
    )
    return store, run.run_id


def test_runner_executes_all_checks_with_real_operations() -> None:
    result = SecurityValidationRunner().run()
    assert {check.check_id for check in result.checks} == CHECK_IDS
    assert all(check.status.value == "PASS" for check in result.checks), [
        (check.check_id, check.status, check.error) for check in result.checks
    ]
    assert result.cryptographic_configuration.key_establishment.used is True
    assert result.cryptographic_configuration.authentication.used is True
    assert result.cryptographic_configuration.payload_encryption.used is True
    assert result.cryptographic_configuration.key_derivation.used is True
    assert result.cryptographic_configuration.qkd_emulated is True
    assert result.performance.handshake_ms is not None
    assert result.performance.key_generation_ms is not None
    assert result.performance.key_encapsulation_ms is not None
    assert result.performance.key_decapsulation_ms is not None
    assert result.performance.signature_generation_ms is not None
    assert result.performance.signature_verification_ms is not None
    assert result.performance.key_derivation_ms is not None
    assert result.performance.payload_encryption_ms is not None
    assert result.performance.payload_decryption_ms is not None
    assert result.performance.qkd_to_pqc_recovery_ms is not None
    assert "QKD is emulated" in " ".join(result.limitations)


def test_successful_report_is_persisted_exported_and_digest_verified(tmp_path: Path) -> None:
    store, run_id = _store_with_run(tmp_path, RunStage.REPORTED, RunStatus.COMPLETED)
    service = SecurityEvidenceService(store, simulation_mode="p6")
    report = service.generate_for_run(run_id)

    assert report.overall_status.value == "PASS"
    assert len(report.validation_checks) == 6
    assert report.performance.total_validation_ms is not None
    assert report.digest and len(report.digest) == 64
    provenance = {item["source"]: item for item in report.simulation_context["data_provenance"]}
    assert provenance["Galileo"]["classification"] == "REAL_RECORDED"
    assert provenance["Galileo"]["used_in_assessment"] is True
    assert provenance["Copernicus"]["classification"] == "METADATA_ONLY"
    assert provenance["Copernicus"]["used_in_assessment"] is False
    assert verify_digest(report)
    assert service.get(report.metadata.report_id).metadata.report_id == report.metadata.report_id
    assert service.get_for_simulation(run_id).metadata.report_id == report.metadata.report_id
    assert [item.report_id for item in service.list(run_id).reports] == [report.metadata.report_id]

    exported = json.loads(export_json(report))
    assert exported["overall_status"] == "PASS"
    assert exported["digest"] == report.digest
    assert exported["validation_checks"] == json.loads(report.model_dump_json())["validation_checks"]
    assert verify_digest(exported)
    pdf = export_pdf(report)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000

    tampered = report.model_copy(deep=True)
    tampered.validation_checks[0].observed = "tampered evidence"
    assert verify_digest(tampered) is False


def test_failed_and_partial_simulations_are_not_reported_as_pass(tmp_path: Path) -> None:
    store, run_id = _store_with_run(tmp_path, RunStage.IMPORTED, RunStatus.FAILED)
    failed = SecurityEvidenceService(store, simulation_mode="p6").generate_for_run(run_id)
    assert failed.overall_status.value == "FAIL"
    assert failed.simulation_context["status"] == "failed"

    store2, run_id2 = _store_with_run(tmp_path / "partial", RunStage.IMPORTED, RunStatus.PENDING)
    partial = SecurityEvidenceService(store2, simulation_mode="p6").generate_for_run(run_id2)
    assert partial.overall_status.value == "PARTIAL"
    assert partial.simulation_context["stage"] == "imported"


def test_report_contains_no_sensitive_field_names_or_key_material(tmp_path: Path) -> None:
    store, run_id = _store_with_run(tmp_path, RunStage.REPORTED, RunStatus.COMPLETED)
    report = SecurityEvidenceService(store, simulation_mode="p6").generate_for_run(run_id)
    document = json.loads(export_json(report))

    forbidden_keys = {"key", "secret", "shared_secret", "session_key", "private_key", "handshake", "plaintext"}
    def keys(value: object) -> set[str]:
        if isinstance(value, dict):
            return set(value) | {item for child in value.values() for item in keys(child)}
        if isinstance(value, list):
            return {item for child in value for item in keys(child)}
        return set()
    assert not (forbidden_keys & keys(document))
    text = json.dumps(document)
    assert "BEGIN PRIVATE" not in text
    assert "BEGIN OPENSSH" not in text


def test_live_api_automatically_generates_and_exports_report() -> None:
    with TemporaryDirectory() as directory:
        app = create_app(Path(directory) / "api.sqlite3", lab_mode="p6")
        with TestClient(app) as client:
            demo = client.post("/api/lab/demo?incident_type=gateway_quarantined")
            assert demo.status_code == 201, demo.text
            run_id = demo.json()["run"]["run_id"]

            response = client.get(f"/api/simulations/{run_id}/security-report")
            assert response.status_code == 200, response.text
            report = response.json()
            assert report["overall_status"] == "PASS"
            assert {item["check_id"] for item in report["validation_checks"]} == CHECK_IDS

            listed = client.get("/api/security/reports", params={"simulation_id": run_id})
            assert listed.status_code == 200
            assert [item["report_id"] for item in listed.json()["reports"]] == [report["metadata"]["report_id"]]

            report_id = report["metadata"]["report_id"]
            json_export = client.get(f"/api/security/reports/{report_id}/export/json")
            assert json_export.status_code == 200
            assert json_export.headers["content-type"].startswith("application/json")
            assert verify_digest(json.loads(json_export.content))
            pdf_export = client.get(f"/api/security/reports/{report_id}/export/pdf")
            assert pdf_export.status_code == 200
            assert pdf_export.headers["content-type"].startswith("application/pdf")
            assert pdf_export.content.startswith(b"%PDF")

            assert client.get("/api/security/reports/missing-report").status_code == 404
            assert client.get("/api/security/reports/missing-report/export/json").status_code == 404
            assert client.get("/api/security/reports", params={"simulation_id": "missing-run"}).status_code == 404
            assert client.get("/api/simulations/missing-run/security-report").status_code == 404


def test_failed_workflow_stage_triggers_a_non_pass_report() -> None:
    topology = _topology().model_dump(mode="json")
    with TemporaryDirectory() as directory:
        app = create_app(Path(directory) / "failed.sqlite3", lab_mode="disabled")
        with TestClient(app) as client:
            imported = client.post("/api/topology/import", json={"topology": topology})
            assert imported.status_code == 201, imported.text
            run = imported.json()
            failed = client.post(
                "/api/security/scan",
                json={"run_id": run["run_id"], "topology_version": run["topology_version"]},
            )
            assert failed.status_code == 503, failed.text
            report = client.get(f"/api/simulations/{run['run_id']}/security-report")
            assert report.status_code == 200, report.text
            body = report.json()
            assert body["overall_status"] != "PASS"
            assert body["simulation_context"]["status"] == "unavailable"
            assert body["simulation_context"]["stage"] == "imported"
