"""Tests for security.policies (deterministic, no I/O)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from security.key_provider import KeySource
from security.policies import (
    Action,
    SecurityPolicy,
    decide,
    policy_from_allowed_sources,
    preferred_sources,
)

QO, QP, PA = SecurityPolicy.QKD_ONLY, SecurityPolicy.QKD_PREFERRED, SecurityPolicy.PQC_ALLOWED
Q, P = KeySource.QKD, KeySource.PQC
UQ, UP, BL = Action.USE_QKD, Action.USE_PQC, Action.BLOCKED

# (policy, qkd_up, pqc_up, current, expected action, is_fallback, requires_new_session)
CASES = [
    (QO, True, True, None, UQ, False, False),
    (QO, True, True, Q, UQ, False, False),
    (QO, True, True, P, UQ, False, True),
    (QO, True, False, None, UQ, False, False),
    (QO, True, False, Q, UQ, False, False),
    (QO, True, False, P, UQ, False, True),
    (QO, False, True, None, BL, False, False),
    (QO, False, True, Q, BL, False, False),
    (QO, False, True, P, BL, False, True),
    (QO, False, False, None, BL, False, False),
    (QO, False, False, Q, BL, False, False),
    (QO, False, False, P, BL, False, True),
    (QP, True, True, None, UQ, False, False),
    (QP, True, True, Q, UQ, False, False),
    (QP, True, True, P, UQ, False, True),
    (QP, True, False, None, UQ, False, False),
    (QP, True, False, Q, UQ, False, False),
    (QP, True, False, P, UQ, False, True),
    (QP, False, True, None, UP, True, False),
    (QP, False, True, Q, UP, True, True),
    (QP, False, True, P, UP, True, False),
    (QP, False, False, None, BL, False, False),
    (QP, False, False, Q, BL, False, False),
    (QP, False, False, P, BL, False, False),
    (PA, True, True, None, UP, False, False),
    (PA, True, True, Q, UP, False, True),
    (PA, True, True, P, UP, False, False),
    (PA, True, False, None, UQ, True, False),
    (PA, True, False, Q, UQ, True, False),
    (PA, True, False, P, UQ, True, True),
    (PA, False, True, None, UP, False, False),
    (PA, False, True, Q, UP, False, True),
    (PA, False, True, P, UP, False, False),
    (PA, False, False, None, BL, False, False),
    (PA, False, False, Q, BL, False, False),
    (PA, False, False, P, BL, False, False),
]


def test_case_table_is_complete() -> None:
    assert len(CASES) == 36
    assert len({c[:4] for c in CASES}) == 36


@pytest.mark.parametrize("policy,qkd,pqc,current,action,fallback,new_session", CASES)
def test_decide_table(
    policy: SecurityPolicy,
    qkd: bool,
    pqc: bool,
    current: KeySource | None,
    action: Action,
    fallback: bool,
    new_session: bool,
) -> None:
    d = decide(policy, qkd, pqc, current)
    assert d.policy == policy
    assert d.action == action
    assert d.is_fallback is fallback
    assert d.requires_new_session is new_session
    expected_source = {UQ: Q, UP: P, BL: None}[action]
    assert d.source == expected_source
    assert d.reason


def test_preferred_sources() -> None:
    assert preferred_sources(QO) == (Q,)
    assert preferred_sources(QP) == (Q, P)
    assert preferred_sources(PA) == (P, Q)


def test_reasons() -> None:
    assert decide(QO, False, True).reason == (
        "QKD_ONLY: QKD unavailable; fallback to PQC not permitted by policy"
    )
    assert "downgrade QKD->PQC authorized by policy QKD_PREFERRED" in decide(QP, False, True, Q).reason
    assert "QKD_PREFERRED" in decide(QP, False, False).reason


@pytest.mark.parametrize(
    "sources,policy",
    [
        (["QKD"], QO),
        (["QKD", "PQC"], QP),
        (["PQC", "QKD"], PA),
        (["PQC"], PA),
        ([KeySource.QKD, KeySource.PQC], QP),
        (("PQC",), PA),
    ],
)
def test_policy_from_allowed_sources(sources: list[str], policy: SecurityPolicy) -> None:
    assert policy_from_allowed_sources(sources) == policy


@pytest.mark.parametrize("sources", [[], ["RSA"], ["QKD", "QKD"], ["QKD", "PQC", "PQC"], ["qkd"], [""]])
def test_policy_from_allowed_sources_fails_closed(sources: list[str]) -> None:
    with pytest.raises(ValueError):
        policy_from_allowed_sources(sources)


def test_decision_immutable() -> None:
    d = decide(QP, True, True)
    with pytest.raises(ValidationError):
        d.action = Action.BLOCKED  # type: ignore[misc]


def test_demo_clients_qkd_offline_pqc_up() -> None:
    clients = {
        "Military": QO,
        "Government": QP,
        "Emergency": QP,
        "Critical Infra": PA,
        "Commercial": PA,
    }
    actions = {n: decide(p, False, True).action for n, p in clients.items()}
    assert actions == {
        "Military": BL,
        "Government": UP,
        "Emergency": UP,
        "Critical Infra": UP,
        "Commercial": UP,
    }
