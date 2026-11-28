"""QKD metrics derived read-only from the audit log and link status (EMULATED QKD).

Never mutates state and never touches key bytes: only audit events and counters.
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import BaseModel

from security.key_manager import KeyManager
from security.key_provider import KeySource

KEY_BITS = 256
_LOSS_ABORTS = {"link_offline", "qber_above_threshold"}
_LOSS_FAULTS = {"offline", "link_offline", "drain_reserve"}


class QberPoint(BaseModel):
    ts: float
    round_id: int | None
    qber: float | None
    aborted: bool


class LinkMetrics(BaseModel):
    link_id: str
    rounds_total: int
    rounds_aborted: int
    abort_reasons: dict[str, int]
    qber_history: list[QberPoint]
    mean_qber_ok: float | None
    keys_generated: int
    keys_issued_qkd: int
    keys_issued_pqc: int
    keys_fetched: int
    fallbacks: int
    downgrades: int
    blocked: int
    key_bits_generated: int
    key_rate_bps: float | None
    time_to_fallback_s: float | None
    eavesdropper_alerts: int
    auth_failures: int
    unverified_claims_ignored: int


class QKDMetrics(BaseModel):
    generated_at: float
    qkd_emulated: bool = True
    links: list[LinkMetrics]
    audit_valid: bool
    audit_events: int


def _is_loss_fault(d: Mapping[str, object]) -> bool:
    fault = d.get("fault")
    if fault in _LOSS_FAULTS:
        return True
    return fault == "eavesdropper" and d.get("on") is not False


def compute_metrics(km: KeyManager, history: int = 50) -> QKDMetrics:
    """Aggregate per-link metrics from ``km.audit.events()`` and ``km.status()``."""
    events = km.audit.events()
    links: list[LinkMetrics] = []
    for st in km.status():
        pts: list[QberPoint] = []
        reasons: dict[str, int] = {}
        ok_q: list[float] = []
        ts_rounds: list[float] = []
        n = dict(qkd=0, pqc=0, fetched=0, fallbacks=0, downgrades=0, alerts=0,
                 auth=0, claims=0, generated=0, rounds=0, aborted=0)
        loss_ts: float | None = None
        fb_ts: float | None = None
        for e in events:
            if e.link_id != st.link_id:
                continue
            d = e.details_dict()
            if e.event == "qkd_round":
                aborted = bool(d.get("aborted"))
                reason = d.get("abort_reason")
                q = d.get("qber")
                qber = float(q) if isinstance(q, (int, float)) else None
                rid = d.get("round_id")
                pts.append(QberPoint(ts=e.ts, round_id=rid if isinstance(rid, int) else None,
                                     qber=qber, aborted=aborted))
                ts_rounds.append(e.ts)
                n["rounds"] += 1
                ka = d.get("keys_added")
                n["generated"] += ka if isinstance(ka, int) else 0
                if aborted:
                    n["aborted"] += 1
                    r = str(reason)
                    reasons[r] = reasons.get(r, 0) + 1
                    if r == "auth_failed":
                        n["auth"] += 1
                    if r in _LOSS_ABORTS and loss_ts is None:
                        loss_ts = e.ts
                elif qber is not None:
                    ok_q.append(qber)
            elif e.event == "fault_injected":
                if loss_ts is None and _is_loss_fault(d):
                    loss_ts = e.ts
            elif e.event == "key_issued":
                n["qkd" if d.get("source") == KeySource.QKD.value else "pqc"] += 1
                if d.get("is_fallback") is True:
                    n["fallbacks"] += 1
                    if fb_ts is None and loss_ts is not None:
                        fb_ts = e.ts
            elif e.event == "key_fetched":
                n["fetched"] += 1
            elif e.event == "session_source_changed" and d.get("downgrade") is True:
                n["downgrades"] += 1
            elif e.event == "eavesdropper_suspected":
                n["alerts"] += 1
            elif e.event == "unverified_claim_ignored":
                n["claims"] += 1
        bits = n["generated"] * KEY_BITS
        span = ts_rounds[-1] - ts_rounds[0] if len(ts_rounds) > 1 else 0.0
        links.append(LinkMetrics(
            link_id=st.link_id, rounds_total=st.rounds_total, rounds_aborted=st.rounds_aborted,
            abort_reasons=reasons, qber_history=pts[-history:] if history > 0 else [],
            mean_qber_ok=sum(ok_q) / len(ok_q) if ok_q else None,
            keys_generated=n["generated"], keys_issued_qkd=n["qkd"], keys_issued_pqc=n["pqc"],
            keys_fetched=n["fetched"], fallbacks=n["fallbacks"], downgrades=n["downgrades"],
            blocked=st.blocked_count, key_bits_generated=bits,
            key_rate_bps=bits / span if span > 0 else None,
            time_to_fallback_s=(fb_ts - loss_ts) if fb_ts is not None and loss_ts is not None else None,
            eavesdropper_alerts=n["alerts"], auth_failures=n["auth"],
            unverified_claims_ignored=n["claims"],
        ))
    return QKDMetrics(generated_at=km.clock(), qkd_emulated=True, links=links,
                      audit_valid=km.audit.verify(), audit_events=len(events))
