"""Satellite-pass scenario: keys banked during a pass, spent after it (emulated QKD)."""

from __future__ import annotations

import time

from security.key_provider import KeyMaterial, KeySource
from security.policies import SecurityPolicy
from security.qkd_metrics import compute_metrics
from security.qkd_scenarios import (
    PassReport,
    ScenarioClock,
    build_pass_manager,
    run_satellite_pass_scenario,
)

P = KeySource.PQC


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


def _run(policy: SecurityPolicy = SecurityPolicy.QKD_PREFERRED, pqc: bool = True):  # type: ignore[no-untyped-def]
    clock = ScenarioClock()
    km = build_pass_manager(FakePQCProvider() if pqc else None, clock=clock)
    return km, run_satellite_pass_scenario(km, clock, policy=policy)


def test_storyline_preferred() -> None:
    t = time.perf_counter()
    km, rep = _run()
    assert time.perf_counter() - t < 3.0
    assert rep.audit_valid
    before = [s for s in rep.steps if s.t_s < 60.0]
    during = [s for s in rep.steps if s.in_pass]
    after = [s for s in rep.steps if s.t_s > 60.0 and not s.in_pass]
    assert before and all(s.served_pqc == 2 and s.served_qkd == 0 and s.pool_available == 0
                          for s in before)
    assert all(s.served_qkd == 2 for s in during)
    assert max(s.pool_available for s in during) > 0
    assert rep.first_qkd_t_s is not None and rep.first_qkd_t_s >= 60.0
    assert rep.reserve_exhausted_t_s is not None
    served_from_reserve = [s for s in after if s.t_s < rep.reserve_exhausted_t_s]
    assert served_from_reserve and all(s.served_qkd == 2 for s in served_from_reserve)
    assert all(s.served_qkd == 0 and s.served_pqc == 2
               for s in after if s.t_s >= rep.reserve_exhausted_t_s)
    assert rep.totals.blocked == 0 and rep.totals.keys_generated > 0
    assert km.pool_stats("QKD-GW-FRA").available == 0


def test_qkd_only_without_pqc_blocks_outside_pass() -> None:
    _, rep = _run(SecurityPolicy.QKD_ONLY, pqc=False)
    assert all(s.blocked == 2 for s in rep.steps if s.t_s < 60.0)
    assert all(s.served_qkd == 2 for s in rep.steps if s.in_pass)
    assert rep.reserve_exhausted_t_s is not None
    assert all(s.blocked == 2 for s in rep.steps if s.t_s >= rep.reserve_exhausted_t_s)
    assert rep.totals.served_pqc == 0 and rep.totals.blocked > 0


def test_deterministic_and_no_key_bytes() -> None:
    _, a = _run()
    _, b = _run()
    assert a.model_dump_json() == b.model_dump_json()
    assert PassReport.model_validate_json(a.model_dump_json()) == a
    assert "fakepqc" not in a.model_dump_json() and "key" not in a.steps[0].model_dump()


def test_metrics_after_pass() -> None:
    km, _ = _run()
    lm = compute_metrics(km, history=500).links[0]
    assert any(p.qber is not None and not p.aborted for p in lm.qber_history)
    assert any(p.aborted for p in lm.qber_history)
    assert lm.time_to_fallback_s is not None
