"""Request and response envelopes for the P1 API."""

from typing import Literal, Self

from pydantic import model_validator

from models.operations import IncidentType, RunReference, RunStatus, TestResult, Report, Finding, TopologyRisk
from models.topology import ContractModel, Identifier, KeyProvider, RouteSecurityStatus, Topology


class HealthCheck(ContractModel):
    status: Literal["ok"] = "ok"


class ImportTopologyRequest(ContractModel):
    topology: Topology

    @model_validator(mode="after")
    def check_new_routes(self) -> Self:
        if any(route.security_status != RouteSecurityStatus.UNVERIFIED for route in self.topology.routes):
            raise ValueError("Imported routes must be UNVERIFIED")
        return self


class FindingsResponse(ContractModel):
    findings: list[Finding]


class TopologyRisksResponse(ContractModel):
    findings: list[TopologyRisk]


class ProtectResponse(RunReference):
    status: RunStatus


class ResultsResponse(ContractModel):
    results: list[TestResult]


class KeysStatusResponse(ContractModel):
    providers: list[KeyProvider]


class IncidentRequest(RunReference):
    type: IncidentType
    target_id: Identifier


class RecoveryExecuteRequest(RunReference):
    plan_id: Identifier
    plan_version: Identifier


class ReportsResponse(ContractModel):
    reports: list[Report]


ErrorCode = Literal[
    "validation_error", "missing_resource", "conflict", "dependency_unavailable", "integration_failed"
]


class ErrorDetail(ContractModel):
    code: ErrorCode
    message: str


class ErrorResponse(ContractModel):
    error: ErrorDetail
