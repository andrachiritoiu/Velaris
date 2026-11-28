"""Shared topology models for the fictional orbital continuity laboratory."""

from enum import StrEnum
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def _check_identifier(value: str) -> str:
    if not value or value != value.strip():
        raise ValueError("Identifier must be nonempty and already trimmed")
    return value


Identifier = Annotated[str, Field(strict=True, min_length=1), AfterValidator(_check_identifier)]
Nonnegative = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=0)]
Positive = Annotated[float, Field(strict=True, allow_inf_nan=False, gt=0)]
Priority = Annotated[int, Field(strict=True, ge=1, le=5)]


class ResourceStatus(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    QUARANTINED = "quarantined"
    UNKNOWN = "unknown"


class RouteSecurityStatus(StrEnum):
    UNVERIFIED = "UNVERIFIED"
    VERIFIED = "VERIFIED"
    FAILED = "FAILED"


class EncryptionType(StrEnum):
    PLAINTEXT = "plaintext"
    AES_256_GCM = "aes_256_gcm"
    UNKNOWN = "unknown"


class KeySource(StrEnum):
    QKD_EMULATED = "qkd_emulated"
    PQC = "pqc"


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", revalidate_instances="always")


class BaseResource(ContractModel):
    id: Identifier
    name: str = Field(min_length=1)
    status: ResourceStatus = ResourceStatus.UNKNOWN
    failure_domains: list[Identifier] = Field(default_factory=list)


class Satellite(BaseResource):
    capacity_mbps: Nonnegative = Field(description="Available capacity in Mbps")


class Gateway(BaseResource):
    capacity_mbps: Nonnegative = Field(description="Available capacity in Mbps")


class Terminal(BaseResource):
    pass


class SecurityPolicy(ContractModel):
    id: Identifier
    encryption_required: bool = Field(strict=True)
    authentication_required: bool = Field(strict=True)
    allowed_key_sources: list[KeySource]


class Client(ContractModel):
    id: Identifier
    priority: Priority = Field(description="Continuity priority from 1 to 5, with 5 highest")
    bandwidth_mbps: Positive = Field(description="Demand in Mbps")
    rto_seconds: Positive = Field(description="Recovery time objective in seconds")
    security_policy: SecurityPolicy


class Domain(ContractModel):
    id: Identifier
    status: ResourceStatus = ResourceStatus.UNKNOWN


class KeyProvider(ContractModel):
    id: Identifier
    source: KeySource
    status: ResourceStatus = ResourceStatus.UNKNOWN


class Route(ContractModel):
    id: Identifier
    satellite_id: Identifier
    gateway_id: Identifier
    terminal_id: Identifier
    client_id: Identifier
    capacity_mbps: Nonnegative = Field(description="Route capacity in Mbps")
    status: ResourceStatus = ResourceStatus.UNKNOWN
    security_status: RouteSecurityStatus = RouteSecurityStatus.UNVERIFIED
    encryption: EncryptionType = EncryptionType.UNKNOWN
    key_source: KeySource | None = None
    failure_domains: list[Identifier] = Field(default_factory=list)


class Topology(ContractModel):
    topology_version: Identifier
    satellites: list[Satellite]
    gateways: list[Gateway]
    terminals: list[Terminal]
    clients: list[Client]
    routes: list[Route]
    failure_domains: list[Domain]
    key_providers: list[KeyProvider]
    security_policies: list[SecurityPolicy]

    @model_validator(mode="after")
    def check_identifiers(self) -> Self:
        collections = (
            "satellites", "gateways", "terminals", "clients", "routes",
            "failure_domains", "key_providers", "security_policies",
        )
        ids = {}
        for name in collections:
            records = getattr(self, name)
            ids[name] = {record.id for record in records}
            if len(ids[name]) != len(records):
                raise ValueError(f"Duplicate identifiers in {name}")

        policies = {policy.id: policy for policy in self.security_policies}
        for client in self.clients:
            if policies.get(client.security_policy.id) != client.security_policy:
                raise ValueError("Client security policy does not match a registered policy")

        for resource in [*self.satellites, *self.gateways, *self.terminals, *self.routes]:
            if not set(resource.failure_domains) <= ids["failure_domains"]:
                raise ValueError("Unknown failure domain")

        for route in self.routes:
            references = (
                (route.satellite_id, "satellites"),
                (route.gateway_id, "gateways"),
                (route.terminal_id, "terminals"),
                (route.client_id, "clients"),
            )
            for reference, collection in references:
                if reference not in ids[collection]:
                    raise ValueError(f"Route refers to an unknown member of {collection}")
        return self
