"""Persisted state transitions and evidence handling for the fictional lab."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Literal, TypeVar
from uuid import uuid4

from pydantic import Field, TypeAdapter

from models.operations import (
    Finding, Incident, IncidentType, RecoveryPlan, RecoveryReceipt, Report,
    RunReference, RunStage, RunState, RunStatus, TestResult, TestVerdict, TopologyRisk,
)
from models.topology import KeyProvider, KeySource, Topology
from orchestration.integrations import DependencyUnavailable, Integrations, LabContext
from orchestration.storage import RunNotFound, RunSnapshot, StateConflict, StateStore


WorkflowCode = Literal["missing_resource", "conflict", "dependency_unavailable", "integration_failed"]
T = TypeVar("T")
STAGES = (
    RunStage.IMPORTED, RunStage.DETECTED, RunStage.PROTECTED, RunStage.RETESTED,
    RunStage.INCIDENT, RunStage.PLANNED, RunStage.RECOVERED, RunStage.VALIDATED, RunStage.REPORTED,
)
PREVIOUS = dict(zip(STAGES[1:], STAGES))
FINDINGS = TypeAdapter(list[Finding])
RISKS = TypeAdapter(list[TopologyRisk])
KEY_PROVIDERS = TypeAdapter(list[KeyProvider])
RESULTS = TypeAdapter(list[TestResult])


class WorkflowError(Exception):
    def __init__(self, code: WorkflowCode, message: str):
        super().__init__(message)
        self.code = code


class RunRecord(RunState):
    findings: list[Finding] = Field(default_factory=list)
    incident: Incident | None = None
    plan: RecoveryPlan | None = None
    receipt: RecoveryReceipt | None = None
    results: list[TestResult] = Field(default_factory=list)
    report: Report | None = None


async def _invoke(
    name: str, integration: Callable[..., Awaitable[T]] | None, *args: object
) -> T:
    if integration is None:
        raise WorkflowError("dependency_unavailable", f"{name} integration is unavailable")
    try:
        return await integration(*args)
    except DependencyUnavailable:
        raise WorkflowError("dependency_unavailable", f"{name} integration is unavailable") from None
    except Exception:
        raise WorkflowError("integration_failed", f"{name} integration failed") from None


def _check_run(artifact: RunReference, run: RunReference) -> None:
    if (artifact.run_id, artifact.topology_version) != (run.run_id, run.topology_version):
        raise WorkflowError("integration_failed", "Artifact does not belong to this run and topology")


class Workflow:
    def __init__(
        self,
        store: StateStore,
        integrations: Integrations,
        *,
        on_failure: Callable[[str], Any] | None = None,
    ):
        self.store = store
        self.integrations = integrations
        self.on_failure = on_failure

    def _record_failure(self, run_id: str) -> None:
        if self.on_failure is None:
            return
        try:
            self.on_failure(run_id)
        except Exception:  # noqa: BLE001 - the primary workflow error must win
            pass

    def import_topology(self, topology: Topology) -> RunState:
        run = RunState(
            run_id=str(uuid4()), topology_version=topology.topology_version,
            stage=RunStage.IMPORTED, status=RunStatus.PENDING,
        )
        try:
            self.store.create_run(
                run.run_id, run.topology_version,
                topology.model_dump(mode="json"), run.model_dump(mode="json"),
            )
        except StateConflict as error:
            raise WorkflowError("conflict", str(error)) from None
        return run

    def topology(self, version: str | None = None) -> Topology:
        row = self.store.get_latest_topology() if version is None else self.store.get_topology(version)
        if row is None:
            raise WorkflowError("missing_resource", "Topology not found")
        return Topology.model_validate(row)

    def _snapshot(self, run_id: str) -> RunSnapshot:
        row = self.store.get_run(run_id)
        if row is None:
            raise WorkflowError("missing_resource", "Run not found")
        return row

    def state(self, run_id: str) -> RunState:
        record = RunRecord.model_validate(self._snapshot(run_id).state)
        return RunState.model_validate(record.model_dump(include=set(RunState.model_fields)))

    def _records(self, run_id: str | None) -> list[RunRecord]:
        rows = self.store.list_runs() if run_id is None else [self._snapshot(run_id)]
        return [RunRecord.model_validate(row.state) for row in rows]

    def results(self, run_id: str | None) -> list[TestResult]:
        return [result for record in self._records(run_id) for result in record.results]

    def reports(self, run_id: str | None) -> list[Report]:
        return [record.report for record in self._records(run_id) if record.report is not None]

    def _save(self, row: RunSnapshot, state: RunRecord) -> RunSnapshot:
        try:
            return self.store.update_run(row.run_id, row.revision, state.model_dump(mode="json"))
        except (RunNotFound, StateConflict):
            raise WorkflowError("conflict", "Run state changed concurrently") from None

    @asynccontextmanager
    async def _transition(
        self, request: RunReference, target: RunStage
    ) -> AsyncIterator[tuple[RunRecord, LabContext]]:
        row = self._snapshot(request.run_id)
        if request.topology_version != row.topology_version:
            raise WorkflowError("conflict", "Topology version does not match the run")

        state = RunRecord.model_validate(row.state)
        if state.status == RunStatus.RUNNING:
            raise WorkflowError("conflict", "Another workflow step is already in progress")
        if state.stage != PREVIOUS[target]:
            raise WorkflowError("conflict", f"{target.value} requires stage {PREVIOUS[target].value}")

        topology = self.topology(row.topology_version)
        prior = state.model_copy(deep=True)
        context = LabContext(
            run=RunReference(run_id=row.run_id, topology_version=row.topology_version),
            topology=topology, operation_id=f"{row.run_id}:{target.value}", stage=state.stage,
            findings=tuple(prior.findings), incident=prior.incident, plan=prior.plan,
            receipt=prior.receipt, results=tuple(prior.results),
        )
        state.status = RunStatus.RUNNING
        state.active_step = target
        claimed = self._save(row, state)
        try:
            yield state, context
        except WorkflowError as error:
            state.status = RunStatus.UNAVAILABLE if error.code == "dependency_unavailable" else RunStatus.FAILED
            state.active_step = None
            self._save(claimed, state)
            self._record_failure(row.run_id)
            raise
        except Exception:
            state.status = RunStatus.FAILED
            state.active_step = None
            self._save(claimed, state)
            self._record_failure(row.run_id)
            raise WorkflowError("integration_failed", "Invalid result from the integration") from None
        else:
            state.stage = target
            state.status = RunStatus.COMPLETED
            state.active_step = None
            self._save(claimed, state)

    async def topology_risks(self, topology_version: str | None = None) -> list[TopologyRisk]:
        topology = self.topology(topology_version)
        risks = await _invoke("Graph risk analysis", self.integrations.graph_risks, topology)
        try:
            risks = RISKS.validate_python(risks)
            client_ids = {client.id for client in topology.clients}
            route_ids = {route.id for route in topology.routes}
            if any(risk.client_id not in client_ids or not set(risk.route_ids) <= route_ids for risk in risks):
                raise ValueError
        except ValueError:
            raise WorkflowError("integration_failed", "Invalid topology risk findings") from None
        return risks

    async def key_status(self) -> list[KeyProvider]:
        providers = await _invoke("Key provider status", self.integrations.key_status)
        try:
            return KEY_PROVIDERS.validate_python(providers)
        except ValueError:
            raise WorkflowError("integration_failed", "Invalid key provider metadata") from None

    async def scan(self, request: RunReference) -> list[Finding]:
        async with self._transition(request, RunStage.DETECTED) as (state, context):
            findings = FINDINGS.validate_python(await _invoke("Security scanner", self.integrations.scan, context))
            route_ids = {route.id for route in context.topology.routes}
            if any(finding.route_id not in route_ids for finding in findings):
                raise WorkflowError("integration_failed", "Finding refers to an unknown route")
            state.findings = findings
        return findings

    async def protect(self, request: RunReference) -> RunStatus:
        async with self._transition(request, RunStage.PROTECTED) as (_, context):
            status = RunStatus(await _invoke("Lab protection", self.integrations.protect, context))
            if status != RunStatus.COMPLETED:
                raise WorkflowError("integration_failed", "Protection did not complete")
        return status

    async def retest(self, request: RunReference) -> list[TestResult]:
        return await self._observe(request, RunStage.RETESTED, "Lab retest observer", self.integrations.retest)

    async def declare_incident(self, request: RunReference, kind: IncidentType, target_id: str) -> Incident:
        async with self._transition(request, RunStage.INCIDENT) as (state, context):
            targets = {
                IncidentType.SATELLITE_LOSS: context.topology.satellites,
                IncidentType.GATEWAY_QUARANTINED: context.topology.gateways,
                IncidentType.QKD_UNAVAILABLE: [
                    provider for provider in context.topology.key_providers
                    if provider.source == KeySource.QKD_EMULATED
                ],
            }
            if not any(record.id == target_id for record in targets[kind]):
                raise WorkflowError("missing_resource", "Incident target not found in the run topology")
            incident = Incident(
                **context.run.model_dump(), id=str(uuid4()), type=kind,
                target_id=target_id, timestamp=datetime.now(timezone.utc),
            )
            if self.integrations.incident is not None:
                await _invoke("Lab incident", self.integrations.incident, context, incident)
            elif kind is IncidentType.QKD_UNAVAILABLE:
                raise WorkflowError("dependency_unavailable", "QKD incident integration is unavailable")
            state.incident = incident
        return incident

    async def optimize(self, request: RunReference) -> RecoveryPlan:
        async with self._transition(request, RunStage.PLANNED) as (state, context):
            plan = RecoveryPlan.model_validate(await _invoke("Recovery optimizer", self.integrations.optimize, context))
            _check_run(plan, context.run)
            routes = {route.id: route.client_id for route in context.topology.routes}
            if any(routes.get(item.route_id) != item.client_id for item in plan.allocations):
                raise WorkflowError("integration_failed", "Recovery allocation has an unknown route or client")
            if any(item.route_id not in routes for item in plan.rejected_routes):
                raise WorkflowError("integration_failed", "Rejected route is unknown")
            state.plan = plan
        return plan

    async def execute(self, request: RunReference, plan_id: str, plan_version: str) -> RecoveryReceipt:
        async with self._transition(request, RunStage.RECOVERED) as (state, context):
            if context.plan is None or (context.plan.plan_id, context.plan.version) != (plan_id, plan_version):
                raise WorkflowError("conflict", "Recovery plan identifier or version does not match the run")
            receipt = RecoveryReceipt.model_validate(
                await _invoke("Lab recovery executor", self.integrations.execute, context)
            )
            _check_run(receipt, context.run)
            if (receipt.plan_id, receipt.plan_version) != (plan_id, plan_version) or receipt.status != RunStatus.COMPLETED:
                raise WorkflowError("integration_failed", "Recovery receipt does not confirm completion of this plan")
            state.receipt = receipt
        return receipt

    async def validate(self, request: RunReference) -> list[TestResult]:
        return await self._observe(request, RunStage.VALIDATED, "Lab validation observer", self.integrations.validate)

    async def _observe(
        self, request: RunReference, target: RunStage, name: str,
        observer: Callable[[LabContext], Awaitable[list[TestResult]]] | None,
    ) -> list[TestResult]:
        async with self._transition(request, target) as (state, context):
            results = RESULTS.validate_python(await _invoke(name, observer, context))
            for result in results:
                _check_run(result, context.run)
            state.results.extend(results)
            if not results or any(result.verdict != TestVerdict.PASS for result in results):
                raise WorkflowError("conflict", "Observed checks did not all pass")
        return results

    async def report(self, request: RunReference) -> Report:
        async with self._transition(request, RunStage.REPORTED) as (state, context):
            report = Report.model_validate(await _invoke("Reporting", self.integrations.report, context))
            _check_run(report, context.run)
            references = {result.evidence_ref for result in state.results if result.evidence_ref is not None}
            if report.results != state.results or not set(report.evidence_refs) <= references:
                raise WorkflowError("integration_failed", "Report does not match persisted lab evidence")
            if not {item.client_id for item in report.restorations} <= {client.id for client in context.topology.clients}:
                raise WorkflowError("integration_failed", "Report includes an unknown client")
            if not report.evidence_refs and any(item.observed_restore_seconds is not None for item in report.restorations):
                raise WorkflowError("integration_failed", "Observed restore times require lab evidence")
            state.report = report
        return report
