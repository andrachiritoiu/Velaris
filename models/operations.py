"""Shared operational models and evidence for the fictional lab."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, AwareDatetime, Field, StrictBool, StrictInt, StrictStr, model_validator

from models.topology import ContractModel, EncryptionType, Identifier, KeySource, Nonnegative, Positive


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)


UtcTimestamp = Annotated[AwareDatetime, AfterValidator(_to_utc)]
Measurement = StrictBool | StrictInt | StrictStr | Annotated[float, Field(strict=True, allow_inf_nan=False)]


class TestVerdict(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
    SKIPPED = "skipped"


class IncidentType(StrEnum):
    SATELLITE_LOSS = "satellite_loss"
    GATEWAY_QUARANTINED = "gateway_quarantined"
    QKD_UNAVAILABLE = "qkd_unavailable"


class RunStage(StrEnum):
    IMPORTED = "imported"
    DETECTED = "detected"
    PROTECTED = "protected"
    RETESTED = "retested"
    INCIDENT = "incident"
    PLANNED = "planned"
    RECOVERED = "recovered"
    VALIDATED = "validated"
    REPORTED = "reported"


class RunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


class RunReference(ContractModel):
    run_id: Identifier
    topology_version: Identifier


class RunState(RunReference):
    stage: RunStage
    status: RunStatus
    active_step: RunStage | None = None


class Incident(RunReference):
    id: Identifier
    type: IncidentType
    target_id: Identifier
    timestamp: UtcTimestamp


class TopologyRisk(ContractModel):
    client_id: Identifier
    route_ids: list[Identifier]
    finding: str = Field(min_length=1)
    severity: Literal["low", "medium", "high", "critical", "unknown"]
    message: str = Field(min_length=1)


class LabObservation(ContractModel):
    route_id: Identifier
    delivery_id: Identifier
    receiver_event_index: Annotated[int, Field(strict=True, gt=0)]
    receiver_outcome: Identifier
    observed_hops: list[Identifier]
    plaintext_canary_seen: StrictBool | None
    payload_matches: StrictBool
    data_cipher: Identifier | None = None
    key_source: KeySource | None = None


class Finding(ContractModel):
    route_id: Identifier
    finding: str = Field(min_length=1)
    severity: Literal["low", "medium", "high", "critical", "unknown"]
    observed_encryption: EncryptionType = EncryptionType.UNKNOWN
    recommended_encryption: EncryptionType = EncryptionType.UNKNOWN
    recommended_key_source: KeySource | None = None
    status: Literal["observed", "resolved", "unknown"]
    observation: LabObservation | None = None
    evidence_ref: Identifier | None = None


class Allocation(ContractModel):
    client_id: Identifier
    route_id: Identifier
    bandwidth_mbps: Positive = Field(description="Planned capacity in Mbps")
    key_source: KeySource | None


class RejectedRoute(ContractModel):
    route_id: Identifier
    reason: str = Field(min_length=1)


class RecoveryPlan(RunReference):
    plan_id: Identifier
    version: Identifier
    allocations: list[Allocation]
    rejected_routes: list[RejectedRoute]
    created_at: UtcTimestamp


class RecoveryReceipt(RunReference):
    plan_id: Identifier
    plan_version: Identifier
    status: RunStatus


class TestResult(RunReference):
    test_name: Identifier
    expected: Measurement | None
    observed: Measurement | None
    verdict: TestVerdict
    started_at: UtcTimestamp
    completed_at: UtcTimestamp | None = None
    evidence_ref: Identifier | None = None
    observation: LabObservation | None = None

    @model_validator(mode="after")
    def check_evidence(self) -> Self:
        if self.completed_at is not None and self.completed_at < self.started_at:
            raise ValueError("Completion cannot precede start")
        if self.verdict == TestVerdict.PASS and (
            self.expected is None or self.observed is None
            or self.evidence_ref is None or self.completed_at is None
        ):
            raise ValueError("A pass requires expected and observed values, completion and evidence")
        if self.verdict == TestVerdict.PASS and isinstance(self.expected, bool) and self.observed is not self.expected:
            raise ValueError("A passing boolean observation must match the expected value")
        return self


class Restoration(ContractModel):
    client_id: Identifier
    rto_seconds: Positive = Field(description="Recovery time objective in seconds")
    observed_restore_seconds: Nonnegative | None = Field(description="Measured restore time in seconds")
    sla_met: Annotated[bool, Field(strict=True)] | None


class CostEstimate(ContractModel):
    amount: Nonnegative
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class Report(RunReference):
    generated_at: UtcTimestamp
    results: list[TestResult]
    restorations: list[Restoration]
    estimated_cost: CostEstimate | None
    evidence_refs: list[Identifier]
    limitations: list[str]
