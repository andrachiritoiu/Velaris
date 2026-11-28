"""Read-only key status API (router factory; P1 mounts it).

QKD is EMULATED: ``qkd_emulated`` is always True so the UI labels it so.
No endpoint returns key bytes or mutates state. Session ids are bearer-like
handles, so they are redacted in audit output; the audit HMAC key never leaves
the AuditLog.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from security.key_manager import KeyManager, LinkStatus
from security.qkd_metrics import QKDMetrics, compute_metrics


class KeysStatusResponse(BaseModel):
    generated_at: float
    qkd_emulated: bool = True
    links: list[LinkStatus]
    pqc_configured: bool
    rekey_pending: int
    audit_valid: bool
    audit_head: str


class AuditEventOut(BaseModel):
    seq: int
    ts: float
    event: str
    link_id: str | None
    details: dict[str, Any]
    hash: str


def _redact(details: dict[str, Any]) -> dict[str, Any]:
    out = dict(details)
    sid = out.get("session_id")
    if sid is not None:
        out["session_id"] = hashlib.sha256(str(sid).encode()).hexdigest()[:8] + "…"
    return out


def create_qkd_router(get_manager: Callable[[], KeyManager]) -> APIRouter:
    """Build the read-only router; ``get_manager`` is a FastAPI dependency."""
    # P1 owns the public GET /api/keys/status; P5 detail routes live under /api/keys/qkd.
    router = APIRouter(prefix="/api/keys/qkd", tags=["qkd"])

    @router.get("/status", response_model=KeysStatusResponse)
    def keys_status(mgr: KeyManager = Depends(get_manager)) -> KeysStatusResponse:  # noqa: B008
        clock: Callable[[], float] = mgr.clock
        return KeysStatusResponse(
            generated_at=clock(),
            qkd_emulated=True,
            links=mgr.status(),
            pqc_configured=mgr.pqc_configured,
            rekey_pending=len(mgr.sessions_needing_rekey()),
            audit_valid=mgr.audit.verify(),
            audit_head=mgr.audit.head(),
        )

    @router.get("/audit", response_model=list[AuditEventOut])
    def keys_audit(
        limit: int = Query(100, ge=1, le=1000),
        mgr: KeyManager = Depends(get_manager),  # noqa: B008
    ) -> list[AuditEventOut]:
        return [
            AuditEventOut(
                seq=e.seq, ts=e.ts, event=e.event, link_id=e.link_id,
                details=_redact(e.details_dict()), hash=e.hash,
            )
            for e in mgr.audit.events()[-limit:]
        ]

    @router.get("/metrics", response_model=QKDMetrics)
    def keys_metrics(
        history: int = Query(50, ge=1, le=500),
        mgr: KeyManager = Depends(get_manager),  # noqa: B008
    ) -> QKDMetrics:
        return compute_metrics(mgr, history)

    return router
