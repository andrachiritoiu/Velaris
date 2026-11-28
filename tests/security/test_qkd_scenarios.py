"""Tests for QKD fault injection and the PDF demo scenario (emulated QKD)."""

from __future__ import annotations

import pytest

from security.key_provider import KeyMaterial, KeySource, KeyUnavailable
from security.qkd_scenarios import (
    DEMO_CLIENTS,
    DEMO_LINKS,
    ClientOutcome,
    ScenarioReport,
    build_demo_manager,
    drain_reserve,
    inject_eavesdropper,
    restore,
    run_qkd_loss_scenario,
    set_link_offline,
    set_link_online,
)

LINK = "QKD-OGS1-GW1"
Q, P = KeySource.QKD, KeySource.PQC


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
        return KeyMaterial(key_id=kid, source=P, link_id=link_id, created_at=0.0,
                           key=self._issued[kid])

    def get_key_by_id(self, link_id: str, key_id: str, requester_id: str,
                      handshake: bytes | None = None) -> KeyMaterial:
        return KeyMaterial(key_id=key_id, source=P, link_id=link_id, created_at=0.0,
                           key=self._issued[key_id])


def run(pqc: bool = True) -> tuple[ScenarioReport, object]:
    km = build_demo_manager(FakePQCProvider() if pqc else None)
    return run_qkd_loss_scenario(km), km


def src(step_outcomes: list[ClientOutcome]) -> dict[str, KeySource | None]:
    return {o.client_id: o.source for o in step_outcomes}


def test_demo_data() -> None:
    assert sum(c.bandwidth_mbps for c in DEMO_CLIENTS) == 110
    assert [c.priority for c in DEMO_CLIENTS] == [5, 4, 5, 3, 1]
    assert {c.link_id for c in DEMO_CLIENTS} == {LINK}
    assert len(DEMO_LINKS) == 2


def test_expected_outcomes_with_pqc() -> None:
    rep, _ = run(True)
    assert [s.step for s in rep.steps] == [
        "baseline", "qkd_offline_reserve_drained", "unverified_down_claim",
        "eavesdropper", "qkd_restored"]
    base, down, claim, eve, back = (src(s.outcomes) for s in rep.steps)
    keys = ["military", "government", "emergency", "critical", "commercial"]
    assert base == dict(zip(keys, [Q, Q, Q, P, P]))
    assert down == dict(zip(keys, [None, P, P, P, P]))
    assert claim == dict(zip(keys, [Q, Q, Q, P, P]))
    assert eve == dict(zip(keys, [None, P, P, P, P]))
    assert back == dict(zip(keys, [Q, Q, Q, P, P]))
    for s in rep.steps:
        assert all(o.peer_fetched for o in s.outcomes if o.served)
    # Fallback flags: only Gov/Emergency when QKD is down; none on the unverified claim.
    fb = {o.client_id for o in rep.steps[1].outcomes if o.is_fallback}
    assert fb == {"government", "emergency"}
    assert not any(o.is_fallback for o in rep.steps[2].outcomes)
    assert not any(o.is_fallback for o in rep.steps[0].outcomes)
    mil = rep.steps[1].outcomes[0]
    assert not mil.served and "QKD_ONLY" in mil.reason
    # Restore: PQC fallback sessions flagged for rekey and back on QKD with a new session.
    assert rep.steps[4].notes["sessions_needing_rekey"] == 2
    flagged = {o.client_id for o in rep.steps[4].outcomes if o.requires_new_session}
    assert flagged == {"government", "emergency"}
    assert rep.steps[3].notes["round_aborted"] is True
    assert rep.steps[3].notes["new_keys"] == 0
    assert rep.steps[3].link_status.last_abort_reason == "qber_above_threshold"
    assert rep.steps[1].link_status.online is False


def test_expected_outcomes_without_pqc() -> None:
    rep, _ = run(False)
    keys = ["military", "government", "emergency", "critical", "commercial"]
    # PQC_ALLOWED clients fall back to QKD when no PQC exists; QKD loss blocks everyone.
    assert src(rep.steps[0].outcomes) == dict(zip(keys, [Q] * 5))
    assert {o.client_id for o in rep.steps[0].outcomes if o.is_fallback} == {"critical", "commercial"}
    assert src(rep.steps[1].outcomes) == dict(zip(keys, [None] * 5))
    assert not any(o.served for o in rep.steps[3].outcomes)
    assert src(rep.steps[4].outcomes) == dict(zip(keys, [Q] * 5))
    assert rep.steps[4].notes["sessions_needing_rekey"] == 0


def test_every_injection_audited_and_audit_valid() -> None:
    km = build_demo_manager(FakePQCProvider())
    set_link_offline(km, LINK)
    set_link_online(km, LINK)
    inject_eavesdropper(km, LINK, True)
    inject_eavesdropper(km, LINK, False)
    n = drain_reserve(km, LINK)
    avail = restore(km, LINK)
    faults = [e.details_dict()["fault"] for e in km.audit.events() if e.event == "fault_injected"]
    assert faults == ["link_offline", "link_online", "eavesdropper", "eavesdropper",
                      "drain_reserve", "restore"]
    assert n > 0 and avail > 0
    assert km.audit.verify()
    rep = run_qkd_loss_scenario(build_demo_manager(FakePQCProvider()))
    assert rep.audit_valid and len(rep.audit_head) == 64


def test_unknown_link_raises() -> None:
    km = build_demo_manager()
    for fn in (set_link_offline, set_link_online, inject_eavesdropper, drain_reserve, restore):
        with pytest.raises(KeyUnavailable):
            fn(km, "nope")


def test_deterministic_and_no_key_bytes() -> None:
    a, _ = run(True)
    b, _ = run(True)
    assert a.steps == b.steps
    km = build_demo_manager(FakePQCProvider())
    rep = run_qkd_loss_scenario(km)
    dumped = rep.model_dump_json()
    assert "key" not in rep.model_dump(mode="json")["steps"][0]["outcomes"][0]
    assert bytes([1]) * 32 not in dumped.encode()
    assert "\\u0001" * 8 not in dumped
