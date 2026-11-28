"""Tests for the read-only key status API (emulated QKD)."""

from __future__ import annotations

import base64
import hashlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

from security.key_manager import KeyManager
from security.key_provider import KeyMaterial, KeySource
from security.policies import SecurityPolicy
from security.qkd_api import create_qkd_router
from security.qkd_emulator import QKDLinkConfig


class FakePQCProvider:
    """TEST-ONLY fake PQC provider (not real ML-KEM)."""

    def __init__(self) -> None:
        self._n = 0
        self._issued: dict[str, bytes] = {}

    @property
    def source(self) -> KeySource:
        return KeySource.PQC

    def is_available(self, link_id: str) -> bool:
        return True

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        self._n += 1
        kid = f"fakepqc-{self._n}"
        self._issued[kid] = bytes([self._n]) * 32
        return KeyMaterial(key_id=kid, source=KeySource.PQC, link_id=link_id,
                           created_at=0.0, key=self._issued[kid])

    def get_key_by_id(self, link_id: str, key_id: str, requester_id: str,
                      handshake: bytes | None = None) -> KeyMaterial:
        return KeyMaterial(key_id=key_id, source=KeySource.PQC, link_id=link_id,
                           created_at=0.0, key=self._issued[key_id])


def build() -> tuple[KeyManager, TestClient]:
    mgr = KeyManager(pqc_provider=FakePQCProvider(), clock=lambda: 1000.0)
    mgr.register_link(QKDLinkConfig(link_id="L1", endpoint_a="A", endpoint_b="B", seed=7))
    mgr.tick(3)
    app = FastAPI()
    app.include_router(create_qkd_router(lambda: mgr))
    return mgr, TestClient(app)


def test_status_shape() -> None:
    mgr, c = build()
    r = c.get("/api/keys/qkd/status")
    assert r.status_code == 200
    d = r.json()
    assert d["qkd_emulated"] is True
    assert d["pqc_configured"] is True
    assert d["generated_at"] == 1000.0
    assert d["rekey_pending"] == 0
    assert d["audit_valid"] is True
    assert d["audit_head"] == mgr.audit.head()
    assert [x["link_id"] for x in d["links"]] == ["L1"]


def test_audit_limit_bounds() -> None:
    mgr, c = build()
    assert c.get("/api/keys/qkd/audit?limit=0").status_code == 422
    assert c.get("/api/keys/qkd/audit?limit=1001").status_code == 422
    r = c.get("/api/keys/qkd/audit?limit=2")
    assert r.status_code == 200
    rows = r.json()
    assert [x["seq"] for x in rows] == [len(mgr.audit.events()) - 2, len(mgr.audit.events()) - 1]
    assert len(c.get("/api/keys/qkd/audit").json()) == len(mgr.audit.events())


def test_session_id_redacted() -> None:
    mgr, c = build()
    sid = mgr.open_session("L1", "A", SecurityPolicy.QKD_PREFERRED)
    mgr.request_key(sid, "A")
    r = c.get("/api/keys/qkd/audit?limit=1000")
    assert sid not in r.text
    red = hashlib.sha256(sid.encode()).hexdigest()[:8] + "…"
    opened = [e for e in r.json() if e["event"] == "session_opened"]
    assert opened[0]["details"]["session_id"] == red
    assert opened[0]["details"]["requester_id"] == "A"


def test_no_key_leak_and_no_mutation() -> None:
    mgr, c = build()
    keys: list[bytes] = []
    for _ in range(3):
        sid = mgr.open_session("L1", "A", SecurityPolicy.QKD_PREFERRED)
        k, _d = mgr.request_key(sid, "A")
        keys.append(k.key)
        keys.append(mgr.peer_key("L1", k.key_id, "B", k.source).key)
    assert len(keys) == 6
    before = mgr.pool_stats("L1")
    head = mgr.audit.head()
    texts = [c.get("/api/keys/qkd/status").text, c.get("/api/keys/qkd/audit?limit=1000").text]
    for key in keys:
        needles = [
            key.hex(),
            base64.b64encode(key).decode(),
            base64.urlsafe_b64encode(key).decode(),
            base64.b64encode(key).decode().rstrip("="),
            base64.urlsafe_b64encode(key).decode().rstrip("="),
            repr(key.decode("latin-1")),
            key.decode("latin-1"),
        ]
        for t in texts:
            for n in needles:
                assert n not in t
    assert mgr.pool_stats("L1") == before
    assert mgr.audit.head() == head


def test_metrics_endpoint() -> None:
    from security.qkd_metrics import compute_metrics

    mgr, c = build()
    r = c.get("/api/keys/qkd/metrics")
    assert r.status_code == 200
    d = r.json()
    exp = compute_metrics(mgr)
    assert d["qkd_emulated"] is True
    assert d["audit_events"] == exp.audit_events
    assert d["links"][0]["keys_generated"] == exp.links[0].keys_generated
    assert d["links"][0]["rounds_total"] == exp.links[0].rounds_total
    assert len(c.get("/api/keys/qkd/metrics?history=2").json()["links"][0]["qber_history"]) <= 2


def test_metrics_history_bounds() -> None:
    _, c = build()
    assert c.get("/api/keys/qkd/metrics?history=0").status_code == 422
    assert c.get("/api/keys/qkd/metrics?history=501").status_code == 422


def test_does_not_shadow_p1_public_key_status() -> None:
    """P1 owns GET /api/keys/status; mounting the P5 router must not collide."""
    from fastapi import FastAPI

    mgr, _ = build()
    app = FastAPI()

    @app.get("/api/keys/status")
    def p1_status() -> dict[str, str]:
        return {"owner": "P1"}

    app.include_router(create_qkd_router(lambda: mgr))
    client = TestClient(app)
    assert client.get("/api/keys/status").json() == {"owner": "P1"}
    assert client.get("/api/keys/qkd/status").json()["qkd_emulated"] is True
    paths = [getattr(r, "path", "") for r in app.routes]
    assert paths.count("/api/keys/status") == 1
