"""Inputs, decisions, and read-only observations exposed by the lab."""

from dataclasses import dataclass, field
from enum import StrEnum


class ComponentKind(StrEnum):
    SATELLITE = "satellite"
    GATEWAY = "gateway"
    TERMINAL = "terminal"


class KeySource(StrEnum):
    QKD_EMULATED = "QKD_EMULATED"
    PQC = "PQC"


class IncidentKind(StrEnum):
    SATELLITE_LOSS = "SATELLITE_LOSS"
    GATEWAY_QUARANTINE = "GATEWAY_QUARANTINE"
    COMPONENT_RESTORED = "COMPONENT_RESTORED"
    DOMAIN_DOWN = "DOMAIN_DOWN"
    DOMAIN_RESTORED = "DOMAIN_RESTORED"
    QKD_LINK_DOWN = "QKD_LINK_DOWN"
    QKD_LINK_UP = "QKD_LINK_UP"
    QKD_KEYS_EXHAUSTED = "QKD_KEYS_EXHAUSTED"
    QKD_KEYS_PROVISIONED = "QKD_KEYS_PROVISIONED"
    PEER_TRUST_REVOKED = "PEER_TRUST_REVOKED"


class RouteState(StrEnum):
    INACTIVE = "INACTIVE"
    PLAINTEXT = "PLAINTEXT"
    UNVERIFIED = "UNVERIFIED"
    BLOCKED = "BLOCKED"


class BlockReason(StrEnum):
    STALE_PLAN = "STALE_PLAN"
    ROUTE_UNAVAILABLE = "ROUTE_UNAVAILABLE"
    POLICY_FORBIDS_SOURCE = "POLICY_FORBIDS_SOURCE"
    QKD_KEY_UNAVAILABLE = "QKD_KEY_UNAVAILABLE"
    CAPACITY_EXCEEDED = "CAPACITY_EXCEEDED"
    PEER_AUTHENTICATION_FAILED = "PEER_AUTHENTICATION_FAILED"
    CRYPTO_UNAVAILABLE = "CRYPTO_UNAVAILABLE"


class ReceiverOutcome(StrEnum):
    ACCEPTED = "ACCEPTED"
    PLAINTEXT_CANARY = "PLAINTEXT_CANARY"
    ROUTE_UNAVAILABLE = "ROUTE_UNAVAILABLE"
    SESSION_MISMATCH = "SESSION_MISMATCH"
    INVALID_FRAME = "INVALID_FRAME"
    REPLAY_REJECTED = "REPLAY_REJECTED"


class ScanOutcome(StrEnum):
    PLAINTEXT_DETECTED = "PLAINTEXT_DETECTED"
    NO_CANARY_OBSERVED = "NO_CANARY_OBSERVED"
    NO_TRAFFIC = "NO_TRAFFIC"


@dataclass(frozen=True, slots=True)
class SecurityPolicy:
    # Membership authorizes a source. Tuple order sets the preference.
    key_sources: tuple[KeySource, ...]
    allow_cached_qkd: bool = True

    def __post_init__(self) -> None:
        if any(not isinstance(source, KeySource) for source in self.key_sources):
            raise ValueError("A policy requires recognized key sources")
        if len(self.key_sources) != len(set(self.key_sources)):
            raise ValueError("Policy sources must be unique")


@dataclass(frozen=True, slots=True)
class Component:
    id: str
    kind: ComponentKind
    capacity_mbps: float
    failure_domains: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Client:
    id: str
    bandwidth_mbps: float
    priority: int
    rto_seconds: float
    policy: SecurityPolicy


@dataclass(frozen=True, slots=True)
class Route:
    id: str
    client_id: str
    satellite_id: str
    gateway_id: str
    terminal_id: str
    capacity_mbps: float | None = None
    failure_domains: tuple[str, ...] = ()

    @property
    def path(self) -> tuple[str, str, str]:
        return self.satellite_id, self.gateway_id, self.terminal_id

    @property
    def peers(self) -> tuple[str, str]:
        return f"satellite:{self.satellite_id}", f"client:{self.client_id}"


@dataclass(frozen=True, slots=True)
class Topology:
    version: str
    components: tuple[Component, ...]
    clients: tuple[Client, ...]
    routes: tuple[Route, ...]


@dataclass(frozen=True, slots=True)
class Incident:
    kind: IncidentKind
    target_id: str | None = None


@dataclass(frozen=True, slots=True)
class RunContext:
    run_id: str
    topology_version: str
    incident_epoch: int


@dataclass(frozen=True, slots=True)
class IncidentEvent:
    index: int
    timestamp: float
    context: RunContext
    incident: Incident
    affected_route_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AllocationRequest:
    route_id: str
    key_source: KeySource | None = None
    rotate: bool = False


@dataclass(frozen=True, slots=True)
class RecoveryPlan:
    execution_id: str
    context: RunContext
    requests: tuple[AllocationRequest, ...]


@dataclass(frozen=True, slots=True)
class AllocationResult:
    route_id: str
    state: RouteState
    key_source: KeySource | None = None
    session_id: str | None = None
    reason: BlockReason | None = None


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    execution_id: str
    context: RunContext
    allocations: tuple[AllocationResult, ...]


@dataclass(frozen=True, slots=True)
class RouteCrypto:
    route_id: str
    client_id: str
    path: tuple[str, ...]
    peers: tuple[str, str]
    failure_domains: tuple[str, ...]
    state: RouteState
    policy_sources_in_order: tuple[KeySource, ...]
    eligible_sources: tuple[KeySource, ...]
    active_source: KeySource | None
    session_id: str | None
    data_cipher: str | None
    key_establishment: str | None
    peer_authentication: str | None
    key_derivation: str | None
    reason: BlockReason | None


@dataclass(frozen=True, slots=True)
class CryptoMap:
    context: RunContext
    qkd_link_up: bool | None
    qkd_keys_available: int | None
    routes: tuple[RouteCrypto, ...]


@dataclass(frozen=True, slots=True)
class Frame:
    route_id: str
    probe_id: str
    session_id: str | None
    sequence: int
    body: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class FrameObservation:
    index: int
    timestamp: float
    context: RunContext
    route_id: str
    probe_id: str
    delivery_id: str
    session_id: str | None
    sequence: int
    component_id: str
    frame_digest: str
    frame_size: int
    plaintext_canary_seen: bool


@dataclass(frozen=True, slots=True)
class ReceiverVerdict:
    index: int
    timestamp: float
    context: RunContext
    route_id: str
    probe_id: str
    delivery_id: str
    session_id: str | None
    sequence: int
    receiver_id: str
    outcome: ReceiverOutcome
    payload_digest: str | None = None


LabEvent = IncidentEvent | FrameObservation | ReceiverVerdict


@dataclass(frozen=True, slots=True)
class PlaintextFinding:
    route_id: str
    outcome: ScanOutcome
    observation_indices: tuple[int, ...]
