"""Schemas for the classical vs post-quantum benchmark."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from models.operations import UtcTimestamp

BENCHMARK_SCHEMA_VERSION = 1
MAX_ITERATIONS = 1000
MAX_WARMUP = 100
MAX_PAYLOAD_BYTES = 4 * 1024 * 1024


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileKind(StrEnum):
    CLASSICAL = "classical"
    PQC = "pqc"


class OperationStats(ContractModel):
    unit: Literal["ms"] = "ms"
    samples: int = Field(ge=0)
    failed_samples: int = Field(default=0, ge=0)
    minimum: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    maximum: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    mean: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    median: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    standard_deviation: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    p95: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    p99: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    sample_count: int = Field(ge=0)
    samples_exported: list[float] | None = None


class HandshakeResult(ContractModel):
    authentication_outcome: bool
    session_established: bool
    encrypted_payload_exchange: bool
    messages: int = Field(ge=0)
    sequential_round_trips: int = Field(ge=0)
    serialized_bytes: int = Field(ge=0)
    raw_key_establishment_bytes: int = Field(ge=0)
    raw_signature_bytes: int = Field(ge=0)
    serialization_overhead_bytes: int = Field(ge=0)


class PayloadResult(ContractModel):
    payload_size_bytes: int = Field(gt=0)
    encryption: OperationStats
    decryption: OperationStats
    ciphertext_size_bytes: int = Field(ge=1)
    authentication_tag_bytes: int = Field(ge=0)
    total_encrypted_overhead_bytes: int = Field(ge=0)
    encryption_throughput_mib_s: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    decryption_throughput_mib_s: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class ResourceUsage(ContractModel):
    cpu_time_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    peak_traced_memory_bytes: int | None = Field(default=None, ge=0)
    measurement_scope: str


class ProfileResult(ContractModel):
    profile: ProfileKind
    key_establishment: str
    authentication: str
    key_derivation: str
    payload_encryption: str
    provider: str
    operations: dict[str, OperationStats]
    sizes: dict[str, int | None]
    handshake: HandshakeResult
    payloads: list[PayloadResult]
    resources: ResourceUsage


class ComparableMetric(ContractModel):
    metric: str
    unit: Literal["ms", "bytes", "MiB/s", "ratio", "percent"]
    classical: float | None
    pqc: float | None
    absolute_difference: float | None
    relative_overhead_percent: float | None
    ratio: float | None


class PayloadComparison(ContractModel):
    payload_size_bytes: int
    encryption_time: ComparableMetric
    decryption_time: ComparableMetric
    encryption_throughput: ComparableMetric
    decryption_throughput: ComparableMetric
    ciphertext_size: ComparableMetric
    encrypted_overhead: ComparableMetric


class NetworkScenario(ContractModel):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    bandwidth_mbps: float = Field(gt=0, allow_inf_nan=False)
    round_trip_ms: float = Field(ge=0, allow_inf_nan=False)
    jitter_ms: float = Field(default=0.0, ge=0, allow_inf_nan=False)
    packet_loss_percent: float = Field(default=0.0, ge=0, le=100, allow_inf_nan=False)
    illustrative: bool = True


class NetworkResult(ContractModel):
    scenario: str
    profile: ProfileKind
    transmission_ms: float | None
    modeled_handshake_latency_ms: float | None
    handshake_bytes: int
    sequential_round_trips: int
    packet_loss_modeled: bool = False
    assumptions: list[str]


class MigrationAssessment(ContractModel):
    outcome: Literal["informational", "within_threshold", "exceeds_threshold"]
    additional_handshake_ms: float | None
    additional_handshake_bytes: int | None
    relative_handshake_latency_percent: float | None
    relative_handshake_bytes_percent: float | None
    thresholds: dict[str, float | int | None]
    notes: list[str]


class ExecutionEnvironment(ContractModel):
    platform: str
    system: str
    machine: str
    processor: str | None
    python_version: str
    python_implementation: str
    cpu_count: int | None
    cryptography_version: str
    liboqs_version: str | None
    liboqs_python_version: str | None


class BenchmarkConfig(ContractModel):
    warmup_iterations: int = Field(default=20, ge=0, le=MAX_WARMUP)
    measured_iterations: int = Field(default=200, ge=1, le=MAX_ITERATIONS)
    payload_sizes: list[Annotated[int, Field(gt=0, le=MAX_PAYLOAD_BYTES)]] = Field(
        default_factory=lambda: [64, 1024, 16_384, 65_536, 1_048_576]
    )
    scenarios: list[NetworkScenario] = Field(
        default_factory=lambda: [
            NetworkScenario(
                name="leo-20mbps-40ms",
                description="Illustrative LEO ground-link profile",
                bandwidth_mbps=20,
                round_trip_ms=40,
            ),
            NetworkScenario(
                name="geo-5mbps-600ms",
                description="Illustrative GEO profile",
                bandwidth_mbps=5,
                round_trip_ms=600,
            ),
            NetworkScenario(
                name="constrained-1mbps-800ms",
                description="Illustrative constrained link profile",
                bandwidth_mbps=1,
                round_trip_ms=800,
            ),
        ]
    )
    include_raw_samples: bool = False
    max_additional_handshake_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    max_handshake_bytes: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_unique(self) -> "BenchmarkConfig":
        if len(set(self.payload_sizes)) != len(self.payload_sizes):
            raise ValueError("payload_sizes must be unique")
        if not self.payload_sizes:
            raise ValueError("payload_sizes must not be empty")
        if any(not item.name for item in self.scenarios):
            raise ValueError("scenario names must not be empty")
        if len({item.name for item in self.scenarios}) != len(self.scenarios):
            raise ValueError("scenario names must be unique")
        return self


class BenchmarkResult(ContractModel):
    schema_version: Literal[1] = BENCHMARK_SCHEMA_VERSION
    benchmark_id: str
    generated_at: UtcTimestamp
    application_version: str
    git_commit: str | None
    environment: ExecutionEnvironment
    config: BenchmarkConfig
    classical: ProfileResult
    pqc: ProfileResult
    comparisons: list[ComparableMetric]
    payload_comparisons: list[PayloadComparison]
    network: list[NetworkResult]
    migration: MigrationAssessment
    limitations: list[str]


class BenchmarkSummary(ContractModel):
    benchmark_id: str
    generated_at: UtcTimestamp
    schema_version: int
    classical_handshake_median_ms: float | None
    pqc_handshake_median_ms: float | None
    classical_handshake_bytes: int | None
    pqc_handshake_bytes: int | None


class BenchmarkList(ContractModel):
    benchmarks: list[BenchmarkSummary]


__all__ = [
    "BENCHMARK_SCHEMA_VERSION",
    "BenchmarkConfig",
    "BenchmarkList",
    "BenchmarkResult",
    "BenchmarkSummary",
    "ComparableMetric",
    "ContractModel",
    "ExecutionEnvironment",
    "HandshakeResult",
    "MAX_ITERATIONS",
    "MAX_PAYLOAD_BYTES",
    "MAX_WARMUP",
    "MigrationAssessment",
    "NetworkResult",
    "NetworkScenario",
    "OperationStats",
    "PayloadComparison",
    "PayloadResult",
    "ProfileKind",
    "ProfileResult",
    "ResourceUsage",
]
