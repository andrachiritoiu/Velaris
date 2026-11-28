"""Tests for the KeyManager (emulated QKD)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from security.key_manager import AuditLog, KeyManager
from security.key_provider import (
    DowngradeBlocked,
    KeyExhausted,
    KeyMaterial,
    KeyNotFound,
    KeySource,
    KeyUnavailable,
    PolicyViolation,
)
from security.policies import SecurityPolicy
from security.qkd_channel import ChannelModel, DecoyConfig
from security.qkd_emulator import QKDLinkConfig


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class FakePQCProvider:
    """TEST-ONLY fake PQC provider (not real ML-KEM)."""

    def __init__(self) -> None:
        self.up = True
        self._n = 0
        self._issued: dict[str, bytes] = {}

    @property
    def source(self) -> KeySource:
        return KeySource.PQC

    def is_available(self, link_id: str) -> bool:
        return self.up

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


def mk(pqc: bool = True) -> tuple[KeyManager, Clock, FakePQCProvider]:
    clk = Clock()
    fake = FakePQCProvider()
    km = KeyManager(fake if pqc else None, clock=clk)
    km.register_link(QKDLinkConfig(link_id="L1", endpoint_a="A", endpoint_b="B", seed=7))
    return km, clk, fake


def sess(km: KeyManager, policy: SecurityPolicy, who: str = "A") -> str:
    return km.open_session("L1", who, policy)


def test_tick_fills_pool_and_keys_match() -> None:
    km, _, _ = mk()
    res = km.tick()
    assert res and not res[0].aborted
    assert km.pool_stats("L1").available > 0
    s = sess(km, SecurityPolicy.QKD_ONLY)
    key, dec = km.request_key(s, "A")
    assert key.source is KeySource.QKD and not dec.is_fallback
    assert km.peer_key("L1", key.key_id, "B", KeySource.QKD).key == key.key


def test_register_validation() -> None:
    km, _, _ = mk()
    with pytest.raises(ValueError):
        km.register_link(QKDLinkConfig(link_id="L1", endpoint_a="A", endpoint_b="B"))
    with pytest.raises(ValueError):
        km.register_link(QKDLinkConfig(link_id="L2", endpoint_a="A", endpoint_b="B", key_size_bytes=16))


def test_offline_drained_preferred_falls_back_only_blocks() -> None:
    km, _, _ = mk()
    km.tick()
    km.drain_reserve("L1")
    km.link("L1").online = False
    key, dec = km.request_key(sess(km, SecurityPolicy.QKD_PREFERRED), "A")
    assert key.source is KeySource.PQC and dec.is_fallback
    assert km.status()[0].fallback_count == 1
    with pytest.raises(PolicyViolation) as ei:
        km.request_key(sess(km, SecurityPolicy.QKD_ONLY), "A")
    assert not isinstance(ei.value, DowngradeBlocked)
    assert km.status()[0].blocked_count == 1


def test_downgrade_blocked_when_session_on_qkd() -> None:
    km, _, _ = mk()
    km.tick()
    s = sess(km, SecurityPolicy.QKD_ONLY)
    km.request_key(s, "A")
    km.drain_reserve("L1")
    with pytest.raises(DowngradeBlocked):
        km.request_key(s, "A")


def test_downgrade_authorized_is_audited() -> None:
    km, _, _ = mk()
    km.tick()
    s = sess(km, SecurityPolicy.QKD_PREFERRED)
    km.request_key(s, "A")
    km.drain_reserve("L1")
    key, dec = km.request_key(s, "A")
    assert key.source is KeySource.PQC and dec.requires_new_session
    ev = [e for e in km.audit.events() if e.event == "session_source_changed"]
    assert len(ev) == 1 and ev[0].details_dict()["downgrade"] is True
    assert km.link_status("L1").downgrade_count == 1


def test_report_link_down_ignored() -> None:
    km, _, _ = mk()
    km.tick()
    km.report_link_down("L1", "mallory")
    assert km.link("L1").online
    key, dec = km.request_key(sess(km, SecurityPolicy.QKD_PREFERRED), "A")
    assert key.source is KeySource.QKD and not dec.is_fallback
    assert any(e.event == "unverified_claim_ignored" for e in km.audit.events())


def test_eavesdropper_aborts_rounds() -> None:
    km, _, _ = mk()
    km.link("L1").eavesdropper = True
    res = km.tick(rounds=3)
    assert all(r.aborted for r in res)
    assert km.pool_stats("L1").available == 0
    st = km.link_status("L1")
    assert st.rounds_aborted == 3 and st.eavesdropper_flag
    assert st.last_abort_reason == "qber_above_threshold"
    assert any(e.event == "eavesdropper_suspected" for e in km.audit.events())
    with pytest.raises(PolicyViolation):
        km.request_key(sess(km, SecurityPolicy.QKD_ONLY), "A")


def test_earlier_keys_survive_eavesdropper_round() -> None:
    km, _, _ = mk()
    km.tick()
    n = km.pool_stats("L1").available
    km.link("L1").eavesdropper = True
    km.tick()
    assert km.pool_stats("L1").available == n


def test_rekey_after_qkd_returns() -> None:
    km, _, _ = mk()
    km.link("L1").online = False
    s = sess(km, SecurityPolicy.QKD_PREFERRED)
    key, _ = km.request_key(s, "A")
    assert key.source is KeySource.PQC
    assert km.sessions_needing_rekey() == []
    km.link("L1").online = True
    km.tick()
    assert km.sessions_needing_rekey() == [s]
    km.request_key(sess(km, SecurityPolicy.PQC_ALLOWED), "A")  # PQC-first policy
    assert km.sessions_needing_rekey() == [s]


def test_no_pqc_provider_drained_blocked() -> None:
    km, _, _ = mk(pqc=False)
    with pytest.raises(PolicyViolation):
        km.request_key(sess(km, SecurityPolicy.QKD_PREFERRED), "A")
    assert not km.pqc_available("L1")


def test_session_binding_and_hijack() -> None:
    km, _, _ = mk()
    km.tick()
    s = sess(km, SecurityPolicy.QKD_ONLY)
    assert len(s) >= 20
    with pytest.raises(PolicyViolation, match="invalid session"):
        km.request_key(s, "B")  # hijack by another requester
    with pytest.raises(PolicyViolation, match="invalid session"):
        km.request_key("nope", "A")
    with pytest.raises(PolicyViolation):
        km.open_session("L1", "mallory", SecurityPolicy.QKD_ONLY)
    # policy is fixed by the session: a QKD_ONLY session never yields PQC
    km.drain_reserve("L1")
    with pytest.raises(PolicyViolation):
        km.request_key(s, "A")
    assert any(e.event == "session_opened" for e in km.audit.events())


def test_exhausted_after_decide_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    km, _, _ = mk()
    km.tick()

    def boom(*_a: Any, **_k: Any) -> KeyMaterial:
        raise KeyExhausted("raced")

    monkeypatch.setattr(type(km._qkd), "get_key", boom)  # type: ignore[reportPrivateUsage]
    key, dec = km.request_key(sess(km, SecurityPolicy.QKD_PREFERRED), "A")
    assert key.source is KeySource.PQC and dec.is_fallback
    with pytest.raises(PolicyViolation):
        km.request_key(sess(km, SecurityPolicy.QKD_ONLY), "A")


def test_provider_failures_audited_and_sanitized() -> None:
    km, _, fake = mk()
    km.link("L1").online = False
    s = sess(km, SecurityPolicy.PQC_ALLOWED)

    def bad(*_a: Any, **_k: Any) -> KeyMaterial:
        raise RuntimeError("secret detail deadbeef")

    fake.get_key = bad  # type: ignore[method-assign]
    with pytest.raises(KeyUnavailable, match="pqc provider error") as ei:
        km.request_key(s, "A")
    assert ei.value.__cause__ is None and ei.value.__suppress_context__
    fake.get_key_by_id = bad  # type: ignore[method-assign]
    with pytest.raises(KeyUnavailable):
        km.peer_key("L1", "k", "B", KeySource.PQC)
    evs = {e.event: e for e in km.audit.events()}
    assert evs["key_request_failed"].details_dict()["error"] == "RuntimeError"
    assert "key_fetch_failed" in evs
    assert "deadbeef" not in json.dumps([e.model_dump() for e in km.audit.events()])


def test_peer_key_checks() -> None:
    km, _, fake = mk()
    km.tick()
    key, _ = km.request_key(sess(km, SecurityPolicy.QKD_ONLY), "A")
    with pytest.raises(KeyNotFound):
        km.peer_key("L1", key.key_id, "mallory", KeySource.QKD)
    with pytest.raises(KeyNotFound):
        km.peer_key("L1", key.key_id, "A", KeySource.QKD)  # wrong side
    # provider returning a mismatched key is rejected
    fake.get_key_by_id = lambda l, k, r, h=None: KeyMaterial(  # type: ignore[method-assign]
        key_id=k, source=KeySource.PQC, link_id="other", created_at=0.0, key=b"\x01" * 32
    )
    with pytest.raises(KeyNotFound):
        km.peer_key("L1", "x", "B", KeySource.PQC)
    assert km.peer_key("L1", key.key_id, "B", KeySource.QKD).key == key.key


def test_audit_verify_and_tamper() -> None:
    km, _, _ = mk()
    km.tick()
    km.request_key(sess(km, SecurityPolicy.QKD_ONLY), "A")
    assert km.audit.verify()
    assert km.audit.head() == km.audit.events()[-1].hash
    evs = km.audit.events()
    assert evs[0].prev_hash == "0" * 64
    log = km.audit._events  # type: ignore[reportPrivateUsage]
    orig = log[2]
    log[2] = orig.model_copy(update={"details": (("forged", 1),)})
    assert not km.audit.verify()
    log[2] = orig.model_copy(update={"event": "forged"})
    assert not km.audit.verify()
    log[2] = orig
    assert km.audit.verify()
    log[1], log[2] = log[2], log[1]  # reorder
    assert not km.audit.verify()


def test_audit_log_standalone() -> None:
    log = AuditLog(Clock())
    assert log.verify() and log.head() == "0" * 64
    log.append("x", None, a=1)
    ev = log.append("y", "L", b="z")
    assert log.verify() and len(log.events()) == 2
    assert ev.details_dict() == {"b": "z"} and isinstance(ev.details, tuple)
    assert "mac" not in repr(log).lower()


def test_audit_ts_must_not_decrease() -> None:
    clk = Clock()
    log = AuditLog(clk)
    log.append("a")
    clk.t -= 5
    log.append("b")
    assert not log.verify()


def test_no_key_bytes_in_status_or_audit() -> None:
    km, _, _ = mk()
    km.tick()
    key, _ = km.request_key(sess(km, SecurityPolicy.QKD_ONLY), "A")
    blob = json.dumps([s.model_dump() for s in km.status()]) + json.dumps(
        [e.model_dump() for e in km.audit.events()]
    )
    assert key.key.hex() not in blob and repr(key.key) not in blob


def test_unknown_link_errors() -> None:
    km, _, _ = mk()
    for call in (
        lambda: km.link("nope"),
        lambda: km.pool_stats("nope"),
        lambda: km.link_status("nope"),
        lambda: km.drain_reserve("nope"),
        lambda: km.open_session("nope", "A", SecurityPolicy.QKD_ONLY),
        lambda: km.peer_key("nope", "k", "B", KeySource.QKD),
        lambda: km.report_link_down("nope", "x"),
    ):
        with pytest.raises(KeyUnavailable):
            call()
    assert not km.qkd_available("nope")


def test_key_expiry_uses_clock() -> None:
    km, clk, _ = mk()
    km.tick()
    clk.t += 4000
    assert not km.qkd_available("L1")


def test_public_clock_and_pqc_configured():
    clock = lambda: 123.0  # noqa: E731
    assert KeyManager(clock=clock).clock() == 123.0
    assert KeyManager().pqc_configured is False


def _decoy_cfg(estimator: str) -> QKDLinkConfig:
    return QKDLinkConfig(
        link_id="D1", endpoint_a="A", endpoint_b="B", seed=3, channel=ChannelModel(),
        decoy=DecoyConfig(estimator=estimator),  # type: ignore[arg-type]
    )


def test_naive_estimator_needs_lab_flag() -> None:
    km, _, _ = mk()
    with pytest.raises(ValueError):
        km.register_link(_decoy_cfg("naive"))
    km.register_link(_decoy_cfg("decoy"))
    km.register_link(
        _decoy_cfg("naive").model_copy(update={"link_id": "D2"}), allow_insecure_estimator=True
    )
    ev = [e for e in km.audit.events() if e.event == "insecure_estimator_registered"]
    assert [e.link_id for e in ev] == ["D2"]


def test_pns_on_decoy_link_raises_alert() -> None:
    km, _, _ = mk()
    km.register_link(_decoy_cfg("decoy"))
    km.link("D1").pns_attack = True
    km.tick()
    alerts = [e for e in km.audit.events()
              if e.event == "eavesdropper_suspected" and e.link_id == "D1"]
    assert alerts and alerts[0].details_dict()["attack"] == "pns_suspected"
    from security.qkd_metrics import compute_metrics

    lm = next(x for x in compute_metrics(km).links if x.link_id == "D1")
    assert lm.eavesdropper_alerts >= 1
    assert lm.abort_reasons.get("decoy_estimate_failed", 0) >= 1
