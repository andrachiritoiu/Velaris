"""Run the P6 synthetic data plane through the P1 workflow."""

from collections import Counter
from contextlib import ExitStack
from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import sys
from time import monotonic
from typing import Any

from cryptography.exceptions import UnsupportedAlgorithm

from lab.engine import PLAINTEXT_CANARY, LabEngine
from lab.models import (
    AllocationRequest, BlockReason, Client, Component, ComponentKind, Frame, FrameObservation,
    Incident as LabIncident, IncidentEvent, IncidentKind, KeySource as LabSource,
    ReceiverOutcome, ReceiverVerdict, Route, RouteState, SecurityPolicy, Topology as LabTopology,
)
from models.operations import (
    Finding, Incident, IncidentType, LabObservation, RecoveryPlan, RecoveryReceipt, Report, RunReference,
    RunStage, RunState, RunStatus, TestResult, TestVerdict,
)
from models.topology import EncryptionType, KeyProvider, KeySource, ResourceStatus, Route as TopologyRoute, Topology
from orchestration.adapters.lab_planning import demo_topology, graph_risks, make_report, plan_recovery
from orchestration.adapters.p6_optimizer import plan_optimized_recovery
from orchestration.adapters.pqc import native_liboqs_present
from orchestration.integrations import DependencyUnavailable, Integrations, LabContext
from orchestration.storage import StateStore
from orchestration.workflow import Workflow
from security.encryption import Traffic
from security.p6_qkd import P5LabQkd
from validation.observer import DeliveryEvidence, observe_delivery


_TO_LAB = {KeySource.QKD_EMULATED: LabSource.QKD_EMULATED, KeySource.PQC: LabSource.PQC}
_FROM_LAB = {value: key for key, value in _TO_LAB.items()}
_CONFIGURED_PROVIDER = {ResourceStatus.AVAILABLE, ResourceStatus.UNKNOWN}
_EVENT_NAMES = {FrameObservation: "frame_observed", ReceiverVerdict: "receiver_verdict", IncidentEvent: "incident"}
_RECOVERY_PAYLOAD = b"C3-ORBIT fictional recovery telemetry"
_DEMO_TARGETS = {IncidentType.GATEWAY_QUARANTINED: "gw-primary", IncidentType.SATELLITE_LOSS: "sat-primary",
                 IncidentType.QKD_UNAVAILABLE: "qkd:gw-primary"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _provider_by_gateway(topology: Topology) -> dict[str, str]:
    qkd_ids = {provider.id for provider in topology.key_providers if provider.source == KeySource.QKD_EMULATED}
    matches = {}
    for gateway in topology.gateways:
        provider = next((name for name in (f"qkd:{gateway.id}", f"QKD-{gateway.id}", gateway.id) if name in qkd_ids), None)
        if provider is not None:
            matches[gateway.id] = provider
    return matches


def _lab_topology(topology: Topology, pqc_ready: bool) -> tuple[LabTopology, dict[tuple[ComponentKind, str], str]]:
    components = []
    names = {}
    groups = {ComponentKind.SATELLITE: topology.satellites, ComponentKind.GATEWAY: topology.gateways,
              ComponentKind.TERMINAL: topology.terminals}
    counts = Counter(item.id for group in groups.values() for item in group)
    namespace_ids = any(count > 1 for count in counts.values())
    terminal_caps: dict[str, float] = {}
    for route in topology.routes:
        terminal_caps[route.terminal_id] = max(terminal_caps.get(route.terminal_id, 0), route.capacity_mbps)

    eligible_nodes = set()
    for kind, group in groups.items():
        for item in group:
            component_id = f"{kind.value}:{item.id}" if namespace_ids else item.id
            names[kind, item.id] = component_id
            capacity = terminal_caps.get(item.id, 0) if kind is ComponentKind.TERMINAL else item.capacity_mbps
            components.append(Component(component_id, kind, capacity, tuple(item.failure_domains)))
            if item.status == ResourceStatus.AVAILABLE:
                eligible_nodes.add(component_id)

    clients = tuple(Client(
        client.id, client.bandwidth_mbps, client.priority, client.rto_seconds,
        SecurityPolicy(tuple(dict.fromkeys(
            _TO_LAB[source] for source in client.security_policy.allowed_key_sources
            if source != KeySource.PQC or pqc_ready
        )), allow_cached_qkd=False),
    ) for client in topology.clients)
    unavailable_domains = {domain.id for domain in topology.failure_domains
                           if domain.status in (ResourceStatus.UNAVAILABLE, ResourceStatus.QUARANTINED)}
    domains_by_node = {component.id: set(component.failure_domains) for component in components}
    routes = []
    for candidate in topology.routes:
        path = (names[ComponentKind.SATELLITE, candidate.satellite_id],
                names[ComponentKind.GATEWAY, candidate.gateway_id],
                names[ComponentKind.TERMINAL, candidate.terminal_id])
        domains = set(candidate.failure_domains).union(*(domains_by_node[node] for node in path))
        if (candidate.status == ResourceStatus.AVAILABLE and set(path) <= eligible_nodes
                and not domains.intersection(unavailable_domains)):
            routes.append(Route(candidate.id, candidate.client_id, *path, capacity_mbps=candidate.capacity_mbps,
                                failure_domains=tuple(candidate.failure_domains)))
    return LabTopology(topology.topology_version, tuple(components), clients, tuple(routes)), names


class _P4Exchange:
    """Provision the existing P4 exchange when a lab first needs PQC."""

    def __init__(self, topology: LabTopology, resources: ExitStack):
        self._peers = tuple(sorted({peer for route in topology.routes for peer in route.peers}))
        self._resources = resources
        self._exchange = None

    def establish(self, sender: str, receiver: str, context: bytes) -> Traffic:
        if self._exchange is None:
            backend = str(Path(__file__).resolve().parents[2] / "backend")
            if backend not in sys.path:
                sys.path.insert(0, backend)
            try:
                from app.security.p6_transport import provision_lab_exchange

                self._exchange = self._resources.enter_context(provision_lab_exchange(self._peers))
            except (Exception, SystemExit) as exc:
                raise UnsupportedAlgorithm("P4 lab provider unavailable") from exc
        return self._exchange.establish(sender, receiver, context)


class _RunLab:
    def __init__(self, context: LabContext):
        self.started = monotonic()
        self.resources = ExitStack()
        topology = context.topology
        self.providers = tuple(topology.key_providers)
        self.pqc_ready = any(provider.source == KeySource.PQC and provider.status in _CONFIGURED_PROVIDER
                             for provider in self.providers) and native_liboqs_present()
        lab_topology, self.names = _lab_topology(topology, self.pqc_ready)
        self.routes = {route.id: route for route in lab_topology.routes}
        self.qkd_links = _provider_by_gateway(topology)
        self.qkd = P5LabQkd(
            {self.names[ComponentKind.GATEWAY, gateway]: provider for gateway, provider in self.qkd_links.items()},
            (provider.id for provider in self.providers if provider.source == KeySource.QKD_EMULATED
             and provider.status in _CONFIGURED_PROVIDER),
        )
        baseline: dict[str, TopologyRoute] = {}
        for route in topology.routes:
            if route.encryption == EncryptionType.UNKNOWN:
                continue
            previous = baseline.get(route.client_id)
            if previous is None or (previous.id not in self.routes and route.id in self.routes):
                baseline[route.client_id] = route
        self.baseline_routes = tuple(baseline.values())
        self.primary = {route.client_id: route.id for route in self.baseline_routes if route.id in self.routes}
        self.engine = LabEngine(
            lab_topology,
            plaintext_routes=(route.id for route in self.baseline_routes
                              if route.id in self.routes and route.encryption == EncryptionType.PLAINTEXT),
            run_id=context.run.run_id,
            qkd_exchange=self.qkd, pqc_exchange=_P4Exchange(lab_topology, self.resources),
        )
        self.incident: IncidentEvent | None = None
        self.affected_clients: set[str] = set()
        self.restore_times: dict[str, float] = {}
        self.previews: dict[str, dict[str, str]] = {}
        self.scan_refs: dict[str, str] = {}

    def key_status(self) -> list[KeyProvider]:
        providers = []
        for provider in self.providers:
            if provider.status not in _CONFIGURED_PROVIDER:
                providers.append(provider)
                continue
            if provider.source == KeySource.QKD_EMULATED:
                available = self.qkd.online(provider.id) and self.qkd.available_keys(provider.id) > 0
            else:
                available = self.pqc_ready
            status = ResourceStatus.AVAILABLE if available else ResourceStatus.UNAVAILABLE
            providers.append(provider.model_copy(update={"status": status}))
        return providers

    def evidence(
        self, frame: Frame, payload: bytes | None, outcome: ReceiverOutcome = ReceiverOutcome.ACCEPTED,
        *, preview: bool = False,
    ) -> DeliveryEvidence:
        context = self.engine.crypto_map().context
        route = self.routes[frame.route_id]
        verdict = self.engine.deliver(frame)
        evidence = observe_delivery(
            verdict, self.engine.observations(), expected_path=route.path, expected_receiver_id=route.peers[1],
            expected_payload_digest=sha256(payload).hexdigest() if payload is not None else None,
            expected_session_id=frame.session_id, expected_outcome=outcome,
            require_protected=outcome is not ReceiverOutcome.PLAINTEXT_CANARY,
            expected_context=context, expected_route_id=frame.route_id, expected_probe_id=frame.probe_id,
        )
        if preview and evidence.passed:
            self.previews[verdict.delivery_id] = (
                {"encoding": "utf-8", "value": PLAINTEXT_CANARY.decode("utf-8")}
                if outcome is ReceiverOutcome.PLAINTEXT_CANARY else {"encoding": "hex", "value": frame.body[:24].hex()}
            )
        return evidence

    def public_events(self) -> list[dict[str, Any]]:
        events = []
        for event in self.engine.events():
            record = asdict(event)
            record["type"] = _EVENT_NAMES[type(event)]
            record["elapsed_ms"] = round((record.pop("timestamp") - self.started) * 1000, 3)
            if isinstance(event, ReceiverVerdict) and event.delivery_id in self.previews:
                record["wire_preview"] = self.previews[event.delivery_id]
            events.append(record)
        return events

    def observation(self, evidence: DeliveryEvidence) -> LabObservation:
        verdict = evidence.verdict
        route = next((route for route in self.engine.crypto_map().routes
                      if route.route_id == verdict.route_id and route.session_id == verdict.session_id), None)
        return LabObservation(
            route_id=verdict.route_id, delivery_id=verdict.delivery_id, receiver_event_index=verdict.index,
            receiver_outcome=verdict.outcome.value, observed_hops=[hop.component_id for hop in evidence.hops],
            plaintext_canary_seen=any(hop.plaintext_canary_seen for hop in evidence.hops) if evidence.hops else None,
            payload_matches=evidence.expected_payload_digest is not None
            and verdict.payload_digest == evidence.expected_payload_digest,
            data_cipher=EncryptionType.AES_256_GCM.value if verdict.session_id else None,
            key_source=_FROM_LAB.get(route.active_source) if route is not None else None,
        )


class LabAdapters:
    def __init__(self, store: StateStore, security_evidence: Any | None = None):
        self.store = store
        self.runs: dict[str, _RunLab] = {}
        if security_evidence is None:
            from security_evidence.service import SecurityEvidenceService

            security_evidence = SecurityEvidenceService(store, simulation_mode="p6")
        self.security_evidence = security_evidence

    def close(self) -> None:
        for lab in self.runs.values():
            lab.resources.close()
        self.runs.clear()

    def integrations(self) -> Integrations:
        return Integrations(
            graph_risks=graph_risks, scan=self.scan, protect=self.protect, retest=self.retest,
            key_status=self.key_status, incident=self.apply_incident, optimize=self.optimize,
            execute=self.execute, validate=self.validate, report=self.report,
        )

    def _lab(self, context: LabContext) -> _RunLab:
        lab = self.runs.get(context.run.run_id)
        if lab is None:
            if context.stage is not RunStage.IMPORTED:
                raise DependencyUnavailable("Start a new lab run after restarting the backend")
            lab = self.runs[context.run.run_id] = _RunLab(context)
        return lab

    def _store_proof(self, run_id: str, evidence: DeliveryEvidence) -> None:
        self.store.save_evidence(run_id, evidence.evidence_ref, evidence.as_dict())

    def _result(
        self, lab: _RunLab, run: RunReference, name: str, started: datetime, evidence: DeliveryEvidence,
    ) -> TestResult:
        self._store_proof(run.run_id, evidence)
        return TestResult(
            **run.model_dump(), test_name=name, expected=True, observed=evidence.passed,
            verdict=TestVerdict.PASS if evidence.passed else TestVerdict.FAIL, started_at=started,
            completed_at=_now(), evidence_ref=evidence.evidence_ref, observation=lab.observation(evidence),
        )

    async def scan(self, context: LabContext) -> list[Finding]:
        lab = self._lab(context)
        findings = []
        for route in lab.baseline_routes:
            if route.id not in lab.routes:
                findings.append(Finding(route_id=route.id, finding="route_unavailable", severity="unknown", status="unknown"))
                continue

            plaintext = route.encryption == EncryptionType.PLAINTEXT
            outcome = ReceiverOutcome.PLAINTEXT_CANARY if plaintext else ReceiverOutcome.ACCEPTED
            if not plaintext:
                source = _TO_LAB.get(route.key_source)
                activation = lab.engine.protect(route.id, key_source=source) if source is not None else None
                if activation is None or activation.session_id is None:
                    findings.append(Finding(
                        route_id=route.id, finding="encrypted_probe_unavailable", severity="unknown", status="unknown",
                    ))
                    continue

            frame = lab.engine.prepare_probe(route.id)
            proof = lab.evidence(frame, PLAINTEXT_CANARY, outcome, preview=True)
            self._store_proof(context.run.run_id, proof)
            lab.scan_refs[route.id] = proof.evidence_ref
            observed = EncryptionType.UNKNOWN
            recommended_source = None
            if plaintext and proof.passed and lab.engine.scan_plaintext(route.id).outcome.value == "PLAINTEXT_DETECTED":
                observed = EncryptionType.PLAINTEXT
                active_route = next(item for item in lab.engine.crypto_map().routes if item.route_id == route.id)
                recommended_source = _FROM_LAB.get(next(iter(active_route.eligible_sources), None))
            elif not plaintext and proof.passed:
                observed = EncryptionType.AES_256_GCM
            findings.append(Finding(
                route_id=route.id, finding={
                    EncryptionType.PLAINTEXT: "plaintext",
                    EncryptionType.AES_256_GCM: "encrypted_probe_verified",
                    EncryptionType.UNKNOWN: "synthetic_traffic_unconfirmed",
                }[observed],
                severity="high" if plaintext and observed == EncryptionType.PLAINTEXT else "unknown",
                status="unknown" if observed == EncryptionType.UNKNOWN else "observed",
                observed_encryption=observed,
                recommended_encryption=EncryptionType.AES_256_GCM if plaintext else EncryptionType.UNKNOWN,
                recommended_key_source=recommended_source,
                observation=lab.observation(proof), evidence_ref=proof.evidence_ref,
            ))
        return findings

    async def protect(self, context: LabContext) -> RunStatus:
        lab = self._lab(context)
        eligibility, budgets = self._allocation_inputs(context, lab)
        baseline = plan_recovery(context, eligibility, budgets, preferred_routes=lab.primary)
        if set(lab.primary) - {item.client_id for item in baseline.allocations}:
            return RunStatus.FAILED
        plan = lab.engine.create_plan((AllocationRequest(
            item.route_id, _TO_LAB.get(item.key_source),
        ) for item in baseline.allocations), execution_id=context.operation_id)
        result = lab.engine.execute(plan)
        if any(item.reason is BlockReason.CRYPTO_UNAVAILABLE for item in result.allocations):
            raise DependencyUnavailable("P4 lab provider is unavailable")
        if not result.allocations or any(item.session_id is None for item in result.allocations):
            return RunStatus.FAILED
        return RunStatus.COMPLETED

    async def retest(self, context: LabContext) -> list[TestResult]:
        lab = self._lab(context)
        results = []
        for route in lab.engine.crypto_map().routes:
            if route.session_id is None:
                continue
            started = _now()
            frame = lab.engine.prepare_probe(route.route_id)
            proof = lab.evidence(frame, PLAINTEXT_CANARY, preview=True)
            results.append(self._result(lab, context.run, f"retest:{route.route_id}", started, proof))
            if len(results) == 1 and proof.passed:
                started = _now()
                altered = lab.engine.prepare_probe(route.route_id)
                altered = replace(altered, body=altered.body[:-1] + bytes([altered.body[-1] ^ 1]))
                proof = lab.evidence(altered, None, ReceiverOutcome.INVALID_FRAME)
                results.append(self._result(lab, context.run, "tampered_frame_rejected", started, proof))
                started = _now()
                proof = lab.evidence(frame, None, ReceiverOutcome.REPLAY_REJECTED)
                results.append(self._result(lab, context.run, "replay_rejected", started, proof))
        return results

    async def key_status(self) -> list[KeyProvider]:
        if not self.runs:
            return []
        lab = self.runs[next(reversed(self.runs))]
        return lab.key_status()

    def run_key_status(self, run: RunState) -> list[KeyProvider]:
        lab = self.runs.get(run.run_id)
        if lab is not None:
            return lab.key_status()
        topology = Topology.model_validate(self.store.get_topology(run.topology_version))
        return [provider.model_copy(update={"status": ResourceStatus.UNKNOWN})
                if provider.status in _CONFIGURED_PROVIDER else provider for provider in topology.key_providers]

    async def apply_incident(self, context: LabContext, incident: Incident) -> None:
        lab = self._lab(context)
        if lab.incident is not None:
            return
        before = {route.client_id for route in lab.engine.crypto_map().routes if route.session_id}
        if incident.type == IncidentType.QKD_UNAVAILABLE:
            lab.qkd.disable(incident.target_id)
            gateways = {lab.names[ComponentKind.GATEWAY, gateway] for gateway, provider in lab.qkd_links.items()
                        if provider == incident.target_id}
            route_ids = [route.id for route in lab.routes.values() if route.gateway_id in gateways]
            lab.incident = lab.engine.retire_qkd_routes(route_ids, incident.target_id)
        else:
            kind, component = (IncidentKind.SATELLITE_LOSS, ComponentKind.SATELLITE) if (
                incident.type == IncidentType.SATELLITE_LOSS
            ) else (IncidentKind.GATEWAY_QUARANTINE, ComponentKind.GATEWAY)
            lab.incident = lab.engine.inject(LabIncident(kind, lab.names[component, incident.target_id]))
            provider = lab.qkd_links.get(incident.target_id) if component is ComponentKind.GATEWAY else None
            if provider is not None:
                lab.qkd.disable(provider)
        after = {route.client_id for route in lab.engine.crypto_map().routes if route.session_id}
        lab.affected_clients = before - after

    @staticmethod
    def _allocation_inputs(
        context: LabContext, lab: _RunLab,
    ) -> tuple[dict[str, tuple[KeySource, ...]], dict[str, int]]:
        routes = lab.engine.crypto_map().routes
        active = {route.client_id: route.route_id for route in routes if route.session_id}
        eligibility = {}
        budgets = {gateway: lab.qkd.available_keys(provider) for gateway, provider in lab.qkd_links.items()}
        source_routes = {route.id: route for route in context.topology.routes}
        for route in routes:
            if route.state == RouteState.BLOCKED and route.reason != BlockReason.CAPACITY_EXCEEDED:
                continue
            if route.client_id in active:
                if active[route.client_id] != route.route_id:
                    continue
                eligibility[route.route_id] = (_FROM_LAB[route.active_source],)
                if route.active_source == LabSource.QKD_EMULATED:
                    gateway = source_routes[route.route_id].gateway_id
                    budgets[gateway] = budgets.get(gateway, 0) + 1
            else:
                eligibility[route.route_id] = tuple(_FROM_LAB[source] for source in route.eligible_sources)
        return eligibility, budgets

    async def optimize(self, context: LabContext) -> RecoveryPlan:
        lab = self._lab(context)
        eligibility, _ = self._allocation_inputs(context, lab)
        retained = {route.client_id: route.route_id for route in lab.engine.crypto_map().routes if route.session_id}
        budgets = {provider: lab.qkd.available_keys(provider) for provider in lab.qkd_links.values()}
        return plan_optimized_recovery(context, eligibility, budgets, lab.qkd_links, retained_routes=retained)

    async def execute(self, context: LabContext) -> RecoveryReceipt:
        lab = self._lab(context)
        plan = context.plan
        lab_plan = lab.engine.create_plan((AllocationRequest(
            item.route_id, _TO_LAB.get(item.key_source),
        ) for item in plan.allocations), execution_id=context.operation_id)
        result = lab.engine.execute(lab_plan)
        if any(item.reason is BlockReason.CRYPTO_UNAVAILABLE for item in result.allocations):
            raise DependencyUnavailable("P4 lab provider is unavailable")
        status = RunStatus.FAILED if any(item.session_id is None for item in result.allocations) else RunStatus.COMPLETED
        return RecoveryReceipt(**context.run.model_dump(), plan_id=plan.plan_id, plan_version=plan.version, status=status)

    async def validate(self, context: LabContext) -> list[TestResult]:
        lab = self._lab(context)
        results = []
        for allocation in context.plan.allocations:
            started = _now()
            frame = lab.engine.prepare_probe(allocation.route_id, _RECOVERY_PAYLOAD)
            proof = lab.evidence(frame, _RECOVERY_PAYLOAD, preview=True)
            results.append(self._result(lab, context.run, f"recovery:{allocation.route_id}", started, proof))
            if proof.passed and lab.incident is not None and allocation.client_id in lab.affected_clients:
                lab.restore_times.setdefault(allocation.client_id, proof.verdict.timestamp - lab.incident.timestamp)
        return results

    async def report(self, context: LabContext) -> Report:
        lab = self._lab(context)
        report = make_report(context, lab.restore_times)
        try:
            self.security_evidence.generate_for_run(
                context.run.run_id,
                stage_override=RunStage.REPORTED,
                status_override=RunStatus.COMPLETED,
            )
        except Exception:  # noqa: BLE001 - P8 report must not disappear if evidence export fails
            # The evidence endpoint can regenerate from the persisted run; never
            # substitute a PASS report or hide a missing check.
            pass
        return report

    async def demo(self, workflow: Workflow, incident_type: IncidentType) -> dict[str, Any]:
        topology = demo_topology()
        state = workflow.import_topology(topology)
        run = RunReference(run_id=state.run_id, topology_version=state.topology_version)
        findings = await workflow.scan(run)
        await workflow.protect(run)
        await workflow.retest(run)
        incident = await workflow.declare_incident(run, incident_type, _DEMO_TARGETS[incident_type])
        plan = await workflow.optimize(run)
        receipt = await workflow.execute(run, plan.plan_id, plan.version)
        await workflow.validate(run)
        report = await workflow.report(run)
        lab = self.runs[run.run_id]
        return {
            "run": workflow.state(run.run_id), "topology": topology, "findings": findings,
            "incident": incident, "plan": plan, "receipt": receipt, "results": report.results,
            "report": report, "events": lab.public_events(), "scan_evidence": lab.scan_refs,
            "crypto_map": asdict(lab.engine.crypto_map()), "key_providers": lab.key_status(),
        }
