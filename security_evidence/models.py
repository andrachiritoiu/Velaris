"""Security assurance report schema for OrbitalShield.

The schema is deliberately evidence-first: every validation status is produced
by the runner from an actual operation, and no secret material is represented.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from models.operations import UtcTimestamp
from models.topology import Identifier

REPORT_SCHEMA_VERSION = 1


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CheckStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    NOT_TESTED = "NOT_TESTED"
    BLOCKED = "BLOCKED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    PENDING = "PENDING"


class OverallStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    PARTIAL = "PARTIAL"
    BLOCKED = "BLOCKED"
    NOT_TESTED = "NOT_TESTED"


class AlgorithmEvidence(ContractModel):
    """One algorithm as actually observed at runtime."""

    algorithm: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    used: bool
    evidence: str = Field(min_length=1)


class CryptographicConfiguration(ContractModel):
    key_establishment: AlgorithmEvidence
    authentication: AlgorithmEvidence
    payload_encryption: AlgorithmEvidence
    key_derivation: AlgorithmEvidence
    qkd_emulated: bool


class ReportMetadata(ContractModel):
    report_id: Identifier
    simulation_id: Identifier
    generated_at: UtcTimestamp
    application_version: str
    git_commit: str | None = None
    scenario_identifier: str | None = None
    source_endpoint: str | None = None
    destination_endpoint: str | None = None
    link_identifier: str | None = None
    schema_version: Literal[1] = REPORT_SCHEMA_VERSION
    execution_environment: dict[str, str | int | None]
    simulation_mode: str


class ValidationCheck(ContractModel):
    check_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    status: CheckStatus
    description: str = Field(min_length=1)
    expected: str = Field(min_length=1)
    observed: str = Field(min_length=1)
    evidence_source: str = Field(min_length=1)
    executed_at: UtcTimestamp | None = None
    duration_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    error: str | None = None
    context: str = Field(min_length=1)
    details: dict[str, Any] = Field(default_factory=dict)


class PerformanceMetrics(ContractModel):
    unit: Literal["ms"] = "ms"
    handshake_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    key_generation_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    key_encapsulation_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    key_decapsulation_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    signature_generation_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    signature_verification_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    key_derivation_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    payload_encryption_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    payload_decryption_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    qkd_to_pqc_recovery_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    total_validation_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class SecurityReport(ContractModel):
    schema_version: Literal[1] = REPORT_SCHEMA_VERSION
    metadata: ReportMetadata
    cryptographic_configuration: CryptographicConfiguration
    validation_checks: list[ValidationCheck]
    performance: PerformanceMetrics
    overall_status: OverallStatus
    limitations: list[str]
    simulation_context: dict[str, Any]
    benchmark_evidence: dict[str, Any] | None = None
    digest: str | None = None


class SecurityReportSummary(ContractModel):
    report_id: Identifier
    simulation_id: Identifier
    generated_at: UtcTimestamp
    overall_status: OverallStatus
    schema_version: int


class SecurityReportList(ContractModel):
    reports: list[SecurityReportSummary]


__all__ = [
    "AlgorithmEvidence",
    "CheckStatus",
    "ContractModel",
    "CryptographicConfiguration",
    "OverallStatus",
    "PerformanceMetrics",
    "REPORT_SCHEMA_VERSION",
    "ReportMetadata",
    "SecurityReport",
    "SecurityReportList",
    "SecurityReportSummary",
    "ValidationCheck",
]
