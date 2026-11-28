"""Tests for read-only route eligibility and key budgets (emulated QKD)."""

from __future__ import annotations

import pytest

from security.key_manager import KeyManager
from security.key_provider import KeyMaterial, KeySource
from security.policies import SecurityPolicy
from security.qkd_eligibility import eligible_routes, key_budgets, route_eligibility
from security.qkd_emulator import QKDLinkConfig


class FakePQCProvider:
    """TEST-ONLY fake PQC provider (not real ML-KEM)."""

    def __init__(self) -> None:
        self.up = True

    @property
    def source(self) -> KeySource:
        return KeySource.PQC

    def is_available(self, link_id: str) -> bool:
        return self.up

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        raise AssertionError("eligibility must never request keys")

    def get_key_by_id(self, link_id: str, key_id: str, requester_id: str,
                      handshake: bytes | None = None) -> KeyMaterial:
        raise AssertionError("eligibility must never fetch keys")


def mk(filled: bool = True) -> tuple[KeyManager, FakePQCProvider]:
    fake = FakePQCProvider()
    km = KeyManager(fake, clock=lambda: 1000.0)
    km.register_link(QKDLinkConfig(link_id="L1", endpoint_a="A", endpoint_b="B", seed=7))
    km.register_link(QKDLinkConfig(link_id="L2", endpoint_a="A", endpoint_b="C", seed=8))
    if filled:
        km.tick(2)
    return km, fake


Q, P, A = SecurityPolicy.QKD_ONLY, SecurityPolicy.QKD_PREFERRED, SecurityPolicy.PQC_ALLOWED


@pytest.mark.parametrize(
    "policy,qkd,pqc,eligible,source,fallback",
    [
        (Q, True, True, True, KeySource.QKD, False),
        (Q, True, False, True, KeySource.QKD, False),
        (Q, False, True, False, None, False),
        (Q, False, False, False, None, False),
        (P, True, True, True, KeySource.QKD, False),
        (P, True, False, True, KeySource.QKD, False),
        (P, False, True, True, KeySource.PQC, True),
        (P, False, False, False, None, False),
        (A, True, True, True, KeySource.PQC, False),
        (A, True, False, True, KeySource.QKD, True),
        (A, False, True, True, KeySource.PQC, False),
        (A, False, False, False, None, False),
    ],
)
def test_policy_matrix(policy: SecurityPolicy, qkd: bool, pqc: bool, eligible: bool,
                       source: KeySource | None, fallback: bool) -> None:
    km, fake = mk(filled=qkd)
    fake.up = pqc
    r = route_eligibility(km, "L1", policy, route_id="R1")
    assert (r.eligible, r.key_source, r.is_fallback) == (eligible, source, fallback)
    assert r.route_id == "R1" and r.policy is policy
    assert (r.qkd_keys_available > 0) == qkd


def test_no_link_id() -> None:
    km, fake = mk()
    assert not route_eligibility(km, None, Q).eligible
    r = route_eligibility(km, None, P)
    assert r.eligible and r.key_source is KeySource.PQC and r.qkd_keys_available == 0
    fake.up = False
    assert not route_eligibility(km, None, P).eligible


def test_unknown_link() -> None:
    km, _ = mk()
    r = route_eligibility(km, "NOPE", P)
    assert not r.eligible and r.reason == "unknown QKD link"


def test_sequence_policy_and_bad_sequence() -> None:
    km, _ = mk()
    r = route_eligibility(km, "L1", ["QKD", "PQC"])
    assert r.eligible and r.policy is P
    for bad in (["FOO"], ["QKD", "PQC", "QKD"], []):
        b = route_eligibility(km, "L1", bad)
        assert not b.eligible and b.key_source is None and b.policy is None and b.reason


def test_read_only() -> None:
    km, _ = mk()
    before = [km.pool_stats(x) for x in ("L1", "L2")]
    n_events = len(km.audit.events())
    for pol in (Q, P, A):
        route_eligibility(km, "L1", pol)
    eligible_routes(km, [("r", "L2", P), ("s", None, A)])
    key_budgets(km)
    assert [km.pool_stats(x) for x in ("L1", "L2")] == before
    assert len(km.audit.events()) == n_events


def test_eligible_routes_order() -> None:
    km, _ = mk()
    out = eligible_routes(km, [("r1", "L1", Q), ("r2", None, Q), ("r3", "L2", ["PQC"])])
    assert [x.route_id for x in out] == ["r1", "r2", "r3"]
    assert [x.eligible for x in out] == [True, False, True]


def test_key_budgets_match_status() -> None:
    km, _ = mk()
    km.link("L2").online = False
    km.tick(3)
    budgets = key_budgets(km)
    assert set(budgets) == {"L1", "L2"}
    for s in km.status():
        b = budgets[s.link_id]
        assert b.online == s.online
        assert (b.available, b.reserved) == (s.pool.available, s.pool.reserved)
        assert b.last_qber == s.last_qber
        assert b.keys_per_round == s.keys_generated_total / max(1, s.rounds_total - s.rounds_aborted)
    assert budgets["L1"].keys_per_round > 0


def test_no_key_bytes_in_dump() -> None:
    km, _ = mk()
    s = km.open_session("L1", "A", Q)
    key, _ = km.request_key(s, "A")
    hexkey = key.key.hex()
    dumps = [route_eligibility(km, "L1", Q).model_dump_json()]
    dumps += [b.model_dump_json() for b in key_budgets(km).values()]
    for d in dumps:
        assert hexkey not in d and "key\":" not in d


def test_unavailable_qkd_links() -> None:
    from security.qkd_eligibility import unavailable_qkd_links

    km, _ = mk()
    assert unavailable_qkd_links(km) == frozenset()
    km.link("L1").online = False  # offline but reserve keys remain -> still available
    assert unavailable_qkd_links(km) == frozenset()
    km.drain_reserve("L1")
    before = [s.pool for s in km.status()]
    assert unavailable_qkd_links(km) == frozenset({"L1"})
    assert [s.pool for s in km.status()] == before  # read-only
    km.link("L1").online = True
    km.tick(1)
    assert unavailable_qkd_links(km) == frozenset()
    empty, _ = mk(filled=False)
    assert unavailable_qkd_links(empty) == frozenset({"L1", "L2"})
