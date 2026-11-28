"""Key-source security policies (pure functions, no I/O, no clock).

QKD is EMULATED in this project. ``decide`` takes availability MEASURED by the
key manager, never claimed by a client, and picks the key source to use.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum

from pydantic import BaseModel, ConfigDict

from security.key_provider import KeySource


class SecurityPolicy(str, Enum):
    QKD_ONLY = "QKD_ONLY"
    QKD_PREFERRED = "QKD_PREFERRED"
    PQC_ALLOWED = "PQC_ALLOWED"  # prefers PQC to save scarce QKD key budget


class Action(str, Enum):
    USE_QKD = "USE_QKD"
    USE_PQC = "USE_PQC"
    BLOCKED = "BLOCKED"


class Decision(BaseModel):
    """Outcome of a policy evaluation. Immutable."""

    model_config = ConfigDict(frozen=True)

    policy: SecurityPolicy
    source: KeySource | None
    action: Action
    is_fallback: bool
    requires_new_session: bool
    reason: str


_PREFERRED: dict[SecurityPolicy, tuple[KeySource, ...]] = {
    SecurityPolicy.QKD_ONLY: (KeySource.QKD,),
    SecurityPolicy.QKD_PREFERRED: (KeySource.QKD, KeySource.PQC),
    SecurityPolicy.PQC_ALLOWED: (KeySource.PQC, KeySource.QKD),
}
_ACTION = {KeySource.QKD: Action.USE_QKD, KeySource.PQC: Action.USE_PQC}


def preferred_sources(policy: SecurityPolicy) -> tuple[KeySource, ...]:
    """Allowed key sources for ``policy``, most preferred first."""
    return _PREFERRED[policy]


def policy_from_allowed_sources(sources: Sequence[str | KeySource]) -> SecurityPolicy:
    """Map an ordered preference list to a policy. Fails closed (ValueError)."""
    try:
        parsed = tuple(KeySource(s) for s in sources)
    except ValueError as exc:
        raise ValueError("unknown key source in allowed_key_sources") from exc
    for policy, prefs in _PREFERRED.items():
        if parsed == prefs:
            return policy
    if parsed == (KeySource.PQC,):
        return SecurityPolicy.PQC_ALLOWED
    raise ValueError(f"unsupported allowed_key_sources: {[s.value for s in parsed]}")


def decide(
    policy: SecurityPolicy,
    qkd_available: bool,
    pqc_available: bool,
    current_source: KeySource | None = None,
) -> Decision:
    """Pick the key source for ``policy`` given measured availability."""
    prefs = preferred_sources(policy)
    avail = {KeySource.QKD: qkd_available, KeySource.PQC: pqc_available}
    picked = next((s for s in prefs if avail[s]), None)
    not_allowed = current_source is not None and current_source not in prefs

    if picked is None:
        down = ", ".join(f"{s.value} unavailable" for s in prefs)
        denied = [s.value for s in KeySource if s not in prefs]
        extra = f"; fallback to {'/'.join(denied)} not permitted by policy" if denied else ""
        return Decision(
            policy=policy,
            source=None,
            action=Action.BLOCKED,
            is_fallback=False,
            requires_new_session=not_allowed,
            reason=f"{policy.value}: {down}{extra}",
        )

    fallback = picked != prefs[0]
    new_session = current_source is not None and picked != current_source
    if fallback:
        reason = f"{policy.value}: {prefs[0].value} unavailable; fallback to {picked.value} permitted by policy"
    else:
        reason = f"{policy.value}: {picked.value} is the first preference and available"
    if current_source == KeySource.QKD and picked == KeySource.PQC:
        reason += f"; downgrade QKD->PQC authorized by policy {policy.value}"
    elif current_source == KeySource.PQC and picked == KeySource.QKD:
        reason += "; upgrade PQC->QKD, new session required"
    elif not_allowed:
        reason += f"; current source {current_source.value} not allowed by policy" if current_source else ""
    return Decision(
        policy=policy,
        source=picked,
        action=_ACTION[picked],
        is_fallback=fallback,
        requires_new_session=new_session,
        reason=reason,
    )
