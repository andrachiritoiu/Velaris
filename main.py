"""P1 FastAPI entry point for the fictional OrbitalShield lab."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import os
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from api.contracts import (
    ErrorCode,
    ErrorDetail,
    ErrorResponse,
    FindingsResponse,
    HealthCheck,
    ImportTopologyRequest,
    IncidentRequest,
    KeysStatusResponse,
    ProtectResponse,
    RecoveryExecuteRequest,
    ReportsResponse,
    ResultsResponse,
)
from models.operations import Incident, RecoveryPlan, RecoveryReceipt, RunReference, RunStage, RunState, RunStatus
from models.topology import Identifier, Topology
from orchestration.storage import StateConflict, StateStore


class ContractError(Exception):
    def __init__(self, status_code: int, code: ErrorCode, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.body = ErrorResponse(error=ErrorDetail(code=code, message=message))


def _unavailable(module: str) -> ContractError:
    return ContractError(503, "dependency_unavailable", f"{module} integration is unavailable")


def _require_run(request: Request, run_id: str, topology_version: str | None = None) -> None:
    run = request.app.state.store.get_run(run_id)
    if run is None:
        raise ContractError(404, "missing_resource", "Run not found")
    if topology_version is not None and run.topology_version != topology_version:
        raise ContractError(409, "conflict", "Topology version does not match the run")


router = APIRouter(
    prefix="/api",
    responses={
        404: {"model": ErrorResponse, "description": "Resource missing"},
        409: {"model": ErrorResponse, "description": "Version, state, or resource conflict"},
        422: {"model": ErrorResponse, "description": "Invalid request"},
        503: {"model": ErrorResponse, "description": "Integration unavailable"},
    },
)


@router.get("/topology", response_model=Topology, operation_id="getTopology", tags=["topology"])
async def get_topology(request: Request, topology_version: Identifier | None = None) -> Topology:
    store = request.app.state.store
    if topology_version is None:
        document = store.get_latest_topology()
    else:
        document = store.get_topology(topology_version)
    if document is None:
        raise ContractError(404, "missing_resource", "Topology not found")
    return Topology.model_validate(document)


@router.post(
    "/topology/import", response_model=RunState, status_code=201,
    operation_id="importTopology", tags=["topology"],
)
async def import_topology(request: Request, body: ImportTopologyRequest) -> RunState:
    run = RunState(
        run_id=str(uuid4()),
        topology_version=body.topology.topology_version,
        stage=RunStage.IMPORTED,
        status=RunStatus.PENDING,
    )
    try:
        request.app.state.store.create_run(
            run.run_id, run.topology_version, body.topology.model_dump(mode="json"), run.model_dump(mode="json")
        )
    except StateConflict as error:
        raise ContractError(409, "conflict", str(error)) from error
    return run


@router.get("/topology/risks", response_model=FindingsResponse, operation_id="getTopologyRisks", tags=["topology"])
async def get_topology_risks() -> FindingsResponse:
    raise _unavailable("Graph risk analysis")


@router.post("/security/scan", response_model=FindingsResponse, operation_id="scanSecurity", tags=["security"])
async def scan_security(request: Request, body: RunReference) -> FindingsResponse:
    _require_run(request, body.run_id, body.topology_version)
    raise _unavailable("Security scanner")


@router.post("/security/protect", response_model=ProtectResponse, operation_id="protectSecurity", tags=["security"])
async def protect_security(request: Request, body: RunReference) -> ProtectResponse:
    _require_run(request, body.run_id, body.topology_version)
    raise _unavailable("Lab protection")


@router.post("/security/retest", response_model=ResultsResponse, operation_id="retestSecurity", tags=["security"])
async def retest_security(request: Request, body: RunReference) -> ResultsResponse:
    _require_run(request, body.run_id, body.topology_version)
    raise _unavailable("Lab observer")


@router.get("/keys/status", response_model=KeysStatusResponse, operation_id="getKeyStatus", tags=["keys"])
async def get_key_status() -> KeysStatusResponse:
    raise _unavailable("Key provider status")


@router.post("/incidents", response_model=Incident, status_code=201, operation_id="createIncident", tags=["incidents"])
async def create_incident(request: Request, body: IncidentRequest) -> Incident:
    _require_run(request, body.run_id, body.topology_version)
    raise _unavailable("Incident simulation")


@router.post("/recovery/optimize", response_model=RecoveryPlan, operation_id="optimizeRecovery", tags=["recovery"])
async def optimize_recovery(request: Request, body: RunReference) -> RecoveryPlan:
    _require_run(request, body.run_id, body.topology_version)
    raise _unavailable("Recovery optimizer")


@router.post(
    "/recovery/execute", response_model=RecoveryReceipt, status_code=202,
    operation_id="executeRecovery", tags=["recovery"],
)
async def execute_recovery(request: Request, body: RecoveryExecuteRequest) -> RecoveryReceipt:
    _require_run(request, body.run_id, body.topology_version)
    raise _unavailable("Lab recovery executor")


@router.get("/results", response_model=ResultsResponse, operation_id="getResults", tags=["results"])
async def get_results(request: Request, run_id: Identifier | None = None) -> ResultsResponse:
    if run_id is not None:
        _require_run(request, run_id)
    raise _unavailable("Observation results")


@router.get("/reports", response_model=ReportsResponse, operation_id="getReports", tags=["reports"])
async def get_reports(request: Request, run_id: Identifier | None = None) -> ReportsResponse:
    if run_id is not None:
        _require_run(request, run_id)
    raise _unavailable("Reporting")


def create_app(database_path: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        path = database_path
        if path is None:
            path = Path(os.environ.get("ORBITALSHIELD_DB", ".orbitalshield/backend.sqlite3"))
        application.state.store = StateStore(path)
        yield

    application = FastAPI(title="OrbitalShield C3-ORBIT", version="0.1.0", lifespan=lifespan)

    @application.get("/health", response_model=HealthCheck, operation_id="getHealth", tags=["system"])
    async def health() -> HealthCheck:
        return HealthCheck()

    @application.exception_handler(ContractError)
    async def contract_error(_request: Request, error: ContractError) -> JSONResponse:
        return JSONResponse(error.body.model_dump(mode="json"), status_code=error.status_code)

    @application.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _error: RequestValidationError) -> JSONResponse:
        error = ContractError(422, "validation_error", "Request does not match the API contract")
        return JSONResponse(error.body.model_dump(mode="json"), status_code=error.status_code)

    application.include_router(router)
    return application


app = create_app()
