"""Read-only route eligibility and key budgets for the optimizer (P3).

QKD is EMULATED. Nothing here consumes, reserves or returns keys: only counters
and measured availability from the KeyManager are read, so results never
contain secrets.

Budget caveat: several QKD_ONLY routes can share ONE link, and every served
session consumes keys from that link's pool. ``eligible`` only says the link
has keys NOW; P3 must use ``key_budgets`` (``available``, ``keys_per_round``)
to cap how many sessions it allocates per link.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from pydantic import BaseModel, ConfigDict

from security.key_manager import KeyManager
from security.key_provider import KeySource, KeyUnavailable
from security.policies import SecurityPolicy, decide, policy_from_allowed_sources


class RouteEligibility(BaseModel):
    """Whether a route can get a key under its policy. Immutable, no secrets."""

    model_config = ConfigDict(frozen=True)

    route_id: str | None
    link_id: str | None
    policy: SecurityPolicy | None  # None when the input policy was invalid
    eligible: bool
    key_source: KeySource | None
    is_fallback: bool
    qkd_keys_available: int
    reason: str


class KeyBudget(BaseModel):
    """Per-link key budget (counters only)."""

    link_id: str
    online: bool
    available: int
    reserved: int
    keys_per_round: float
    last_qber: float | None


def route_eligibility(
    km: KeyManager,
    link_id: str | None,
    policy: SecurityPolicy | Sequence[str],
    route_id: str | None = None,
) -> RouteEligibility:
    """Evaluate one route without touching the key pool.

    ``link_id`` None means the route has no QKD link (QKD unavailable).
    """
    if isinstance(policy, SecurityPolicy):
        pol = policy
    else:
        try:
            pol = policy_from_allowed_sources(policy)
        except ValueError as exc:
            return RouteEligibility(
                route_id=route_id, link_id=link_id, policy=None,
                eligible=False, key_source=None, is_fallback=False,
                qkd_keys_available=0, reason=f"invalid policy: {exc}",
            )

    def result(eligible: bool, src: KeySource | None, fb: bool, n: int, why: str) -> RouteEligibility:
        return RouteEligibility(
            route_id=route_id, link_id=link_id, policy=pol, eligible=eligible,
            key_source=src, is_fallback=fb, qkd_keys_available=n, reason=why,
        )

    keys = 0
    qkd_up = False
    if link_id is not None:
        try:
            keys = km.pool_stats(link_id).available
        except KeyUnavailable:
            return result(False, None, False, 0, "unknown QKD link")
        qkd_up = km.qkd_available(link_id)
    pqc_up = km.pqc_available(link_id if link_id is not None else "")
    d = decide(pol, qkd_up, pqc_up, None)
    reason = d.reason if link_id is not None else f"no QKD link on route; {d.reason}"
    return result(d.source is not None, d.source, d.is_fallback, keys, reason)


def eligible_routes(
    km: KeyManager,
    routes: Iterable[tuple[str, str | None, SecurityPolicy | Sequence[str]]],
) -> list[RouteEligibility]:
    """Evaluate (route_id, link_id, policy) tuples, preserving order."""
    return [route_eligibility(km, lid, pol, rid) for rid, lid, pol in routes]


def key_budgets(km: KeyManager) -> dict[str, KeyBudget]:
    """Per-link budgets from ``km.status()``; use to cap allocations per link."""
    out: dict[str, KeyBudget] = {}
    for s in km.status():
        good_rounds = max(1, s.rounds_total - s.rounds_aborted)
        out[s.link_id] = KeyBudget(
            link_id=s.link_id, online=s.online, available=s.pool.available,
            reserved=s.pool.reserved, keys_per_round=s.keys_generated_total / good_rounds,
            last_qber=s.last_qber,
        )
    return out


def unavailable_qkd_links(km: KeyManager) -> frozenset[str]:
    """QKD link ids on which the manager cannot deliver a QKD key right now.

    Feeds P2's ``evaluate_routes(..., unavailable_qkd_links=...)`` so QKD is
    removed only from routes through the affected gateways. A link counts as
    unavailable when its pool has no usable key, regardless of why (link
    offline with the reserve drained, eavesdropper aborts, exhaustion). A link
    that is offline but still has reserve keys stays available. Read-only:
    never reserves or consumes keys.
    """
    return frozenset(st.link_id for st in km.status() if not km.qkd_available(st.link_id))
