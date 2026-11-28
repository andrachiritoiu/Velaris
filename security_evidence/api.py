"""Read-only security evidence report API."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Request, Response

from models.topology import Identifier
from orchestration.workflow import WorkflowError

from .exporters import PdfExportError
from .models import SecurityReport, SecurityReportList
from .service import ReportGenerationError, ReportNotFound, SecurityEvidenceService

ServiceResolver = Callable[[Request], SecurityEvidenceService]


def create_security_evidence_router(get_service: ServiceResolver) -> APIRouter:
    """Build the report API; all data comes from the persisted report service."""
    router = APIRouter(prefix="/api", tags=["security-evidence"])

    def service(request: Request) -> SecurityEvidenceService:
        return get_service(request)

    @router.get(
        "/security/reports",
        response_model=SecurityReportList,
        operation_id="listSecurityReports",
    )
    def list_security_reports(
        request: Request, simulation_id: Identifier | None = None
    ) -> SecurityReportList:
        try:
            return service(request).list(simulation_id)
        except ReportNotFound:
            raise WorkflowError("missing_resource", "Simulation not found") from None

    @router.get(
        "/security/reports/{report_id}",
        response_model=SecurityReport,
        operation_id="getSecurityReport",
    )
    def get_security_report(request: Request, report_id: Identifier) -> SecurityReport:
        try:
            return service(request).get(report_id)
        except ReportNotFound:
            raise WorkflowError("missing_resource", "Security report not found") from None

    @router.get(
        "/security/reports/{report_id}/export/json",
        operation_id="exportSecurityReportJson",
        response_class=Response,
    )
    def export_security_report_json(request: Request, report_id: Identifier) -> Response:
        try:
            content = service(request).export_json(report_id)
        except ReportNotFound:
            raise WorkflowError("missing_resource", "Security report not found") from None
        except ReportGenerationError:
            raise WorkflowError("integration_failed", "Security report JSON export failed") from None
        return Response(
            content=content,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{report_id}.json"',
                "Cache-Control": "no-store",
            },
        )

    @router.get(
        "/security/reports/{report_id}/export/pdf",
        operation_id="exportSecurityReportPdf",
        response_class=Response,
    )
    def export_security_report_pdf(request: Request, report_id: Identifier) -> Response:
        try:
            content = service(request).export_pdf(report_id)
        except ReportNotFound:
            raise WorkflowError("missing_resource", "Security report not found") from None
        except (PdfExportError, ReportGenerationError):
            raise WorkflowError("integration_failed", "Security report PDF export failed") from None
        return Response(
            content=content,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{report_id}.pdf"',
                "Cache-Control": "no-store",
            },
        )

    @router.get(
        "/simulations/{simulation_id}/security-report",
        response_model=SecurityReport,
        operation_id="getSimulationSecurityReport",
    )
    def get_simulation_security_report(
        request: Request, simulation_id: Identifier
    ) -> SecurityReport:
        try:
            return service(request).get_for_simulation(simulation_id)
        except ReportNotFound:
            raise WorkflowError("missing_resource", "Simulation not found") from None
        except ReportGenerationError:
            raise WorkflowError("integration_failed", "Security report generation failed") from None

    return router


__all__ = ["create_security_evidence_router"]
