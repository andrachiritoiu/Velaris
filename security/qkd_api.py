"""Read-only key status API (router factory; P1 mounts it).

QKD is EMULATED: ``qkd_emulated`` is always True so the UI labels it so.
No endpoint returns key bytes or mutates state. Session ids are bearer-like
handles, so they are redacted in audit output; the audit HMAC key never leaves
the AuditLog.
"""

from __future__ import annotations

import hashlib
import inspect
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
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


RunManagerResolver = Callable[[Request, str], "KeyManager | None | Awaitable[KeyManager | None]"]


def create_qkd_router(
    get_manager: Callable[..., Any],
    *,
    get_run_manager: RunManagerResolver | None = None,
) -> APIRouter:
    """Build the read-only router.

    ``get_manager`` is a FastAPI dependency returning the app-wide KeyManager.
    ``get_run_manager(request, run_id)`` (sync or async, optional) returns the
    KeyManager that serves one lab run, or None if the run is unknown. Every
    route accepts ``?run_id=``: without it the app-wide manager is used; with it
    the run's manager is used, and an unknown run (or no resolver) gives 404.
    The ``run_id`` query parameter appears in OpenAPI only when a resolver is
    given, so mounting without one keeps the existing API contract unchanged.
    """
    # P1 owns the public GET /api/keys/status; P5 detail routes live under /api/keys/qkd.
    router = APIRouter(prefix="/api/keys/qkd", tags=["qkd"])

    async def resolve_run_manager(
        request: Request,
        run_id: str | None = Query(None, min_length=1, max_length=128),
        default: KeyManager = Depends(get_manager),  # noqa: B008
    ) -> KeyManager:
        if run_id is None:
            return default
        found: Any = get_run_manager(request, run_id) if get_run_manager is not None else None
        if inspect.isawaitable(found):
            found = await found
        if not isinstance(found, KeyManager):
            raise HTTPException(status_code=404, detail="No QKD key manager for this run")
        return found

    async def resolve_default_manager(
        request: Request,
        default: KeyManager = Depends(get_manager),  # noqa: B008
    ) -> KeyManager:
        # Without a resolver the OpenAPI contract stays unchanged (no run_id
        # parameter), but a run-scoped request must not silently get app-wide data.
        if "run_id" in request.query_params:
            raise HTTPException(status_code=404, detail="No QKD key manager for this run")
        return default

    resolve_manager = resolve_run_manager if get_run_manager is not None else resolve_default_manager

    @router.get("/status", response_model=KeysStatusResponse)
    def keys_status(mgr: KeyManager = Depends(resolve_manager)) -> KeysStatusResponse:  # noqa: B008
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
        mgr: KeyManager = Depends(resolve_manager),  # noqa: B008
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
        mgr: KeyManager = Depends(resolve_manager),  # noqa: B008
    ) -> QKDMetrics:
        return compute_metrics(mgr, history)

    return router
