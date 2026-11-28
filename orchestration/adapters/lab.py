"""Connect the existing P4 handshake and P6 lab engine to P1 workflow hooks."""

from datetime import datetime, timezone
from hashlib import sha256

from cryptography.exceptions import UnsupportedAlgorithm
from lab.engine import PLAINTEXT_CANARY, LabEngine
from lab import models as lab_models

from models.operations import Finding, LabObservation, RunStatus, TestResult, TestVerdict
from models.topology import EncryptionType, KeySource, Route, Topology
from orchestration.adapters.pqc import native_liboqs_present
from orchestration.integrations import DependencyUnavailable, LabContext
from orchestration.workflow import WorkflowError

LAB_SOURCES = {
    KeySource.PQC: lab_models.KeySource.PQC,
    KeySource.QKD_EMULATED: lab_models.KeySource.QKD_EMULATED,
}
PUBLIC_SOURCES = {lab: public for public, lab in LAB_SOURCES.items()}


class P4LabExchange:
    def establish(self, sender: str, receiver: str, context: bytes):
        if not native_liboqs_present():
            raise UnsupportedAlgorithm("A native liboqs installation is required")
        try:
            from app.security.pqc import MLKEMProvider, PQCUnavailableError
            from app.security.p6_transport import provision_lab_exchange
        except ImportError:
            raise UnsupportedAlgorithm("P4 traffic provider is unavailable") from None

        if not MLKEMProvider.is_available():
            raise UnsupportedAlgorithm("P4 algorithms are unavailable")
        try:
            with provision_lab_exchange((sender, receiver)) as exchange:
                return exchange.establish(sender, receiver, context)
        except PQCUnavailableError:
            raise UnsupportedAlgorithm("P4 algorithms are unavailable") from None


def _whole_mbps(value: float) -> int:
    if value != int(value):
        raise DependencyUnavailable("The P6 demo uses whole Mbps")
    return int(value)


def _lab_topology(topology: Topology, route: Route) -> lab_models.Topology:
    satellite = next(item for item in topology.satellites if item.id == route.satellite_id)
    gateway = next(item for item in topology.gateways if item.id == route.gateway_id)
    terminal = next(item for item in topology.terminals if item.id == route.terminal_id)
    client = next(item for item in topology.clients if item.id == route.client_id)
    components = (
        lab_models.Component(
            satellite.id, lab_models.ComponentKind.SATELLITE,
            _whole_mbps(satellite.capacity_mbps), tuple(satellite.failure_domains),
        ),
        lab_models.Component(
            gateway.id, lab_models.ComponentKind.GATEWAY,
            _whole_mbps(gateway.capacity_mbps), tuple(gateway.failure_domains),
        ),
        lab_models.Component(
            terminal.id, lab_models.ComponentKind.TERMINAL,
            _whole_mbps(route.capacity_mbps), tuple(terminal.failure_domains),
        ),
    )
    client_model = lab_models.Client(
        client.id, _whole_mbps(client.bandwidth_mbps), client.priority, client.rto_seconds,
        lab_models.SecurityPolicy(tuple(LAB_SOURCES[key] for key in client.security_policy.allowed_key_sources)),
    )
    lab_route = lab_models.Route(route.id, route.client_id, route.satellite_id, route.gateway_id, route.terminal_id)
    return lab_models.Topology(topology.topology_version, components, (client_model,), (lab_route,))


class DemoLab:
    def __init__(self, topology: Topology, route: Route | None, key_source: KeySource):
        self.topology = topology
        self.route = route
        self.key_source = key_source
        self._runs: dict[str, LabEngine] = {}

    def _route(self, context: LabContext) -> Route:
        if context.topology != self.topology or self.route is None:
            raise DependencyUnavailable("The demo needs the configured eligible fictional route")
        return self.route

    def _engine(self, context: LabContext, *, start: bool = False) -> LabEngine:
        route = self._route(context)
        run_id = context.run.run_id
        if start and run_id not in self._runs:
            pqc = self.key_source is KeySource.PQC
            self._runs[run_id] = LabEngine(
                _lab_topology(context.topology, route),
                plaintext_routes=(route.id,),
                qkd_keys=0 if pqc else 1,
                run_id=run_id,
                pqc_exchange=P4LabExchange() if pqc else None,
            )
        engine = self._runs.get(run_id)
        if engine is None:
            raise DependencyUnavailable("The in-memory lab session is unavailable. Start a new demo run.")
        return engine

    def _observe(self, engine: LabEngine, route_id: str, probe_id: str) -> tuple[LabObservation, int]:
        before = len(engine.events())
        verdict = engine.probe(route_id, PLAINTEXT_CANARY, probe_id=probe_id)
        hops = [
            hop for hop in engine.observations(after=before) if hop.delivery_id == verdict.delivery_id
        ]
        crypto = next(item for item in engine.crypto_map().routes if item.route_id == route_id)
        return LabObservation(
            route_id=route_id,
            delivery_id=verdict.delivery_id,
            receiver_event_index=verdict.index,
            receiver_outcome=verdict.outcome.value,
            observed_hops=[hop.component_id for hop in hops],
            plaintext_canary_seen=any(hop.plaintext_canary_seen for hop in hops) if hops else None,
            payload_matches=verdict.payload_digest == sha256(PLAINTEXT_CANARY).hexdigest(),
            data_cipher=crypto.data_cipher, key_source=PUBLIC_SOURCES.get(crypto.active_source),
        ), before

    async def scan(self, context: LabContext) -> list[Finding]:
        route = self._route(context)
        engine = self._engine(context, start=True)
        observation, cursor = self._observe(engine, route.id, context.operation_id)
        finding = engine.scan_plaintext(route.id, after=cursor)
        if finding.outcome is not lab_models.ScanOutcome.PLAINTEXT_DETECTED:
            raise WorkflowError("integration_failed", "The lab did not observe the plaintext canary")
        return [Finding(
            route_id=route.id, finding="plaintext_canary", severity="high",
            observed_encryption=EncryptionType.PLAINTEXT, recommended_encryption=EncryptionType.AES_256_GCM,
            recommended_key_source=self.key_source, status="observed", observation=observation,
        )]

    async def protect(self, context: LabContext) -> RunStatus:
        route = self._route(context)
        engine = self._engine(context)
        result = engine.protect(route.id, key_source=LAB_SOURCES[self.key_source])
        if result.reason in (lab_models.BlockReason.CRYPTO_UNAVAILABLE, lab_models.BlockReason.QKD_KEY_UNAVAILABLE):
            raise DependencyUnavailable("The requested lab key source is unavailable")
        if result.state != lab_models.RouteState.UNVERIFIED or result.key_source != LAB_SOURCES[self.key_source]:
            raise WorkflowError("integration_failed", "The lab did not activate the requested protection")
        return RunStatus.COMPLETED

    async def retest(self, context: LabContext) -> list[TestResult]:
        route = self._route(context)
        engine = self._engine(context)
        started = datetime.now(timezone.utc)
        observation, _ = self._observe(engine, route.id, context.operation_id)
        passed = (
            observation.receiver_outcome == lab_models.ReceiverOutcome.ACCEPTED
            and observation.data_cipher == "AES-256-GCM"
            and observation.key_source is self.key_source
            and observation.payload_matches
            and observation.plaintext_canary_seen is False
            and observation.observed_hops == [route.satellite_id, route.gateway_id, route.terminal_id]
        )
        return [TestResult(
            **context.run.model_dump(), test_name="protected_canary_delivery",
            expected=True, observed=passed, verdict=TestVerdict.PASS if passed else TestVerdict.FAIL,
            started_at=started, completed_at=datetime.now(timezone.utc),
            evidence_ref=f"lab:{observation.delivery_id}", observation=observation,
        )]
