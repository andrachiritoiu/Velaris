from __future__ import annotations

from collections.abc import Callable

import pytest

from graph.constants import FindingType, Severity
from graph.dependencies import find_risks, min_hitting_sets
from graph.incidents import initial_state
from graph.models import Finding, Topology
from graph.views import NetworkState, RouteEvaluation

Sc = Callable[[str], tuple[NetworkState, RouteEvaluation]]
FS = frozenset


def test_hitting_disjoint() -> None:
    k, sols = min_hitting_sets([FS({"a"}), FS({"b"})])
    assert k == 2
    assert sols == [FS({"a", "b"})]


def test_hitting_common_element() -> None:
    k, sols = min_hitting_sets([FS({"a", "x"}), FS({"b", "x"}), FS({"c", "x"})])
    assert k == 1
    assert sols == [FS({"x"})]


def test_hitting_common_multiple() -> None:
    k, sols = min_hitting_sets([FS({"x", "y", "a"}), FS({"x", "y", "b"})])
    assert k == 1
    assert sorted(sols, key=sorted) == [FS({"x"}), FS({"y"})]


def test_hitting_empty() -> None:
    assert min_hitting_sets([]) == (0, [])


def _by_client(fs: list[Finding]) -> dict[str, Finding]:
    return {f.client_id: f for f in fs if f.client_id}


def _types(fs: list[Finding]) -> dict[str, FindingType]:
    return {c: f.finding for c, f in _by_client(fs).items()}


def test_s0(scenario: Sc) -> None:
    fs = find_risks(scenario("S0")[0])
    assert _types(fs) == {
        "CL-GOV": FindingType.FALSE_REDUNDANCY,
        "CL-CI": FindingType.SPOF,
        "CL-COM": FindingType.SINGLE_ROUTE,
    }
    b = _by_client(fs)
    gov = b["CL-GOV"]
    assert (gov.effective_redundancy, gov.apparent_redundancy) == (1, 3)
    assert gov.cut_domains == (("FD-TIMING-SITE-LUX",),)
    assert gov.severity == Severity.HIGH
    ci = b["CL-CI"]
    assert (ci.effective_redundancy, ci.apparent_redundancy) == (1, 2)
    assert ci.cut_domains == (("FD-TIMING-SITE-LUX",), ("NODE:SAT-B",), ("NODE:T-CI-1",))
    assert ci.severity == Severity.HIGH
    com = b["CL-COM"]
    assert com.apparent_redundancy == 1
    assert com.severity == Severity.HIGH
    assert all(f.route_id is None for f in fs)


def test_s3_identical_to_s0(scenario: Sc) -> None:
    assert find_risks(scenario("S3")[0]) == find_risks(scenario("S0")[0])


def test_s1(scenario: Sc) -> None:
    fs = find_risks(scenario("S1")[0])
    assert _types(fs) == {
        "CL-MIL": FindingType.SPOF,
        "CL-GOV": FindingType.SPOF,
        "CL-CI": FindingType.SPOF,
        "CL-COM": FindingType.NO_ROUTE,
    }
    b = _by_client(fs)
    assert {("NODE:SAT-C",), ("NODE:T-MIL-2",)} <= set(b["CL-MIL"].cut_domains)
    assert set(b["CL-GOV"].cut_domains) == {
        ("FD-TIMING-SITE-LUX",), ("NODE:SAT-B",), ("NODE:T-GOV-2",)
    }
    assert b["CL-COM"].severity == Severity.CRITICAL
    assert b["CL-MIL"].severity == Severity.HIGH


def test_s2(scenario: Sc) -> None:
    fs = find_risks(scenario("S2")[0])
    assert _types(fs) == {
        "CL-MIL": FindingType.FALSE_REDUNDANCY,
        "CL-EMS": FindingType.FALSE_REDUNDANCY,
        "CL-GOV": FindingType.FALSE_REDUNDANCY,
        "CL-CI": FindingType.SPOF,
        "CL-COM": FindingType.SINGLE_ROUTE,
    }
    b = _by_client(fs)
    for c in ("CL-MIL", "CL-EMS"):
        assert ("FD-TIMING-SITE-LUX",) in b[c].cut_domains
        assert b[c].effective_redundancy == 1


def test_s4(scenario: Sc) -> None:
    fs = find_risks(scenario("S4")[0])
    assert _types(fs) == {
        "CL-GOV": FindingType.SPOF,
        "CL-EMS": FindingType.FALSE_REDUNDANCY,
        "CL-CI": FindingType.SPOF,
        "CL-MIL": FindingType.SINGLE_ROUTE,
        "CL-COM": FindingType.NO_ROUTE,
    }
    b = _by_client(fs)
    assert b["CL-MIL"].route_ids == ("R:GW-BTZ:SAT-C:T-MIL-2",)
    assert b["CL-COM"].severity == Severity.CRITICAL


def test_data_gap(topo: Topology) -> None:
    gws = tuple(
        g.model_copy(update={"failure_domains": ()}) if g.id == "GW-BUC" else g for g in topo.gateways
    )
    fs = find_risks(initial_state(topo.model_copy(update={"gateways": gws})))
    t = _types(fs)
    assert t["CL-MIL"] == FindingType.DATA_GAP
    assert t["CL-EMS"] == FindingType.DATA_GAP
    assert t["CL-GOV"] == FindingType.FALSE_REDUNDANCY
    assert t["CL-CI"] == FindingType.SPOF
    assert t["CL-COM"] == FindingType.SINGLE_ROUTE
    assert _by_client(fs)["CL-MIL"].severity == Severity.MEDIUM


@pytest.mark.parametrize("name", ["S0", "S1", "S2", "S4"])
def test_sorted_by_client(scenario: Sc, name: str) -> None:
    ids = [f.client_id or "" for f in find_risks(scenario(name)[0])]
    assert ids == sorted(ids)
