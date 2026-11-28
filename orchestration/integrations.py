"""Service boundaries for the fictional laboratory. Adapters return public metadata."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from models.operations import (
    Finding, Incident, RecoveryPlan, RecoveryReceipt, Report, RunReference, RunStage, RunStatus,
    TestResult, TopologyRisk,
)
from models.topology import KeyProvider, Topology


@dataclass(frozen=True)
class LabContext:
    run: RunReference
    topology: Topology
    operation_id: str
    stage: RunStage
    findings: tuple[Finding, ...]
    incident: Incident | None
    plan: RecoveryPlan | None
    receipt: RecoveryReceipt | None
    results: tuple[TestResult, ...]


class DependencyUnavailable(Exception):
    """An adapter could not reach a required fictional-lab component."""


@dataclass(frozen=True)
class Integrations:
    graph_risks: Callable[[Topology], Awaitable[list[TopologyRisk]]] | None = None
    scan: Callable[[LabContext], Awaitable[list[Finding]]] | None = None
    protect: Callable[[LabContext], Awaitable[RunStatus]] | None = None
    retest: Callable[[LabContext], Awaitable[list[TestResult]]] | None = None
    key_status: Callable[[], Awaitable[list[KeyProvider]]] | None = None
    incident: Callable[[LabContext, Incident], Awaitable[None]] | None = None
    optimize: Callable[[LabContext], Awaitable[RecoveryPlan]] | None = None
    execute: Callable[[LabContext], Awaitable[RecoveryReceipt]] | None = None
    validate: Callable[[LabContext], Awaitable[list[TestResult]]] | None = None
    report: Callable[[LabContext], Awaitable[Report]] | None = None
