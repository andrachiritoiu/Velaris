"""Tests for read-only QKD metrics (emulated QKD)."""

from __future__ import annotations

import itertools
import re

from security.key_manager import KeyManager
from security.key_provider import KeyMaterial, KeySource
from security.qkd_metrics import compute_metrics
from security.qkd_scenarios import DEFAULT_LINK, build_demo_manager, run_qkd_loss_scenario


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


def scenario_km() -> KeyManager:
    counter = itertools.count()
    km = build_demo_manager(FakePQCProvider(), clock=lambda: float(next(counter)))
    run_qkd_loss_scenario(km)
    return km


def test_metrics_match_audit() -> None:
    km = scenario_km()
    m = compute_metrics(km)
    lm = next(x for x in m.links if x.link_id == DEFAULT_LINK)
    ev = [e for e in km.audit.events() if e.link_id == DEFAULT_LINK]
    issued = [e.details_dict() for e in ev if e.event == "key_issued"]
    assert m.qkd_emulated is True and m.audit_valid is True
    assert m.audit_events == len(km.audit.events())
    assert lm.fallbacks == sum(1 for d in issued if d["is_fallback"] is True) > 0
    assert lm.keys_issued_qkd + lm.keys_issued_pqc == len(issued)
    assert lm.keys_issued_qkd == sum(1 for d in issued if d["source"] == "QKD") > 0
    assert lm.keys_issued_pqc == sum(1 for d in issued if d["source"] == "PQC") > 0
    assert lm.keys_fetched == sum(1 for e in ev if e.event == "key_fetched")
    assert lm.rounds_total == sum(1 for e in ev if e.event == "qkd_round")
    assert lm.rounds_aborted == sum(lm.abort_reasons.values())
    assert "qber_above_threshold" in lm.abort_reasons
    assert "link_offline" in lm.abort_reasons
    assert lm.eavesdropper_alerts == lm.abort_reasons["qber_above_threshold"]
    assert lm.unverified_claims_ignored == 1
    assert lm.key_bits_generated == lm.keys_generated * 256
    assert lm.key_rate_bps is not None and lm.key_rate_bps > 0
    assert lm.mean_qber_ok is not None


def test_time_to_fallback_and_history() -> None:
    km = scenario_km()
    lm = next(x for x in compute_metrics(km, history=5).links if x.link_id == DEFAULT_LINK)
    assert lm.time_to_fallback_s is not None and lm.time_to_fallback_s > 0
    assert len(lm.qber_history) <= 5


def test_no_fallback_gives_none() -> None:
    km = build_demo_manager(FakePQCProvider())
    assert all(x.time_to_fallback_s is None and x.fallbacks == 0
               for x in compute_metrics(km).links)


def test_read_only() -> None:
    km = scenario_km()
    n, head = len(km.audit.events()), km.audit.head()
    stats = [km.pool_stats(x.link_id) for x in km.status()]
    compute_metrics(km)
    assert len(km.audit.events()) == n and km.audit.head() == head
    assert [km.pool_stats(x.link_id) for x in km.status()] == stats


def test_no_key_tokens() -> None:
    km = build_demo_manager(FakePQCProvider())
    link = km.link(DEFAULT_LINK).config
    sid = km.open_session(DEFAULT_LINK, link.endpoint_a, next(iter(__import__("security.qkd_scenarios", fromlist=["x"]).DEMO_CLIENTS)).policy)
    key, _ = km.request_key(sid, link.endpoint_a)
    js = compute_metrics(km).model_dump_json()
    assert key.key.hex() not in js
    assert not re.search(r"[0-9a-f]{64}", js)
