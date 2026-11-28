"""SOC handoff based on one stored lab run revision."""

from typing import Literal

from models.operations import RunStage, RunReference, UtcTimestamp
from models.topology import ContractModel, Identifier, KeySource


class BriefFact(ContractModel):
    kind: Literal["incident", "exposure", "verified_delivery", "evidence_gap", "recovery_gap", "validation_failure"]
    description: str
    observed_at: UtcTimestamp | None = None
    evidence_ref: Identifier | None = None


class BriefService(ContractModel):
    client_id: Identifier
    priority: int
    route_id: Identifier | None = None
    key_source: KeySource | None = None
    status: Literal["restored", "delivery_verified", "awaiting_validation", "blocked", "not_assessed"]
    rto_seconds: float
    observed_restore_seconds: float | None = None
    sla_met: bool | None = None
    reasons: list[str]
    evidence_ref: Identifier | None = None


class BriefAction(ContractModel):
    id: Identifier
    phase: Literal["Triage", "Containment", "Mitigation", "Recovery", "Validation and handoff"]
    owner: Literal["SOC", "NetOps", "Keys", "Assurance", "Incident Manager"]
    action: str
    completion_check: str


class ResponseBrief(RunReference):
    generated_at: UtcTimestamp
    source_revision: int
    stage: RunStage
    analysis: Literal["playbook", "local_model_assisted", "model_unavailable"]
    summary: str
    facts: list[BriefFact]
    services: list[BriefService]
    actions: list[BriefAction]
    gaps: list[str]
