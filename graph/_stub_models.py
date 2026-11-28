"""PROVISIONAL wire models (P2 proposal until P1 publishes the shared schema).

Field names follow the contract on page 11 of the technical plan. Fields marked
EXT are P2 extensions requested from P1. Do NOT import this module directly:
import from ``graph.models``.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from graph.constants import (
    DataLabel, Encryption, FindingType, IncidentType, KeySource, LinkType, RouteStatus,
    SecurityStatus, Severity,
)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class ClientSecurityPolicy(_Frozen):
    encryption_required: bool = True
    authentication_required: bool = True
    allowed_key_sources: tuple[KeySource, ...]


class Client(_Frozen):
    id: str
    priority: int = Field(ge=1, le=5)
    bandwidth_mbps: float = Field(gt=0)
    rto_seconds: int = Field(gt=0)
    security_policy: ClientSecurityPolicy
    name: str = ""  # EXT


class Satellite(_Frozen):
    id: str
    capacity_mbps: float = Field(gt=0)            # EXT
    failure_domains: tuple[str, ...] = ()          # EXT
    orbit: str = "GEO"                             # EXT (display)
    slot_deg: float | None = None                  # EXT (display)


class Gateway(_Frozen):
    id: str
    capacity_mbps: float = Field(gt=0)             # EXT
    failure_domains: tuple[str, ...] = ()          # EXT
    lat: float                                     # EXT
    lon: float                                     # EXT
    timing_site_id: str | None = None              # EXT
    supported_key_sources: tuple[KeySource, ...]   # EXT
    qkd_link_id: str | None = None                 # EXT: P5 link id used by security.qkd_eligibility
    name: str = ""


class Terminal(_Frozen):
    id: str
    client_id: str                                 # EXT
    failure_domains: tuple[str, ...] = ()          # EXT
    supported_key_sources: tuple[KeySource, ...]   # EXT


class Link(_Frozen):  # EXT: routes are derived from links
    id: str
    source: str = Field(alias="from")
    target: str = Field(alias="to")
    type: LinkType
    encryption: Encryption = Encryption.CLASSICAL


class FailureDomain(_Frozen):  # EXT
    id: str
    kind: str  # power | site | timing | orbit
    description: str = ""


class TimingSite(_Frozen):  # EXT
    id: str
    lat: float
    lon: float
    receiver: str = "GNSS timing receiver (fictional)"
    failure_domain: str


class Topology(_Frozen):
    version: int = 1
    satellites: tuple[Satellite, ...]
    gateways: tuple[Gateway, ...]
    terminals: tuple[Terminal, ...]
    clients: tuple[Client, ...]
    links: tuple[Link, ...]                        # EXT
    failure_domains: tuple[FailureDomain, ...] = ()
    timing_sites: tuple[TimingSite, ...] = ()      # EXT
    key_providers: tuple[str, ...] = ()            # contract field; owned by P5, unused by P2
    security_policies: tuple[str, ...] = ()        # contract field; unused by P2


class Route(_Frozen):  # exactly the contract fields
    id: str
    satellite_id: str
    gateway_id: str
    terminal_id: str
    client_id: str
    capacity_mbps: float
    status: RouteStatus
    security_status: SecurityStatus
    encryption: Encryption
    key_source: KeySource | None
    failure_domains: tuple[str, ...]


class Finding(_Frozen):
    route_id: str | None          # None for client-level findings
    finding: FindingType
    severity: Severity
    observed_encryption: Encryption | None = None
    recommended_encryption: Encryption | None = None
    recommended_key_source: KeySource | None = None
    status: str = "OPEN"
    # EXT (client-level redundancy findings)
    client_id: str | None = None
    route_ids: tuple[str, ...] = ()
    cut_domains: tuple[tuple[str, ...], ...] = ()  # each minimal cut, sorted
    apparent_redundancy: int = 0                   # number of routes
    effective_redundancy: int = 0                  # min hitting-set size
    message: str = ""


class Incident(_Frozen):
    id: str
    type: IncidentType
    target: str
    label: DataLabel = DataLabel.SIMULATED
    note: str = ""
