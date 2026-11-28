"""P2 vocabulary. All enums used by graph/ and space/ live here.

KeySource is P5's enum (security/key_provider.py), re-exported so the whole
project shares one vocabulary for key sources.
"""

from __future__ import annotations

from enum import Enum

from security.key_provider import KeySource

__all__ = [
    "KeySource", "NodeKind", "LinkType", "Encryption", "SecurityStatus", "NodeStatus",
    "RouteStatus", "Verification", "Reason", "REASON_PRECEDENCE", "FindingType", "Severity",
    "IncidentType", "DataLabel", "TimingStatus", "NODE_DOMAIN_PREFIX",
]

NODE_DOMAIN_PREFIX = "NODE:"  # implicit failure domain of every node: "NODE:<id>"


class NodeKind(str, Enum):
    SATELLITE = "SATELLITE"
    GATEWAY = "GATEWAY"
    TERMINAL = "TERMINAL"
    CLIENT = "CLIENT"


class LinkType(str, Enum):
    FEEDER = "FEEDER"        # gateway -> satellite
    USER_BEAM = "USER_BEAM"  # satellite -> terminal
    ACCESS = "ACCESS"        # terminal -> client


class Encryption(str, Enum):  # vocabulary owned by P6; placeholder values
    NONE = "NONE"
    CLASSICAL = "CLASSICAL"
    AES_256_GCM = "AES_256_GCM"


class SecurityStatus(str, Enum):
    UNPROTECTED = "UNPROTECTED"  # some link on the route is plaintext
    CLASSICAL = "CLASSICAL"      # encrypted, classical key exchange
    PROTECTED = "PROTECTED"      # AES-256-GCM with QKD/PQC keys (set by P6)


class NodeStatus(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    QUARANTINED = "QUARANTINED"
    DEGRADED = "DEGRADED"


class RouteStatus(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    EXCLUDED = "EXCLUDED"
    DEGRADED = "DEGRADED"


class Verification(str, Enum):  # owned by P6 (validation); P2 only sets UNVERIFIED
    UNVERIFIED = "UNVERIFIED"
    VERIFIED = "VERIFIED"


class Reason(str, Enum):
    NODE_DOWN = "NODE_DOWN"
    NODE_QUARANTINED = "NODE_QUARANTINED"
    DOMAIN_LOST = "DOMAIN_LOST"
    TIMING_UNVERIFIED = "TIMING_UNVERIFIED"
    TIMING_UNKNOWN = "TIMING_UNKNOWN"
    KEY_SOURCE_UNAVAILABLE = "KEY_SOURCE_UNAVAILABLE"  # policy allows only sources that are offline
    NO_SHARED_KEY_SOURCE = "NO_SHARED_KEY_SOURCE"      # endpoints do not support any allowed source


# Lower index = more important. DOWN > EXCLUDED > DEGRADED > POLICY.
REASON_PRECEDENCE: tuple[Reason, ...] = (
    Reason.NODE_DOWN,
    Reason.DOMAIN_LOST,
    Reason.NODE_QUARANTINED,
    Reason.TIMING_UNVERIFIED,
    Reason.TIMING_UNKNOWN,
    Reason.NO_SHARED_KEY_SOURCE,
    Reason.KEY_SOURCE_UNAVAILABLE,
)


class FindingType(str, Enum):
    NO_ROUTE = "NO_ROUTE"
    SINGLE_ROUTE = "SINGLE_ROUTE"
    SPOF = "SPOF"
    FALSE_REDUNDANCY = "FALSE_REDUNDANCY"
    DATA_GAP = "DATA_GAP"


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"


class IncidentType(str, Enum):
    SATELLITE_LOSS = "SATELLITE_LOSS"            # target: satellite id -> DOWN
    GATEWAY_COMPROMISED = "GATEWAY_COMPROMISED"  # target: gateway id -> QUARANTINED
    FAILURE_DOMAIN_LOSS = "FAILURE_DOMAIN_LOSS"  # target: failure domain id -> nodes DOWN
    TIMING_DEGRADED = "TIMING_DEGRADED"          # target: timing site id -> its gateways DEGRADED
    NODE_RESTORED = "NODE_RESTORED"              # target: node id -> UP


class DataLabel(str, Enum):
    REAL_RECORDED = "REAL_RECORDED"
    SIMULATED = "SIMULATED"


class TimingStatus(str, Enum):
    VERIFIED = "VERIFIED"
    DEGRADED = "DEGRADED"
    UNKNOWN = "UNKNOWN"
