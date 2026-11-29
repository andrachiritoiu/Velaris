"""P1 FastAPI entry point for the fictional Velaris lab."""

from collections.abc import AsyncIterator
from contextlib import ExitStack, asynccontextmanager
from dataclasses import fields, replace
import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from api.contracts import (
    ErrorDetail, ErrorResponse, FindingsResponse, HealthCheck, ImportTopologyRequest,
    IncidentRequest, KeysStatusResponse, ProtectResponse, RecoveryExecuteRequest,
    ReportsResponse, ResultsResponse, TopologyRisksResponse,
)
from api.space import space_router
from models.operations import (
    Finding, Incident, IncidentType, RecoveryPlan, RecoveryReceipt, Report, RunReference, RunState, TestResult,
)
from models.response_brief import ResponseBrief
from models.topology import ContractModel, Identifier, KeyProvider, KeySource, Topology
from orchestration.integrations import Integrations
from orchestration.response_brief import build_response_brief
from orchestration.storage import StateStore
from orchestration.workflow import Workflow, WorkflowError
from security_evidence.api import create_security_evidence_router
from security_evidence.service import SecurityEvidenceService


WORKFLOW_ERRORS = {
    "missing_resource": 404,
    "conflict": 409,
    "dependency_unavailable": 503,
    "integration_failed": 502,
}

class LabDemoResponse(ContractModel):
    run: RunState
    topology: Topology
    findings: list[Finding]
    incident: Incident
    plan: RecoveryPlan
    receipt: RecoveryReceipt
    results: list[TestResult]
    report: Report
    events: list[dict[str, Any]]
    scan_evidence: dict[str, str]
    crypto_map: dict[str, Any]
    key_providers: list[KeyProvider]


router = APIRouter(
    prefix="/api",
    responses={
        404: {"model": ErrorResponse, "description": "Resource missing"},
        409: {"model": ErrorResponse, "description": "Version, state, or resource conflict"},
        422: {"model": ErrorResponse, "description": "Invalid request"},
        502: {"model": ErrorResponse, "description": "Integration failed or returned invalid data"},
        503: {"model": ErrorResponse, "description": "Integration unavailable"},
    },
)


def _env(name: str, default: str) -> str:
    """Read VELARIS_* settings; the previous ORBITALSHIELD_* names still work as a fallback."""
    return os.environ.get(name) or os.environ.get(name.replace("VELARIS_", "ORBITALSHIELD_", 1), default)


@router.get("/topology", response_model=Topology, operation_id="getTopology", tags=["topology"])
async def get_topology(request: Request, topology_version: Identifier | None = None) -> Topology:
    return request.app.state.workflow.topology(topology_version)


@router.post(
    "/topology/import", response_model=RunState, status_code=201,
    operation_id="importTopology", tags=["topology"],
)
async def import_topology(request: Request, body: ImportTopologyRequest) -> RunState:
    return request.app.state.workflow.import_topology(body.topology)


@router.get("/runs/{run_id}", response_model=RunState, operation_id="getRun", tags=["workflow"])
async def get_run(request: Request, run_id: Identifier) -> RunState:
    return request.app.state.workflow.state(run_id)


@router.get("/runs/{run_id}/evidence/{evidence_ref}", operation_id="getLabEvidence", tags=["results"])
async def get_lab_evidence(request: Request, run_id: Identifier, evidence_ref: Identifier) -> dict[str, Any]:
    workflow = request.app.state.workflow
    workflow.state(run_id)
    evidence = workflow.store.get_evidence(run_id, evidence_ref)
    if evidence is None:
        raise WorkflowError("missing_resource", "Lab evidence not found for this run")
    return evidence


@router.post("/runs/{run_id}/response-brief", response_model=ResponseBrief, operation_id="generateResponseBrief", tags=["reports"])
async def generate_response_brief(request: Request, run_id: Identifier, use_model: bool = False) -> ResponseBrief:
    return await build_response_brief(request.app.state.workflow, run_id, use_model=use_model)


@router.post("/lab/demo", response_model=LabDemoResponse, status_code=201, operation_id="runLabDemo", tags=["lab"])
async def run_lab_demo(
    request: Request, incident_type: IncidentType = IncidentType.GATEWAY_QUARANTINED,
) -> LabDemoResponse:
    lab = request.app.state.lab
    if lab is None:
        raise WorkflowError("dependency_unavailable", "The fictional lab integration is unavailable")
    return LabDemoResponse.model_validate(await lab.demo(request.app.state.workflow, incident_type))


@router.get(
    "/topology/risks", response_model=TopologyRisksResponse, operation_id="getTopologyRisks", tags=["topology"],
)
async def get_topology_risks(request: Request, topology_version: Identifier | None = None) -> TopologyRisksResponse:
    return TopologyRisksResponse(findings=await request.app.state.workflow.topology_risks(topology_version))


@router.post("/security/scan", response_model=FindingsResponse, operation_id="scanSecurity", tags=["security"])
async def scan_security(request: Request, body: RunReference) -> FindingsResponse:
    return FindingsResponse(findings=await request.app.state.workflow.scan(body))


@router.post("/security/protect", response_model=ProtectResponse, operation_id="protectSecurity", tags=["security"])
async def protect_security(request: Request, body: RunReference) -> ProtectResponse:
    status = await request.app.state.workflow.protect(body)
    return ProtectResponse(**body.model_dump(), status=status)


@router.post("/security/retest", response_model=ResultsResponse, operation_id="retestSecurity", tags=["security"])
async def retest_security(request: Request, body: RunReference) -> ResultsResponse:
    return ResultsResponse(results=await request.app.state.workflow.retest(body))


@router.get("/keys/status", response_model=KeysStatusResponse, operation_id="getKeyStatus", tags=["keys"])
async def get_key_status(request: Request, run_id: Identifier | None = None) -> KeysStatusResponse:
    workflow = request.app.state.workflow
    lab = request.app.state.lab
    if run_id is not None and lab is not None:
        state = workflow.state(run_id)
        providers = lab.run_key_status(state)
    else:
        providers = await workflow.key_status()
    return KeysStatusResponse(providers=providers)


@router.post(
    "/incidents", response_model=Incident, status_code=201,
    operation_id="createIncident", tags=["incidents"],
)
async def create_incident(request: Request, body: IncidentRequest) -> Incident:
    return await request.app.state.workflow.declare_incident(body, body.type, body.target_id)


@router.post("/recovery/optimize", response_model=RecoveryPlan, operation_id="optimizeRecovery", tags=["recovery"])
async def optimize_recovery(request: Request, body: RunReference) -> RecoveryPlan:
    return await request.app.state.workflow.optimize(body)


@router.post(
    "/recovery/execute", response_model=RecoveryReceipt, status_code=202,
    operation_id="executeRecovery", tags=["recovery"],
)
async def execute_recovery(request: Request, body: RecoveryExecuteRequest) -> RecoveryReceipt:
    return await request.app.state.workflow.execute(body, body.plan_id, body.plan_version)


@router.post(
    "/recovery/validate", response_model=ResultsResponse,
    operation_id="validateRecovery", tags=["recovery"],
)
async def validate_recovery(request: Request, body: RunReference) -> ResultsResponse:
    return ResultsResponse(results=await request.app.state.workflow.validate(body))


@router.get("/results", response_model=ResultsResponse, operation_id="getResults", tags=["results"])
async def get_results(request: Request, run_id: Identifier | None = None) -> ResultsResponse:
    return ResultsResponse(results=request.app.state.workflow.results(run_id))


@router.post(
    "/reports/generate", response_model=Report, status_code=201,
    operation_id="generateReport", tags=["reports"],
)
async def generate_report(request: Request, body: RunReference) -> Report:
    return await request.app.state.workflow.report(body)


@router.get("/reports", response_model=ReportsResponse, operation_id="getReports", tags=["reports"])
async def get_reports(request: Request, run_id: Identifier | None = None) -> ReportsResponse:
    return ReportsResponse(reports=request.app.state.workflow.reports(run_id))


def create_app(
    database_path: Path | None = None,
    *,
    integrations: Integrations | None = None,
    lab_mode: str = "disabled",
    enable_qkd: bool = True,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        path = database_path
        if path is None:
            path = Path(_env("VELARIS_DB", ".velaris/backend.sqlite3"))
        store = StateStore(path)
        evidence = SecurityEvidenceService(store, simulation_mode=lab_mode)
        application.state.security_evidence = evidence
        try:
            from crypto_benchmark.service import BenchmarkService

            benchmark_service = BenchmarkService(store)
        except Exception:  # noqa: BLE001 - P1-only images do not ship crypto providers
            benchmark_service = None
        application.state.crypto_benchmark = benchmark_service
        with ExitStack() as resources:
            lab = None
            if lab_mode == "p6":
                from orchestration.adapters.p6_workflow import LabAdapters

                lab = LabAdapters(store, security_evidence=evidence)
                resources.callback(lab.close)
                services = lab.integrations()
                if integrations is not None:
                    overrides = {field.name: value for field in fields(Integrations)
                                 if (value := getattr(integrations, field.name)) is not None}
                    services = replace(services, **overrides)
            elif integrations is not None:
                services = integrations
            elif lab_mode != "disabled":
                from orchestration.adapters.demo import build_demo_integrations

                services = build_demo_integrations(KeySource(lab_mode))
            else:
                services = Integrations()
            if enable_qkd:
                from orchestration.adapters.key_manager import build_qkd_services

                qkd = build_qkd_services(resources)
                application.state.qkd_manager = qkd.manager
                if lab is None:
                    services = qkd.attach(services)
            application.state.lab = lab
            application.state.workflow = Workflow(
                store,
                services,
                on_failure=(
                    (lambda run_id: evidence.generate_for_run(run_id))
                    if lab_mode == "p6"
                    else None
                ),
            )
            yield

    application = FastAPI(title="Velaris", version="0.1.0", lifespan=lifespan)

    @application.get("/health", response_model=HealthCheck, operation_id="getHealth", tags=["system"])
    async def health() -> HealthCheck:
        return HealthCheck()

    @application.exception_handler(WorkflowError)
    async def workflow_error(_request: Request, error: WorkflowError) -> JSONResponse:
        body = ErrorResponse(error=ErrorDetail(code=error.code, message=str(error)))
        return JSONResponse(body.model_dump(mode="json"), status_code=WORKFLOW_ERRORS[error.code])

    @application.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _error: RequestValidationError) -> JSONResponse:
        body = ErrorResponse(error=ErrorDetail(
            code="validation_error", message="Request does not match the API contract",
        ))
        return JSONResponse(body.model_dump(mode="json"), status_code=422)

    application.include_router(router)
    application.include_router(space_router)
    if enable_qkd:
        from security.qkd_api import create_qkd_router

        async def get_qkd_manager(request: Request):
            return request.app.state.qkd_manager

        qkd_router = create_qkd_router(get_qkd_manager)
        if qkd_router.prefix != "/api/keys/qkd":
            raise RuntimeError("Use the P5 router from current master with the /api/keys/qkd prefix")
        application.include_router(qkd_router)
    application.include_router(
        create_security_evidence_router(lambda request: request.app.state.security_evidence)
    )

    from crypto_benchmark.api import create_crypto_benchmark_router

    def get_benchmark_service(request: Request):
        service = getattr(request.app.state, "crypto_benchmark", None)
        if service is None:
            raise WorkflowError(
                "dependency_unavailable",
                "The cryptographic benchmark provider is unavailable",
            )
        return service

    application.include_router(create_crypto_benchmark_router(get_benchmark_service))
    return application


app = create_app(lab_mode=_env("VELARIS_LAB_MODE", "p6"))
