"""P2-owned types (not part of P1's schema): network state and route evaluation."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from graph.constants import (
    DataLabel, Encryption, KeySource, NodeStatus, Reason, RouteStatus, TimingStatus, Verification,
)
from graph.models import Incident, Topology


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DataIssue(_Frozen):
    code: str      # DANGLING_REF | DUPLICATE_ID | MISSING_FAILURE_DOMAINS | UNKNOWN_DOMAIN | ...
    subject: str   # offending id
    message: str


class TimingAssessment(_Frozen):
    """Verdict for one timing site (produced by space.galileo)."""
    timing_site_id: str
    status: TimingStatus
    usable_svs: int | None
    reason: str
    label: DataLabel
    data_epoch: str | None = None   # ISO UTC of the navigation data used
    source_sha256: str | None = None


class NetworkState(_Frozen):
    """Immutable snapshot. Pure functions return a NEW state; never mutate."""
    topology: Topology
    version: int
    node_status: dict[str, NodeStatus]        # every sat/gw/terminal/client id
    lost_domains: frozenset[str] = frozenset()   # declared failure domains lost
    timing: tuple[TimingAssessment, ...] = ()
    events: tuple[Incident, ...] = ()


class RejectReason(_Frozen):
    code: Reason
    subject: str | None = None   # node / domain / timing site id


class EligibleRoute(_Frozen):
    route_id: str
    client_id: str
    satellite_id: str
    gateway_id: str
    terminal_id: str
    capacity_mbps: float
    status: RouteStatus                       # UP or DEGRADED (when exclude_degraded=False)
    verification: Verification
    encryption: Encryption
    supported_key_sources: tuple[KeySource, ...]  # endpoints ∩ client policy ∩ available
    qkd_link_id: str | None


class RejectedRoute(_Frozen):
    route_id: str
    client_id: str
    status: RouteStatus
    reasons: tuple[RejectReason, ...]         # sorted by REASON_PRECEDENCE


class RouteEvaluation(_Frozen):
    topology_version: int
    exclude_degraded: bool = True
    available_key_sources: tuple[KeySource, ...]
    eligible: tuple[EligibleRoute, ...]       # sorted by route_id
    rejected: tuple[RejectedRoute, ...]       # sorted by route_id


class CapacitySummary(_Frozen):
    satellites_up_mbps: float                 # satellites UP with >=1 usable feeder gateway
    gateways_up_mbps: float                   # sum over gateways UP (DEGRADED counted only if not excluded)
    max_deliverable_mbps: float               # max-flow gateways -> satellites
    satellite_capacity: dict[str, float]      # id -> capacity, usable nodes only
    gateway_capacity: dict[str, float]
