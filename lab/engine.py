"""Route activation, synthetic faults, and an instrumented in-process transport."""

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from itertools import chain, count
from math import isfinite
from secrets import token_bytes
from threading import RLock
from time import monotonic
from typing import Protocol
from uuid import uuid4

from cryptography.exceptions import InvalidSignature, InvalidTag, UnsupportedAlgorithm

from security.encryption import (
    DATA_CIPHER, KEY_DERIVATION, PQC_AUTHENTICATION, PQC_ESTABLISHMENT,
    QKD_AUTHENTICATION, QKD_ESTABLISHMENT, PeerAuthenticationError, PqcKeyExchange, PqcTrafficProvider,
    ReplayRejected, Traffic, context_bytes, frame_header,
)

from .models import (
    AllocationRequest, AllocationResult, BlockReason, ComponentKind, CryptoMap,
    ExecutionResult, Frame, FrameObservation, Incident, IncidentEvent, IncidentKind,
    KeySource, LabEvent, PlaintextFinding, ReceiverOutcome, ReceiverVerdict, RecoveryPlan,
    Route, RouteCrypto, RouteState, RunContext, ScanOutcome, Topology,
)


PLAINTEXT_CANARY = b"C3-ORBIT synthetic plaintext test message"
_MAX_PAYLOAD_BYTES = 65536


class QkdExchangeUnavailable(Exception):
    """The external QKD provider has no usable paired key for the route."""


class QkdTrafficProvider(Protocol):
    def is_available(self, route: Route) -> bool: ...

    def establish(self, route: Route, context: bytes) -> tuple[Traffic, float | None]: ...


def _valid_mbps(value: float) -> bool:
    if type(value) not in (int, float) or value < 0:
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True, slots=True, repr=False)
class _QkdKey:
    material: bytes
    expires_at: float


@dataclass(slots=True, repr=False)
class _Session:
    id: str
    source: KeySource
    traffic: Traffic
    expires_at: float | None


class LabEngine:
    """One isolated run with serialized route, key inventory, and replay updates."""

    def __init__(
        self,
        topology: Topology,
        *,
        plaintext_routes: Iterable[str] = (),
        qkd_keys: int = 0,
        qkd_key_ttl: float = 300,
        run_id: str | None = None,
        clock: Callable[[], float] = monotonic,
        pqc_exchange: PqcTrafficProvider | None = None,
        qkd_exchange: QkdTrafficProvider | None = None,
    ) -> None:
        self._topology_version = topology.version
        self._components = {component.id: component for component in topology.components}
        self._clients = {client.id: client for client in topology.clients}
        self._routes = {route.id: route for route in topology.routes}
        self._plaintext_routes = set(plaintext_routes)
        self._validate_topology(topology)
        self._domains = {
            route.id: tuple(dict.fromkeys(chain(
                (domain for node in route.path for domain in self._components[node].failure_domains),
                route.failure_domains,
            )))
            for route in topology.routes
        }
        self._peers = {peer for route in topology.routes for peer in route.peers}
        self._run_id = run_id or uuid4().hex
        self._clock = clock
        self._lock = RLock()
        self._epoch = 0
        self._qkd_link_up = True
        if qkd_exchange is not None and qkd_keys != 0:
            raise ValueError("Standalone QKD keys require the standalone provider")
        self._qkd_pool = self._new_qkd_keys(qkd_keys, qkd_key_ttl)
        self._qkd_exchange = qkd_exchange
        self._pqc = pqc_exchange
        self._unavailable_components: set[str] = set()
        self._unavailable_domains: set[str] = set()
        self._revoked_peers: set[str] = set()
        self._sessions: dict[str, _Session] = {}
        self._executions: dict[str, tuple[RecoveryPlan, ExecutionResult]] = {}
        self._event_ids = count(1)
        self._journal: list[LabEvent] = []

    def _validate_topology(self, topology: Topology) -> None:
        if not topology.version:
            raise ValueError("A topology version is required")
        for original, indexed in (
            (topology.components, self._components), (topology.clients, self._clients), (topology.routes, self._routes),
        ):
            if len(original) != len(indexed) or "" in indexed:
                raise ValueError("Topology IDs must be nonempty and unique within their entity type")
        for component in topology.components:
            if (not isinstance(component.kind, ComponentKind) or not _valid_mbps(component.capacity_mbps)
                    or "" in component.failure_domains):
                raise ValueError(f"Invalid component {component.id}")
        for client in topology.clients:
            if (not _valid_mbps(client.bandwidth_mbps) or client.bandwidth_mbps == 0
                    or type(client.priority) is not int or client.priority < 0
                    or not isfinite(client.rto_seconds) or client.rto_seconds <= 0):
                raise ValueError(f"Invalid service constraints for client {client.id}")
        for route in topology.routes:
            if route.client_id not in self._clients:
                raise ValueError(f"Unknown client for route {route.id}")
            if ((route.capacity_mbps is not None and not _valid_mbps(route.capacity_mbps))
                    or "" in route.failure_domains):
                raise ValueError(f"Invalid route constraints for {route.id}")
            roles = (ComponentKind.SATELLITE, ComponentKind.GATEWAY, ComponentKind.TERMINAL)
            for component_id, kind in zip(route.path, roles, strict=True):
                component = self._components.get(component_id)
                if component is None or component.kind is not kind:
                    raise ValueError(f"Route {route.id} requires a valid {kind}")
        if self._plaintext_routes.difference(self._routes):
            raise ValueError("Plaintext fixtures must name known routes")
        plaintext_clients = {self._routes[route].client_id for route in self._plaintext_routes}
        if len(plaintext_clients) != len(self._plaintext_routes):
            raise ValueError("Use at most one plaintext fixture route per client")

    def _context(self) -> RunContext:
        return RunContext(self._run_id, self._topology_version, self._epoch)

    def _new_qkd_keys(self, quantity: int, ttl: float) -> list[_QkdKey]:
        if type(quantity) is not int or quantity < 0 or not isfinite(ttl) or ttl <= 0:
            raise ValueError("QKD inventory requires a nonnegative count and a positive finite TTL")
        expires_at = self._clock() + ttl
        return [_QkdKey(token_bytes(32), expires_at) for _ in range(quantity)]

    def provision_qkd(self, quantity: int, *, ttl: float = 300) -> IncidentEvent:
        with self._lock:
            if self._qkd_exchange is not None:
                raise ValueError("Provision keys through the external QKD provider")
            if not self._qkd_link_up:
                raise ValueError("The emulated QKD link must be up to provision new keys")
            if quantity == 0:
                raise ValueError("Provision at least one key")
            self._qkd_pool.extend(self._new_qkd_keys(quantity, ttl))
            return self._record_incident(Incident(IncidentKind.QKD_KEYS_PROVISIONED), self._qkd_routes())

    def retire_qkd_routes(self, route_ids: Iterable[str], provider_id: str) -> IncidentEvent:
        """Record one external provider outage after the provider is disabled."""
        with self._lock:
            if self._qkd_exchange is None or not provider_id:
                raise ValueError("A provider outage requires an external QKD provider ID")
            affected = tuple(dict.fromkeys(route_ids))
            if any(route_id not in self._routes for route_id in affected):
                raise ValueError("Provider outage refers to an unknown route")
            for route_id in affected:
                session = self._sessions.get(route_id)
                if session is not None and session.source is KeySource.QKD_EMULATED:
                    del self._sessions[route_id]
            return self._record_incident(Incident(IncidentKind.QKD_LINK_DOWN, provider_id), affected)

    def _qkd_routes(self) -> tuple[str, ...]:
        return tuple(route.id for route in self._routes.values()
                     if KeySource.QKD_EMULATED in self._clients[route.client_id].policy.key_sources)

    def _record_incident(self, incident: Incident, affected: tuple[str, ...]) -> IncidentEvent:
        self._epoch += 1
        self._refresh()
        event = IncidentEvent(next(self._event_ids), self._clock(), self._context(), incident, affected)
        self._journal.append(event)
        return event

    def inject(self, incident: Incident) -> IncidentEvent:
        """Apply a fault to a fixture entity, and retire any now-ineligible sessions."""
        with self._lock:
            kind, target = incident.kind, incident.target_id
            if not isinstance(kind, IncidentKind):
                raise ValueError("Unsupported incident")
            if kind in (IncidentKind.SATELLITE_LOSS, IncidentKind.GATEWAY_QUARANTINE, IncidentKind.COMPONENT_RESTORED):
                component = self._components.get(target)
                expected_kind = {
                    IncidentKind.SATELLITE_LOSS: ComponentKind.SATELLITE,
                    IncidentKind.GATEWAY_QUARANTINE: ComponentKind.GATEWAY,
                }.get(kind)
                if component is None or (expected_kind is not None and component.kind is not expected_kind):
                    raise ValueError(f"Invalid component target for {kind}")
                if kind is IncidentKind.COMPONENT_RESTORED:
                    self._unavailable_components.discard(component.id)
                else:
                    self._unavailable_components.add(component.id)
                affected = tuple(route.id for route in self._routes.values() if component.id in route.path)
            elif kind in (IncidentKind.DOMAIN_DOWN, IncidentKind.DOMAIN_RESTORED):
                affected = tuple(route_id for route_id, domains in self._domains.items() if target in domains)
                if not affected:
                    raise ValueError("Unknown route failure domain")
                if kind is IncidentKind.DOMAIN_DOWN:
                    self._unavailable_domains.add(target)
                else:
                    self._unavailable_domains.discard(target)
            elif kind is IncidentKind.PEER_TRUST_REVOKED:
                if target not in self._peers:
                    raise ValueError("Unknown lab endpoint")
                self._revoked_peers.add(target)
                affected = tuple(route.id for route in self._routes.values() if target in route.peers)
            elif kind in (IncidentKind.QKD_LINK_DOWN, IncidentKind.QKD_LINK_UP, IncidentKind.QKD_KEYS_EXHAUSTED):
                if self._qkd_exchange is not None:
                    raise ValueError("External QKD incidents must target an individual provider")
                if target is not None:
                    raise ValueError("A QKD incident acts on the lab's key pool")
                if kind is IncidentKind.QKD_KEYS_EXHAUSTED:
                    self._qkd_pool.clear()
                else:
                    self._qkd_link_up = kind is IncidentKind.QKD_LINK_UP
                affected = self._qkd_routes()
            else:
                raise ValueError("Unsupported incident")
            return self._record_incident(incident, affected)

    def _route_block(self, route: Route) -> BlockReason | None:
        if self._unavailable_components.intersection(route.path) or self._unavailable_domains.intersection(self._domains[route.id]):
            return BlockReason.ROUTE_UNAVAILABLE
        if self._revoked_peers.intersection(route.peers):
            return BlockReason.PEER_AUTHENTICATION_FAILED
        return None

    def _cached_qkd_allowed(self, route: Route) -> bool:
        return self._qkd_link_up or self._clients[route.client_id].policy.allow_cached_qkd

    def _refresh(self) -> None:
        now = self._clock()
        self._qkd_pool = [key for key in self._qkd_pool if key.expires_at > now]
        for route_id, session in tuple(self._sessions.items()):
            route = self._routes[route_id]
            if (self._route_block(route) is not None
                    or (session.expires_at is not None and session.expires_at <= now)
                    or (session.source is KeySource.QKD_EMULATED and not self._cached_qkd_allowed(route))):
                del self._sessions[route_id]

    def _qkd_available(self, route: Route, *, reuse_session: bool) -> bool:
        if not self._cached_qkd_allowed(route):
            return False
        active = self._sessions.get(route.id) if reuse_session else None
        if active is not None and active.source is KeySource.QKD_EMULATED:
            return True
        if self._qkd_exchange is None:
            return bool(self._qkd_pool)
        try:
            return self._qkd_exchange.is_available(route)
        except QkdExchangeUnavailable:
            return False

    def _eligible_sources(self, route: Route, *, reuse_session: bool = True) -> tuple[KeySource, ...]:
        return tuple(source for source in self._clients[route.client_id].policy.key_sources
                     if source is KeySource.PQC or self._qkd_available(route, reuse_session=reuse_session))

    def _fits(self, route: Route) -> bool:
        # Compare the decimal Mbps in the topology, including shared fractional demand.
        demand = Fraction(str(self._clients[route.client_id].bandwidth_mbps))
        if route.capacity_mbps is not None and demand > Fraction(str(route.capacity_mbps)):
            return False
        used: defaultdict[str, Fraction] = defaultdict(Fraction)
        for route_id in self._sessions:
            other = self._routes[route_id]
            if other.client_id != route.client_id:
                other_demand = Fraction(str(self._clients[other.client_id].bandwidth_mbps))
                for component_id in other.path:
                    used[component_id] += other_demand
        return all(used[node] + demand <= Fraction(str(self._components[node].capacity_mbps)) for node in route.path)

    def create_plan(self, requests: Iterable[AllocationRequest], *, execution_id: str | None = None) -> RecoveryPlan:
        """Snapshot operator or optimizer allocations without consuming capacity or keys."""
        requests = tuple(requests)
        with self._lock:
            self._validate_requests(requests)
            return RecoveryPlan(execution_id or uuid4().hex, self._context(), requests)

    def _validate_requests(self, requests: tuple[AllocationRequest, ...]) -> None:
        clients = set()
        for request in requests:
            route = self._routes.get(request.route_id)
            if route is None:
                raise ValueError(f"Unknown route {request.route_id}")
            if request.key_source is not None and not isinstance(request.key_source, KeySource):
                raise ValueError("An explicit key source must be recognized")
            if route.client_id in clients:
                raise ValueError("A recovery plan may select only one route per client")
            clients.add(route.client_id)

    def execute(self, plan: RecoveryPlan) -> ExecutionResult:
        with self._lock:
            if not plan.execution_id:
                raise ValueError("An execution ID is required")
            prior = self._executions.get(plan.execution_id)
            if prior is not None:
                if prior[0] != plan:
                    raise ValueError("The execution ID was already used for another plan")
                return prior[1]
            self._validate_requests(plan.requests)
            self._refresh()
            context = self._context()
            if plan.context != context:
                allocations = tuple(self._blocked(request.route_id, BlockReason.STALE_PLAN) for request in plan.requests)
            else:
                allocations = tuple(self._activate(request) for request in plan.requests)
            result = ExecutionResult(plan.execution_id, context, allocations)
            self._executions[plan.execution_id] = plan, result
            return result

    @staticmethod
    def _blocked(route_id: str, reason: BlockReason) -> AllocationResult:
        return AllocationResult(route_id, RouteState.BLOCKED, reason=reason)

    def _activate(self, request: AllocationRequest) -> AllocationResult:
        self._refresh()
        route = self._routes[request.route_id]
        reason = self._route_block(route)
        if reason is not None:
            return self._blocked(route.id, reason)
        allowed = self._clients[route.client_id].policy.key_sources
        if not allowed or (request.key_source is not None and request.key_source not in allowed):
            return self._blocked(route.id, BlockReason.POLICY_FORBIDS_SOURCE)
        eligible = self._eligible_sources(route, reuse_session=not request.rotate)
        source = request.key_source or next(iter(eligible), None)
        if source not in eligible:
            return self._blocked(route.id, BlockReason.QKD_KEY_UNAVAILABLE)
        if not self._fits(route):
            return self._blocked(route.id, BlockReason.CAPACITY_EXCEEDED)
        session = self._sessions.get(route.id)
        if session is None or session.source is not source or request.rotate:
            try:
                session = self._establish(route, source)
            except (InvalidSignature, PeerAuthenticationError):
                return self._blocked(route.id, BlockReason.PEER_AUTHENTICATION_FAILED)
            except UnsupportedAlgorithm:
                return self._blocked(route.id, BlockReason.CRYPTO_UNAVAILABLE)
            except QkdExchangeUnavailable:
                return self._blocked(route.id, BlockReason.QKD_KEY_UNAVAILABLE)
            self._commit_session(route, session)
        return AllocationResult(route.id, RouteState.UNVERIFIED, session.source, session.id)

    def _establish(self, route: Route, source: KeySource) -> _Session:
        session_id = uuid4().hex
        context = context_bytes(self._run_id, self._topology_version, self._epoch, route.id, *route.peers, session_id, source)
        if source is KeySource.QKD_EMULATED:
            if self._qkd_exchange is not None:
                traffic, expires_at = self._qkd_exchange.establish(route, context)
                if expires_at is not None and (not isfinite(expires_at) or expires_at <= self._clock()):
                    raise QkdExchangeUnavailable("External QKD key expired before activation")
                return _Session(session_id, source, traffic, expires_at)
            key = self._qkd_pool[0]
            traffic = Traffic.from_secrets(key.material, key.material, context)
            if key.expires_at <= self._clock():
                raise QkdExchangeUnavailable("Standalone QKD key expired before activation")
            del self._qkd_pool[0]
            return _Session(session_id, source, traffic, key.expires_at)
        if self._pqc is None:
            self._pqc = PqcKeyExchange(sorted(self._peers))
        traffic = self._pqc.establish(*route.peers, context)
        return _Session(session_id, source, traffic, None)

    def _commit_session(self, route: Route, session: _Session) -> None:
        for current_id in tuple(self._sessions):
            if self._routes[current_id].client_id == route.client_id:
                del self._sessions[current_id]
        self._sessions[route.id] = session
        self._plaintext_routes.difference_update(
            other.id for other in self._routes.values() if other.client_id == route.client_id
        )

    def protect(self, route_id: str, *, key_source: KeySource | None = None, rotate: bool = False) -> AllocationResult:
        with self._lock:
            request = AllocationRequest(route_id, key_source, rotate)
            return self.execute(self.create_plan((request,))).allocations[0]

    def crypto_map(self) -> CryptoMap:
        with self._lock:
            self._refresh()
            return CryptoMap(
                self._context(),
                self._qkd_link_up if self._qkd_exchange is None else None,
                len(self._qkd_pool) if self._qkd_exchange is None else None,
                tuple(self._route_crypto(route) for route in self._routes.values()),
            )

    def _route_crypto(self, route: Route) -> RouteCrypto:
        reason = self._route_block(route)
        eligible = self._eligible_sources(route) if reason is None else ()
        session = self._sessions.get(route.id)
        source = session.source if session is not None else None
        cipher, establishment, authentication, derivation = None, None, None, None
        if session is not None:
            state = RouteState.UNVERIFIED
            cipher, derivation = DATA_CIPHER, KEY_DERIVATION
            if source is KeySource.QKD_EMULATED:
                establishment, authentication = QKD_ESTABLISHMENT, QKD_AUTHENTICATION
            else:
                establishment, authentication = PQC_ESTABLISHMENT, PQC_AUTHENTICATION
        elif reason is None and route.id in self._plaintext_routes:
            state = RouteState.PLAINTEXT
        else:
            if reason is None and not eligible:
                reason = (BlockReason.QKD_KEY_UNAVAILABLE if self._clients[route.client_id].policy.key_sources
                          else BlockReason.POLICY_FORBIDS_SOURCE)
            if reason is None and not self._fits(route):
                reason = BlockReason.CAPACITY_EXCEEDED
            state = RouteState.BLOCKED if reason is not None else RouteState.INACTIVE
        return RouteCrypto(
            route.id, route.client_id, route.path, route.peers, self._domains[route.id], state,
            self._clients[route.client_id].policy.key_sources, eligible, source,
            session.id if session is not None else None, cipher, establishment, authentication, derivation, reason,
        )

    def prepare_probe(self, route_id: str, payload: bytes = PLAINTEXT_CANARY, *, probe_id: str | None = None) -> Frame:
        if not isinstance(payload, bytes) or len(payload) > _MAX_PAYLOAD_BYTES:
            raise ValueError("A probe requires a bytes payload of at most 64 KiB")
        with self._lock:
            self._refresh()
            route = self._routes[route_id]
            if self._route_block(route) is not None:
                raise ValueError("The selected route is unavailable")
            probe_id = probe_id or uuid4().hex
            session = self._sessions.get(route_id)
            if session is None:
                if route_id not in self._plaintext_routes or payload != PLAINTEXT_CANARY:
                    raise ValueError("An active session is required to send protected test traffic")
                return Frame(route_id, probe_id, None, 0, payload)
            sequence, body = session.traffic.sender.seal(
                payload, route_id=route_id, probe_id=probe_id, session_id=session.id,
            )
            return Frame(route_id, probe_id, session.id, sequence, body)

    def deliver(self, frame: Frame) -> ReceiverVerdict:
        """Forward a prepared lab frame and record what the destination receives."""
        with self._lock:
            self._refresh()
            route = self._routes[frame.route_id]
            context = self._context()
            delivery_id = uuid4().hex
            outcome, payload = ReceiverOutcome.ROUTE_UNAVAILABLE, None
            if self._route_block(route) is None:
                if type(frame.sequence) is int and isinstance(frame.body, bytes) and len(frame.body) <= _MAX_PAYLOAD_BYTES + 16:
                    aad = frame_header(frame.route_id, frame.probe_id, frame.session_id, frame.sequence)
                    self._observe_frame(context, route, frame, aad, delivery_id)
                    outcome, payload = self._receive(frame, aad)
                else:
                    outcome = ReceiverOutcome.INVALID_FRAME
            verdict = ReceiverVerdict(
                next(self._event_ids), self._clock(), context, route.id, frame.probe_id, delivery_id, frame.session_id,
                frame.sequence, route.peers[1], outcome, sha256(payload).hexdigest() if payload is not None else None,
            )
            self._journal.append(verdict)
            return verdict

    def _observe_frame(self, context: RunContext, route: Route, frame: Frame, aad: bytes, delivery_id: str) -> None:
        wire = aad + b"\0" + frame.body
        digest = sha256(wire).hexdigest()
        contains_canary = PLAINTEXT_CANARY in frame.body
        for component_id in route.path:
            self._journal.append(FrameObservation(
                next(self._event_ids), self._clock(), context, route.id, frame.probe_id, delivery_id, frame.session_id,
                frame.sequence, component_id, digest, len(wire), contains_canary,
            ))

    def _receive(self, frame: Frame, aad: bytes) -> tuple[ReceiverOutcome, bytes | None]:
        if frame.session_id is None and frame.route_id in self._plaintext_routes:
            if frame.sequence == 0 and frame.body == PLAINTEXT_CANARY:
                return ReceiverOutcome.PLAINTEXT_CANARY, frame.body
            return ReceiverOutcome.INVALID_FRAME, None
        session = self._sessions.get(frame.route_id)
        if session is None or frame.session_id != session.id:
            return ReceiverOutcome.SESSION_MISMATCH, None
        try:
            return ReceiverOutcome.ACCEPTED, session.traffic.receiver.accept(frame.sequence, frame.body, aad)
        except (InvalidTag, ValueError, OverflowError):
            return ReceiverOutcome.INVALID_FRAME, None
        except ReplayRejected:
            return ReceiverOutcome.REPLAY_REJECTED, None

    def probe(self, route_id: str, payload: bytes = PLAINTEXT_CANARY, *, probe_id: str | None = None) -> ReceiverVerdict:
        with self._lock:
            return self.deliver(self.prepare_probe(route_id, payload, probe_id=probe_id))

    def observations(self, *, after: int = 0) -> tuple[FrameObservation, ...]:
        return tuple(event for event in self.events(after=after) if isinstance(event, FrameObservation))

    def receiver_verdicts(self, *, after: int = 0) -> tuple[ReceiverVerdict, ...]:
        return tuple(event for event in self.events(after=after) if isinstance(event, ReceiverVerdict))

    def events(self, *, after: int = 0) -> tuple[LabEvent, ...]:
        if after < 0:
            raise ValueError("An event cursor cannot be negative")
        with self._lock:
            return tuple(self._journal[after:])

    def scan_plaintext(self, route_id: str, *, after: int = 0) -> PlaintextFinding:
        if route_id not in self._routes:
            raise ValueError(f"Unknown route {route_id}")
        observations = tuple(event for event in self.observations(after=after) if event.route_id == route_id)
        detections = tuple(event.index for event in observations if event.plaintext_canary_seen)
        if detections:
            return PlaintextFinding(route_id, ScanOutcome.PLAINTEXT_DETECTED, detections)
        outcome = ScanOutcome.NO_CANARY_OBSERVED if observations else ScanOutcome.NO_TRAFFIC
        return PlaintextFinding(route_id, outcome, tuple(event.index for event in observations))
