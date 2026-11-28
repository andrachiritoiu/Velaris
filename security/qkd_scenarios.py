"""Lab-only QKD fault injection and the PDF demo scenario (EMULATED QKD).

Everything here is for the fictional, isolated lab: faults are injected on the
emulator and every injection is audited. Availability is still MEASURED by the
KeyManager; a down-claim from a client never changes state. Reports contain
metadata only, never key bytes. Real PQC providers come from the caller.
"""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel

from security.key_manager import KeyManager
from security.key_provider import KeyManagementError, KeyProvider, KeySource
from security.policies import SecurityPolicy
from security.qkd_emulator import QKDLinkConfig

# IDs aligned with P2 topology_demo.json (v1). The emulated QKD satellite
# QKD-SAT-LEO1 (see security/qkd_topology.py) is the far endpoint of each link.
DEMO_LINKS: list[QKDLinkConfig] = [
    QKDLinkConfig(link_id="QKD-GW-FRA", endpoint_a="GW-FRA", endpoint_b="QKD-SAT-LEO1", seed=1001),
    QKDLinkConfig(link_id="QKD-GW-BTZ", endpoint_a="GW-BTZ", endpoint_b="QKD-SAT-LEO1", seed=1002),
]
DEFAULT_LINK = "QKD-GW-FRA"


class DemoClient(BaseModel):
    """One of the five PDF clients."""

    client_id: str
    name: str
    bandwidth_mbps: int
    priority: int
    policy: SecurityPolicy
    link_id: str


# All five clients share one link here because the loss scenario's narrative needs
# a single shared link; the per-client mapping comes from clients_from_topology.
def _c(cid: str, name: str, bw: int, prio: int, pol: SecurityPolicy) -> DemoClient:
    return DemoClient(client_id=cid, name=name, bandwidth_mbps=bw, priority=prio,
                      policy=pol, link_id=DEFAULT_LINK)


DEMO_CLIENTS: list[DemoClient] = [
    _c("CL-MIL", "Military Command", 20, 5, SecurityPolicy.QKD_ONLY),
    _c("CL-GOV", "Government", 25, 4, SecurityPolicy.QKD_PREFERRED),
    _c("CL-EMS", "Emergency Services", 30, 5, SecurityPolicy.QKD_PREFERRED),
    _c("CL-CI", "Critical Infrastructure", 20, 3, SecurityPolicy.PQC_ALLOWED),
    _c("CL-COM", "Commercial Services", 15, 1, SecurityPolicy.PQC_ALLOWED),
]  # total 110 Mbps


def build_demo_manager(
    pqc_provider: KeyProvider | None = None,
    clock: Callable[[], float] | None = None,
    warmup_rounds: int = 3,
) -> KeyManager:
    """KeyManager with the demo links registered and the pools pre-filled."""
    km = KeyManager(pqc_provider, clock=clock) if clock else KeyManager(pqc_provider)
    for cfg in DEMO_LINKS:
        km.register_link(cfg)
    if warmup_rounds > 0:
        km.tick(warmup_rounds)
    return km


# -- fault injection ---------------------------------------------------------
def _audit(km: KeyManager, link_id: str, fault: str, **details: str | int | bool) -> None:
    km.audit.append("fault_injected", link_id, fault=fault, **details)


def set_link_offline(km: KeyManager, link_id: str) -> None:
    km.link(link_id).online = False
    _audit(km, link_id, "link_offline")


def set_link_online(km: KeyManager, link_id: str) -> None:
    km.link(link_id).online = True
    _audit(km, link_id, "link_online")


def inject_eavesdropper(km: KeyManager, link_id: str, on: bool = True) -> None:
    km.link(link_id).eavesdropper = on
    _audit(km, link_id, "eavesdropper", on=on)


def drain_reserve(km: KeyManager, link_id: str) -> int:
    """Wipe every unused key of the link; returns the number wiped."""
    n = km.drain_reserve(link_id)
    _audit(km, link_id, "drain_reserve", keys_wiped=n)
    return n


def restore(km: KeyManager, link_id: str, refill_rounds: int = 3) -> int:
    """Online, eavesdropper off, refill the pool; returns available keys."""
    link = km.link(link_id)
    link.online = True
    link.eavesdropper = False
    km.tick(refill_rounds)
    available = km.pool_stats(link_id).available
    _audit(km, link_id, "restore", refill_rounds=refill_rounds, available=available)
    return available


# -- scenario ------------------------------------------------------------------
class ClientOutcome(BaseModel):
    client_id: str
    served: bool
    source: KeySource | None
    is_fallback: bool
    requires_new_session: bool = False
    peer_fetched: bool | None = None
    reason: str


class LinkSummary(BaseModel):
    online: bool
    eavesdropper_flag: bool
    pool_available: int
    last_abort_reason: str | None
    rounds_aborted: int
    fallback_count: int
    blocked_count: int


class StepResult(BaseModel):
    step: str
    outcomes: list[ClientOutcome]
    link_status: LinkSummary
    notes: dict[str, int | bool | str] = {}


class ScenarioReport(BaseModel):
    name: str
    steps: list[StepResult]
    audit_valid: bool
    audit_head: str


def _summary(km: KeyManager, link_id: str) -> LinkSummary:
    s = km.link_status(link_id)
    return LinkSummary(
        online=s.online, eavesdropper_flag=s.eavesdropper_flag, pool_available=s.pool.available,
        last_abort_reason=s.last_abort_reason, rounds_aborted=s.rounds_aborted,
        fallback_count=s.fallback_count, blocked_count=s.blocked_count,
    )


def run_qkd_loss_scenario(km: KeyManager, link_id: str = DEFAULT_LINK) -> ScenarioReport:
    """QKD loss / eavesdropper / recovery scenario over the five demo clients."""
    link = km.link(link_id)
    initiator, peer = link.config.endpoint_a, link.config.endpoint_b
    sessions: dict[str, str] = {}
    steps: list[StepResult] = []

    def request_all(open_sessions: bool = False) -> list[ClientOutcome]:
        out: list[ClientOutcome] = []
        for cl in DEMO_CLIENTS:
            if open_sessions:
                sessions[cl.client_id] = km.open_session(link_id, initiator, cl.policy)
            try:
                key, dec = km.request_key(sessions[cl.client_id], initiator)
            except KeyManagementError as exc:
                out.append(ClientOutcome(client_id=cl.client_id, served=False, source=None,
                                         is_fallback=False, reason=str(exc)))
                continue
            try:
                km.peer_key(link_id, key.key_id, peer, key.source, key.handshake)
                fetched = True
            except KeyManagementError:
                fetched = False
            out.append(ClientOutcome(
                client_id=cl.client_id, served=True, source=key.source,
                is_fallback=dec.is_fallback, requires_new_session=dec.requires_new_session,
                peer_fetched=fetched, reason=dec.reason))
        return out

    def add(step: str, outcomes: list[ClientOutcome], **notes: int | bool | str) -> None:
        steps.append(StepResult(step=step, outcomes=outcomes,
                                link_status=_summary(km, link_id), notes=dict(notes)))

    add("baseline", request_all(open_sessions=True))

    set_link_offline(km, link_id)
    wiped = drain_reserve(km, link_id)
    km.tick(1)  # offline round: audited abort, no keys
    add("qkd_offline_reserve_drained", request_all(), keys_wiped=wiped)

    restore(km, link_id)
    km.report_link_down(link_id, claimed_by="unauthenticated-client")
    add("unverified_down_claim", request_all(), claim_ignored=True)

    before = km.pool_stats(link_id).available
    inject_eavesdropper(km, link_id)
    results = km.tick(1)
    aborted = all(r.aborted for r in results if r.link_id == link_id)
    new_keys = km.pool_stats(link_id).available - before
    # Link deemed compromised: purge held keys so the effect is visible per client.
    wiped = drain_reserve(km, link_id)
    add("eavesdropper", request_all(), round_aborted=aborted, new_keys=new_keys, keys_wiped=wiped)

    available = restore(km, link_id)
    rekey = len(km.sessions_needing_rekey())
    add("qkd_restored", request_all(), available_keys=available, sessions_needing_rekey=rekey)

    return ScenarioReport(name="qkd_loss", steps=steps,
                          audit_valid=km.audit.verify(), audit_head=km.audit.head())
