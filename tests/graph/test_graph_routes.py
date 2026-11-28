from __future__ import annotations

from collections.abc import Callable

import pytest

from graph.constants import (
    REASON_PRECEDENCE, DataLabel, Encryption, IncidentType, KeySource, NodeStatus, Reason,
    RouteStatus, SecurityStatus, Verification,
)
from graph.incidents import apply_incident, initial_state
from graph.models import Incident, Topology
from graph.routes import enumerate_routes, evaluate_routes, route_id
from graph.views import NetworkState, RouteEvaluation

Sc = Callable[[str], tuple[NetworkState, RouteEvaluation]]
Sh = Callable[..., list[str]]

# short id -> capacity
ROUTES: dict[str, float] = {
    "FRA-A-MIL1": 60, "BUC-C-MIL2": 30, "BTZ-C-MIL2": 30,
    "FRA-A-GOV1": 60, "FRA-B-GOV2": 45, "BTZ-B-GOV2": 45,
    "BUC-C-EMS1": 30, "BTZ-C-EMS1": 30, "FRA-B-EMS2": 45, "BTZ-B-EMS2": 45,
    "FRA-B-CI1": 45, "BTZ-B-CI1": 45,
    "FRA-A-COM1": 60,
}
UNPROT = {"BUC-C-MIL2", "BUC-C-EMS1"}
CLIENT_OF = {"MIL": "CL-MIL", "GOV": "CL-GOV", "EMS": "CL-EMS", "CI": "CL-CI", "COM": "CL-COM"}

SAT_A_ROUTES = ("FRA-A-MIL1", "FRA-A-GOV1", "FRA-A-COM1")
BUC = ("BUC-C-MIL2", "BUC-C-EMS1")
LUX_GW = [s for s in ROUTES if s.startswith(("FRA", "BTZ"))]  # 11 routes

# scenario -> eligible short ids
ELIGIBLE: dict[str, set[str]] = {
    "S0": set(ROUTES),
    "S1": set(ROUTES) - set(SAT_A_ROUTES),
    "S2": set(ROUTES) - set(BUC),
    "S3": set(ROUTES) - {"FRA-A-MIL1", "BUC-C-MIL2", "BTZ-C-MIL2"},
    "S4": {"FRA-B-GOV2", "BTZ-B-GOV2", "BTZ-C-EMS1", "FRA-B-EMS2", "BTZ-B-EMS2", "FRA-B-CI1",
           "BTZ-B-CI1"},
    "S5": set(BUC),
}


def test_route_id() -> None:
    assert route_id("GW-FRA", "SAT-A", "T-MIL-1") == "R:GW-FRA:SAT-A:T-MIL-1"


def test_enumerate_13(short: Sh, topo: Topology) -> None:
    rs = enumerate_routes(initial_state(topo))
    assert [r.id for r in rs] == short(*ROUTES)
    assert len(rs) == 13


def test_enumerate_attributes(short: Sh, topo: Topology) -> None:
    by_id = {r.id: r for r in enumerate_routes(initial_state(topo))}
    for sh, cap in ROUTES.items():
        r = by_id[short(sh)[0]]
        assert r.capacity_mbps == cap
        assert r.status == RouteStatus.UP
        assert r.key_source is None
        assert r.client_id == CLIENT_OF[sh.split("-")[2][:-1]]
        if sh in UNPROT:
            assert r.encryption == Encryption.NONE
            assert r.security_status == SecurityStatus.UNPROTECTED
        else:
            assert r.encryption == Encryption.CLASSICAL
            assert r.security_status == SecurityStatus.CLASSICAL
    r = by_id[short("FRA-A-MIL1")[0]]
    assert (r.gateway_id, r.satellite_id, r.terminal_id) == ("GW-FRA", "SAT-A", "T-MIL-1")
    assert set(r.failure_domains) == {
        "FD-POWER-DE", "FD-TIMING-SITE-LUX", "NODE:GW-FRA", "NODE:SAT-A", "NODE:T-MIL-1"
    }


def test_enumerate_status_per_incident(scenario: Sc, short: Sh) -> None:
    s1, _ = scenario("S1")
    st = {r.id: r.status for r in enumerate_routes(s1)}
    assert {k for k, v in st.items() if v == RouteStatus.DOWN} == set(short(*SAT_A_ROUTES))
    s2, _ = scenario("S2")
    st = {r.id: r.status for r in enumerate_routes(s2)}
    assert {k for k, v in st.items() if v == RouteStatus.EXCLUDED} == set(short(*BUC))
    s5, _ = scenario("S5")
    st = {r.id: r.status for r in enumerate_routes(s5)}
    assert {k for k, v in st.items() if v == RouteStatus.DEGRADED} == set(short(*LUX_GW))


def test_enumerate_domain_loss(topo: Topology, short: Sh) -> None:
    s = apply_incident(
        initial_state(topo),
        Incident(id="I", type=IncidentType.FAILURE_DOMAIN_LOSS, target="FD-POWER-RO",
                 label=DataLabel.SIMULATED),
    )
    st = {r.id: r.status for r in enumerate_routes(s)}
    assert {k for k, v in st.items() if v == RouteStatus.DOWN} == set(short(*BUC))


@pytest.mark.parametrize("name", list(ELIGIBLE))
def test_eligible_and_rejected_sets(scenario: Sc, short: Sh, name: str) -> None:
    _, ev = scenario(name)
    assert [e.route_id for e in ev.eligible] == short(*ELIGIBLE[name])
    assert [r.route_id for r in ev.rejected] == short(*(set(ROUTES) - ELIGIBLE[name]))


def test_eligible_counts(scenario: Sc) -> None:
    assert [len(scenario(n)[1].eligible) for n in ELIGIBLE] == [13, 10, 11, 10, 7, 2]


def _reasons(ev: RouteEvaluation, short: Sh, sh: str) -> list[tuple[Reason, str | None]]:
    rid = short(sh)[0]
    (rej,) = [r for r in ev.rejected if r.route_id == rid]
    return [(x.code, x.subject) for x in rej.reasons]


def _codes(ev: RouteEvaluation, short: Sh, sh: str) -> list[Reason]:
    return [c for c, _ in _reasons(ev, short, sh)]


def _status(ev: RouteEvaluation, short: Sh, sh: str) -> RouteStatus:
    return next(r for r in ev.rejected if r.route_id == short(sh)[0]).status


def test_s1_reasons(scenario: Sc, short: Sh) -> None:
    _, ev = scenario("S1")
    for sh in SAT_A_ROUTES:
        assert _reasons(ev, short, sh) == [(Reason.NODE_DOWN, "SAT-A")]
        assert _status(ev, short, sh) == RouteStatus.DOWN


def test_s2_reasons(scenario: Sc, short: Sh) -> None:
    _, ev = scenario("S2")
    for sh in BUC:
        assert _reasons(ev, short, sh) == [(Reason.NODE_QUARANTINED, "GW-BUC")]
        assert _status(ev, short, sh) == RouteStatus.EXCLUDED


@pytest.mark.parametrize("sh", ["FRA-A-MIL1", "BUC-C-MIL2", "BTZ-C-MIL2"])
def test_s3_reasons(scenario: Sc, short: Sh, sh: str) -> None:
    _, ev = scenario("S3")
    assert _codes(ev, short, sh) == [Reason.KEY_SOURCE_UNAVAILABLE]
    assert _status(ev, short, sh) == RouteStatus.UP


def test_s4_reasons(scenario: Sc, short: Sh) -> None:
    _, ev = scenario("S4")
    assert _codes(ev, short, "FRA-A-MIL1") == [Reason.NODE_DOWN, Reason.KEY_SOURCE_UNAVAILABLE]
    assert _reasons(ev, short, "FRA-A-MIL1")[0] == (Reason.NODE_DOWN, "SAT-A")
    assert _codes(ev, short, "BUC-C-MIL2") == [Reason.NODE_QUARANTINED, Reason.KEY_SOURCE_UNAVAILABLE]
    assert _reasons(ev, short, "BUC-C-MIL2")[0] == (Reason.NODE_QUARANTINED, "GW-BUC")
    assert _codes(ev, short, "BTZ-C-MIL2") == [Reason.KEY_SOURCE_UNAVAILABLE]
    assert _codes(ev, short, "FRA-A-GOV1") == [Reason.NODE_DOWN]
    assert _codes(ev, short, "FRA-A-COM1") == [Reason.NODE_DOWN]
    assert _codes(ev, short, "BUC-C-EMS1") == [Reason.NODE_QUARANTINED]


@pytest.mark.parametrize("name", list(ELIGIBLE))
def test_reasons_sorted_by_precedence(scenario: Sc, name: str) -> None:
    _, ev = scenario(name)
    for rej in ev.rejected:
        idx = [REASON_PRECEDENCE.index(r.code) for r in rej.reasons]
        assert rej.reasons and idx == sorted(idx)


def test_s5_rejected(scenario: Sc) -> None:
    _, ev = scenario("S5")
    assert len(ev.rejected) == 11
    for rej in ev.rejected:
        assert [(r.code, r.subject) for r in rej.reasons] == [(Reason.TIMING_UNVERIFIED, "TS-LUX")]
        assert rej.status == RouteStatus.DEGRADED


def test_s5_include_degraded(scenario: Sc, short: Sh) -> None:
    s, _ = scenario("S5")
    ev = evaluate_routes(s, frozenset({KeySource.QKD, KeySource.PQC}), exclude_degraded=False)
    assert len(ev.eligible) == 13
    assert not ev.rejected
    degraded = {e.route_id for e in ev.eligible if e.status == RouteStatus.DEGRADED}
    assert degraded == set(short(*LUX_GW))
    assert len(degraded) == 11


def test_eligible_fields(scenario: Sc, short: Sh) -> None:
    _, ev = scenario("S0")
    by = {e.route_id: e for e in ev.eligible}
    mil = by[short("FRA-A-MIL1")[0]]
    assert set(mil.supported_key_sources) == {KeySource.QKD}
    assert mil.qkd_link_id == "QKD-GW-FRA"
    assert mil.verification == Verification.UNVERIFIED
    assert mil.encryption == Encryption.CLASSICAL
    assert (mil.client_id, mil.gateway_id, mil.satellite_id, mil.terminal_id, mil.capacity_mbps) == (
        "CL-MIL", "GW-FRA", "SAT-A", "T-MIL-1", 60)
    buc = by[short("BUC-C-MIL2")[0]]
    assert buc.encryption == Encryption.NONE
    assert buc.qkd_link_id == "QKD-GW-BUC"
    assert set(by[short("FRA-B-GOV2")[0]].supported_key_sources) == {KeySource.QKD, KeySource.PQC}


def test_eligible_keys_restricted_to_available(scenario: Sc) -> None:
    _, ev = scenario("S3")
    assert set(ev.available_key_sources) == {KeySource.PQC}
    for e in ev.eligible:
        assert set(e.supported_key_sources) == {KeySource.PQC}


def test_no_shared_key_source(topo: Topology) -> None:
    gws = tuple(g.model_copy(update={"supported_key_sources": (KeySource.PQC,)}) for g in topo.gateways)
    s = initial_state(topo.model_copy(update={"gateways": gws}))
    ev = evaluate_routes(s, frozenset({KeySource.QKD, KeySource.PQC}))
    mil = [r for r in ev.rejected if r.client_id == "CL-MIL"]
    assert len(mil) == 3
    assert all(Reason.NO_SHARED_KEY_SOURCE in [x.code for x in r.reasons] for r in mil)


def test_node_status_after_quarantine(scenario: Sc) -> None:
    s, _ = scenario("S2")
    assert s.node_status["GW-BUC"] == NodeStatus.QUARANTINED


def test_per_link_qkd_outage_only_affects_that_gateway(topo) -> None:
    from graph.constants import KeySource, Reason
    from graph.incidents import initial_state
    from graph.routes import evaluate_routes

    ev = evaluate_routes(
        initial_state(topo), frozenset({KeySource.QKD, KeySource.PQC}),
        unavailable_qkd_links=frozenset({"QKD-GW-BTZ"}),
    )
    rejected = {r.route_id: r for r in ev.rejected}
    # MIL is QKD-only: only its GW-BTZ route loses QKD
    assert set(rejected) == {"R:GW-BTZ:SAT-C:T-MIL-2"}
    assert rejected["R:GW-BTZ:SAT-C:T-MIL-2"].reasons[0].code == Reason.KEY_SOURCE_UNAVAILABLE
    eligible = {e.route_id: e for e in ev.eligible}
    assert eligible["R:GW-BTZ:SAT-B:T-GOV-2"].supported_key_sources == (KeySource.PQC,)
    assert eligible["R:GW-FRA:SAT-B:T-GOV-2"].supported_key_sources == (KeySource.QKD, KeySource.PQC)
