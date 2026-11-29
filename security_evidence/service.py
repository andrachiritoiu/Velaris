"""Create, persist, retrieve, and export evidence-backed security reports."""

from __future__ import annotations

import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Any
from uuid import uuid4

from models.operations import RunStage, RunStatus
from models.topology import Topology
from orchestration.storage import StateStore
from orchestration.workflow import RunRecord
from space.provenance import data_provenance

from .exporters import PdfExportError, export_json, export_pdf
from .integrity import compute_digest, verify_digest, with_digest
from .models import (
    AlgorithmEvidence,
    CheckStatus,
    CryptographicConfiguration,
    OverallStatus,
    PerformanceMetrics,
    ReportMetadata,
    SecurityReport,
    SecurityReportList,
    SecurityReportSummary,
    ValidationCheck,
)

APPLICATION_VERSION = "0.1.0"
_PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ReportNotFound(LookupError):
    """No security report exists for the requested identifier."""


class ReportGenerationError(RuntimeError):
    """The report could not be built or persisted."""


def _git_commit() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=_PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = completed.stdout.strip()
    return value if completed.returncode == 0 and value else None


def _environment() -> dict[str, str | int | None]:
    values: dict[str, str | int | None] = {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "machine": platform.machine(),
        "processor": platform.processor() or None,
    }
    try:
        import cryptography

        values["cryptography_version"] = cryptography.__version__
    except Exception:  # noqa: BLE001
        values["cryptography_version"] = None
    try:
        import oqs

        values["liboqs_version"] = oqs.oqs_version()
        values["liboqs_python_version"] = oqs.oqs_python_version()
    except Exception:  # noqa: BLE001
        values["liboqs_version"] = None
        values["liboqs_python_version"] = None
    return values


def _overall_status(
    run_status: RunStatus,
    stage: RunStage,
    checks: list[Any],
) -> OverallStatus:
    if run_status is RunStatus.FAILED:
        return OverallStatus.FAIL
    if run_status is not RunStatus.COMPLETED or stage is not RunStage.REPORTED:
        return OverallStatus.PARTIAL
    statuses = {check.status for check in checks}
    if CheckStatus.FAIL in statuses:
        return OverallStatus.FAIL
    if statuses == {CheckStatus.PASS}:
        return OverallStatus.PASS
    if statuses <= {CheckStatus.BLOCKED, CheckStatus.NOT_IMPLEMENTED, CheckStatus.NOT_TESTED}:
        return OverallStatus.BLOCKED
    return OverallStatus.PARTIAL


def _blocked_evidence(reason: str) -> tuple[list[ValidationCheck], CryptographicConfiguration, PerformanceMetrics, list[str]]:
    """Produce honest BLOCKED results when the P4/P5/P6 runner cannot load."""
    now = datetime.now(timezone.utc)

    def check(check_id: str, title: str) -> ValidationCheck:
        return ValidationCheck(
            check_id=check_id,
            title=title,
            status=CheckStatus.BLOCKED,
            description="The validation could not execute because a runtime provider is unavailable.",
            expected="The local security provider executes the check.",
            observed="Not executed.",
            evidence_source="security_evidence.runner",
            executed_at=now,
            error=reason,
            context="No validation operation was performed.",
            details={"blocked_reason": reason},
        )

    checks = [
        check("endpoint_authentication", "Endpoint authentication"),
        check("payload_confidentiality", "Payload confidentiality"),
        check("message_integrity", "Message integrity"),
        check("replay_rejection", "Replay rejection"),
        check("cross_link_isolation", "Cross-link key isolation"),
        check("qkd_pqc_fallback", "QKD-to-PQC fallback"),
    ]
    configuration = CryptographicConfiguration(
        key_establishment=AlgorithmEvidence(
            algorithm="ML-KEM-768", provider="liboqs-python + native liboqs",
            used=False, evidence="not observed; validation runner unavailable",
        ),
        authentication=AlgorithmEvidence(
            algorithm="ML-DSA-65", provider="liboqs-python + native liboqs",
            used=False, evidence="not observed; validation runner unavailable",
        ),
        payload_encryption=AlgorithmEvidence(
            algorithm="AES-256-GCM", provider="PyCA cryptography",
            used=False, evidence="not observed; validation runner unavailable",
        ),
        key_derivation=AlgorithmEvidence(
            algorithm="HKDF-SHA256", provider="PyCA cryptography",
            used=False, evidence="not observed; validation runner unavailable",
        ),
        qkd_emulated=True,
    )
    return checks, configuration, PerformanceMetrics(), [
        "The security validation runner was unavailable; every check is BLOCKED, not PASS.",
        "This is simulation evidence, not production assurance or certification.",
    ]


class SecurityEvidenceService:
    """API-facing facade over the runner, SQLite persistence, and exporters."""

    def __init__(self, store: StateStore, simulation_mode: str = "p6") -> None:
        self.store = store
        self.simulation_mode = simulation_mode

    def _route_context(self, topology: Topology, plan: dict[str, Any] | None) -> tuple[str | None, str | None, str | None]:
        route = None
        if plan:
            allocations = plan.get("allocations") or []
            if allocations:
                route_id = allocations[0].get("route_id")
                route = next((item for item in topology.routes if item.id == route_id), None)
        if route is None and topology.routes:
            route = topology.routes[0]
        if route is None:
            return None, None, None
        return route.satellite_id, route.client_id, route.id

    def _benchmark_evidence(self) -> dict[str, Any] | None:
        """Attach the newest local benchmark summary when one exists.

        Only non-sensitive measured values are copied. The benchmark store is
        optional so a P1-only deployment keeps producing security reports.
        """
        try:
            from crypto_benchmark.evidence import summary_from_document

            documents = self.store.list_crypto_benchmarks(limit=1)
        except Exception:  # noqa: BLE001
            return None
        return summary_from_document(documents[0]) if documents else None

    def generate_for_run(
        self,
        simulation_id: str,
        *,
        stage_override: RunStage | None = None,
        status_override: RunStatus | None = None,
    ) -> SecurityReport:
        """Build one report for a persisted run.

        ``stage_override``/``status_override`` are used by the P6 report adapter
        because the workflow has not yet committed the terminal stage when the
        adapter returns. A report for a partial or failed run is still built;
        its overall status is PARTIAL/FAIL and its simulation context is explicit.
        """
        snapshot = self.store.get_run(simulation_id)
        if snapshot is None:
            raise ReportNotFound(simulation_id)
        raw_state = snapshot.state
        run = RunRecord.model_validate(raw_state)
        stage = stage_override or run.stage
        status = status_override or run.status
        topology_doc = self.store.get_topology(snapshot.topology_version)
        if topology_doc is None:
            raise ReportGenerationError("simulation topology is unavailable")
        topology = Topology.model_validate(topology_doc)
        plan = raw_state.get("plan") if isinstance(raw_state.get("plan"), dict) else None
        source, destination, link_id = self._route_context(topology, plan)

        started = time.perf_counter_ns()
        try:
            from .runner import SecurityValidationRunner

            result = SecurityValidationRunner().run()
        except Exception as exc:  # noqa: BLE001 - unavailable provider is evidence, not success
            checks, configuration, performance, limitations = _blocked_evidence(
                f"runner_import_or_start_failed:{type(exc).__name__}"
            )
        else:
            checks = result.checks
            configuration = result.cryptographic_configuration
            performance = result.performance
            limitations = result.limitations
        total_ms = round((time.perf_counter_ns() - started) / 1_000_000, 3)
        performance = performance.model_copy(update={"total_validation_ms": total_ms})
        overall = _overall_status(status, stage, checks)
        generated_at = datetime.now(timezone.utc)
        report_id = f"sec-{uuid4().hex}"
        report = SecurityReport(
            metadata=ReportMetadata(
                report_id=report_id,
                simulation_id=simulation_id,
                generated_at=generated_at,
                application_version=APPLICATION_VERSION,
                git_commit=_git_commit(),
                scenario_identifier=snapshot.topology_version,
                source_endpoint=source,
                destination_endpoint=destination,
                link_identifier=link_id,
                execution_environment=_environment(),
                simulation_mode=self.simulation_mode,
            ),
            cryptographic_configuration=configuration,
            validation_checks=checks,
            performance=performance,
            overall_status=overall,
            limitations=limitations
            + [
                "Validation checks execute in isolated local instances and do not alter the simulation run.",
                "A report generated before the simulation reaches reported/completed is explicitly PARTIAL.",
            ],
            benchmark_evidence=self._benchmark_evidence(),
            simulation_context={
                "stage": stage.value,
                "status": status.value,
                "topology_version": snapshot.topology_version,
                "mode": self.simulation_mode,
                "source_endpoint": source,
                "destination_endpoint": destination,
                "link_identifier": link_id,
                "plan_allocations": [
                    {
                        "client_id": item.get("client_id"),
                        "route_id": item.get("route_id"),
                        "key_source": item.get("key_source"),
                    }
                    for item in (plan or {}).get("allocations", [])
                    if isinstance(item, dict)
                ],
                "data_provenance": data_provenance(),
            },
        )
        report = with_digest(report)
        self.store.save_security_report(
            report.metadata.report_id,
            simulation_id,
            report.digest or "",
            report.model_dump(mode="json"),
            generated_at.isoformat(),
        )
        return report

    def get(self, report_id: str) -> SecurityReport:
        document = self.store.get_security_report(report_id)
        if document is None:
            raise ReportNotFound(report_id)
        return SecurityReport.model_validate(document)

    def list(self, simulation_id: str | None = None) -> SecurityReportList:
        if simulation_id is not None and self.store.get_run(simulation_id) is None:
            raise ReportNotFound(simulation_id)
        documents = self.store.list_security_reports(simulation_id)
        reports = [SecurityReport.model_validate(document) for document in documents]
        return SecurityReportList(
            reports=[
                SecurityReportSummary(
                    report_id=report.metadata.report_id,
                    simulation_id=report.metadata.simulation_id,
                    generated_at=report.metadata.generated_at,
                    overall_status=report.overall_status,
                    schema_version=report.schema_version,
                )
                for report in reports
            ]
        )

    def get_for_simulation(self, simulation_id: str) -> SecurityReport:
        documents = self.store.list_security_reports(simulation_id)
        if documents:
            return SecurityReport.model_validate(documents[-1])
        return self.generate_for_run(simulation_id)

    def export_json(self, report_id: str) -> bytes:
        return export_json(self.get(report_id))

    def export_pdf(self, report_id: str) -> bytes:
        try:
            return export_pdf(self.get(report_id))
        except PdfExportError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ReportGenerationError("PDF export failed") from exc

    @staticmethod
    def verify(report: SecurityReport) -> bool:
        return verify_digest(report)


__all__ = [
    "APPLICATION_VERSION",
    "ReportGenerationError",
    "ReportNotFound",
    "SecurityEvidenceService",
]
