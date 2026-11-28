"""P3 recovery optimizer: demo outcomes, hard-rule invariants, determinism and the P1 contract."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from models.operations import IncidentType, RecoveryPlan, RunReference
from models.topology import KeySource, Topology
from optimizer.baseline import greedy, naive
from optimizer.candidates import build_candidates
from optimizer.integration import make_optimize, to_recovery_plan
from optimizer.problem import PriorityMode, Settings, build_problem
from optimizer.scenarios import demo_scenarios, incident, load_demo_topology, qkd_offline, random_problem
from optimizer.solution import explain, metrics, violations
from optimizer.solver import priority_weights, solve

PQC = KeySource.PQC
QKD = KeySource.QKD_EMULATED


@pytest.fixture(scope="module")
def topology():
    return load_demo_topology()


@pytest.fixture(scope="module")
def scenarios(topology):
    return demo_scenarios(topology)


def routes_of(solution):
    return {a.client_id: (a.route_id, a.source) for a in solution.assignments}


# --- The PDF demo: satellite lost + QKD exhausted --------------------------------------------

def test_demo_optimizer_restores_75_of_75_mbps(scenarios):
    problem = scenarios["satellite_loss_qkd_exhausted"]
    solution = solve(problem)
    assert routes_of(solution) == {
        "CL-EMS": ("R:GW-BUC:SAT-C:T-EMS-1", PQC),  # GW-BTZ (60) already carries GOV+CI (45)
        "CL-GOV": ("R:GW-BTZ:SAT-B:T-GOV-2", PQC),
        "CL-CI": ("R:GW-BTZ:SAT-B:T-CI-1", PQC),
    }
    m = metrics(problem, solution)
    assert (m.clients_restored, m.restored_priority, m.restored_mbps) == (3, 12, 75)
    assert solution.solver_status == "OPTIMAL"


def test_demo_unrestored_clients_have_reasons(scenarios):
    problem = scenarios["satellite_loss_qkd_exhausted"]
    _, unrestored = explain(problem, build_candidates(problem), solve(problem))
    assert set(unrestored) == {"CL-MIL", "CL-COM"}
    assert "NO_ALLOWED_KEY_SOURCE" in unrestored["CL-MIL"]  # QKD-only client is never downgraded
    assert "SATELLITE_LOST" in unrestored["CL-COM"]  # its only satellite is gone


def test_demo_greedy_packs_badly(scenarios):
    m = metrics(scenarios["satellite_loss_qkd_exhausted"], greedy(scenarios["satellite_loss_qkd_exhausted"]))
    assert (m.clients_restored, m.restored_mbps, m.policy_violations) == (1, 30, 0)


def test_demo_naive_failover_violates_policy(scenarios):
    problem = scenarios["satellite_loss_qkd_exhausted"]
    solution = naive(problem)
    assert routes_of(solution)["CL-MIL"][1] == PQC
    assert metrics(problem, solution).policy_violations == 1


# --- Priority modes ---------------------------------------------------------------------------

def test_strict_mode_keeps_both_priority_5_clients(scenarios):
    solution = solve(scenarios["satellite_loss"])
    assert set(routes_of(solution)) == {"CL-MIL", "CL-EMS"}


def test_weighted_mode_maximizes_priority_sum(topology):
    problem = build_problem(
        topology, [incident(topology, IncidentType.SATELLITE_LOSS, "SAT-A")],
        settings=Settings(priority_mode=PriorityMode.WEIGHTED),
    )
    assert metrics(problem, solve(problem)).restored_priority == 12


def test_strict_weights_dominate_lower_tiers(scenarios):
    problem = scenarios["satellite_loss"]
    weights = priority_weights(problem)
    for client in problem.clients.values():
        lower = sum(weights[c.id] for c in problem.clients.values() if c.priority < client.priority)
        assert weights[client.id] > lower


# --- Key sources and preferences ----------------------------------------------------------------

def test_qkd_preferred_clients_get_qkd_when_available(scenarios):
    solution = solve(scenarios["satellite_loss"])
    assert routes_of(solution)["CL-EMS"][1] == QKD
    assert routes_of(solution)["CL-MIL"][1] == QKD


def test_qkd_outage_at_one_gateway_moves_qkd_only_client(topology):
    problem = build_problem(topology, [incident(topology, IncidentType.QKD_UNAVAILABLE, "QKD-GW-FRA")])
    solution = solve(problem)
    route, source = routes_of(solution)["CL-MIL"]
    assert source == QKD and "GW-FRA" not in route


def test_quarantined_gateway_is_never_used(scenarios):
    problem = scenarios["gateway_quarantined"]
    for strategy in (solve, greedy, naive):
        assert all("GW-FRA" not in a.route_id for a in strategy(problem).assignments)


# --- Recalculation ------------------------------------------------------------------------------

def _two_route_topology():
    policy = {"id": "p", "encryption_required": True, "authentication_required": True, "allowed_key_sources": ["pqc"]}
    return Topology.model_validate({
        "topology_version": "tiny",
        "satellites": [{"id": "S1", "name": "S1", "capacity_mbps": 50.0}, {"id": "S2", "name": "S2", "capacity_mbps": 50.0}],
        "gateways": [{"id": "G1", "name": "G1", "capacity_mbps": 100.0}],
        "terminals": [{"id": "T1", "name": "T1"}],
        "clients": [{"id": "C1", "priority": 3, "bandwidth_mbps": 10.0, "rto_seconds": 60.0, "security_policy": policy}],
        "routes": [
            {"id": "R1", "satellite_id": "S1", "gateway_id": "G1", "terminal_id": "T1", "client_id": "C1", "capacity_mbps": 50.0},
            {"id": "R2", "satellite_id": "S2", "gateway_id": "G1", "terminal_id": "T1", "client_id": "C1", "capacity_mbps": 50.0},
        ],
        "failure_domains": [], "key_providers": [{"id": "PQC", "source": "pqc", "status": "available"}],
        "security_policies": [policy],
    })


def test_recalculation_keeps_clients_on_their_previous_route():
    t = _two_route_topology()
    assert routes_of(solve(build_problem(t)))["C1"][0] == "R1"
    assert routes_of(solve(build_problem(t, previous={"C1": "R2"})))["C1"][0] == "R2"


def test_qkd_recovery_restores_military(topology, scenarios):
    exhausted = solve(scenarios["satellite_loss_qkd_exhausted"])
    previous = {a.client_id: a.route_id for a in exhausted.assignments}
    recovered = build_problem(topology, [incident(topology, IncidentType.SATELLITE_LOSS, "SAT-A")], previous=previous)
    assert "CL-MIL" in routes_of(solve(recovered))


# --- Invariants and determinism -----------------------------------------------------------------

@pytest.mark.parametrize("seed", range(8))
def test_hard_rules_hold_and_optimizer_beats_greedy(seed):
    problem = random_problem(seed)
    weights = priority_weights(problem)
    score = lambda s: sum(weights[a.client_id] for a in s.assignments)  # noqa: E731
    optimal, heuristic = solve(problem), greedy(problem)
    assert violations(problem, optimal) == []
    assert violations(problem, heuristic) == []
    assert score(optimal) >= score(heuristic)


def test_same_input_gives_same_plan(scenarios):
    problem = scenarios["satellite_loss_qkd_exhausted"]
    first = [a.key() for a in solve(problem).assignments]
    assert all([a.key() for a in solve(problem).assignments] == first for _ in range(10))


def test_no_candidates_returns_empty_plan(topology):
    problem = build_problem(topology, [incident(topology, IncidentType.SATELLITE_LOSS, s.id) for s in topology.satellites])
    solution = solve(problem)
    assert solution.assignments == [] and solution.solver_status == "OPTIMAL"


# --- P1 contract --------------------------------------------------------------------------------

def test_plan_matches_p1_contract(topology, scenarios):
    problem = scenarios["satellite_loss_qkd_exhausted"]
    plan = to_recovery_plan(problem, solve(problem), "run-12345678")
    RecoveryPlan.model_validate(plan.model_dump())
    route_clients = {r.id: r.client_id for r in topology.routes}
    assert all(route_clients[a.route_id] == a.client_id for a in plan.allocations)
    allocated = {a.route_id for a in plan.allocations}
    assert {r.route_id for r in plan.rejected_routes} == set(route_clients) - allocated
    assert sum(a.bandwidth_mbps for a in plan.allocations) == 75


def test_plan_never_contains_key_material(scenarios):
    problem = scenarios["satellite_loss_qkd_exhausted"]
    text = to_recovery_plan(problem, solve(problem), "run-12345678").model_dump_json().lower()
    assert "secret" not in text and "key_material" not in text


def test_integration_uses_live_key_status(topology):
    async def live_keys():
        return qkd_offline(topology)

    context = SimpleNamespace(
        run=RunReference(run_id="run-abcdef12", topology_version=topology.topology_version),
        topology=topology, incident=incident(topology, IncidentType.SATELLITE_LOSS, "SAT-A"), plan=None,
    )
    plan = asyncio.run(make_optimize(live_keys)(context))
    assert {a.client_id for a in plan.allocations} == {"CL-EMS", "CL-GOV", "CL-CI"}
    assert plan.run_id == "run-abcdef12"


def test_integration_ignores_failing_key_status(topology):
    async def broken():
        raise RuntimeError("P5 offline")

    context = SimpleNamespace(
        run=RunReference(run_id="run-abcdef12", topology_version=topology.topology_version),
        topology=topology, incident=incident(topology, IncidentType.SATELLITE_LOSS, "SAT-A"), plan=None,
    )
    plan = asyncio.run(make_optimize(broken)(context))
    assert {a.client_id for a in plan.allocations} == {"CL-MIL", "CL-EMS"}


def test_fixture_is_a_valid_p1_import(topology):
    from api.contracts import ImportTopologyRequest

    raw = json.loads((__import__("optimizer.scenarios", fromlist=["x"]).DEMO_TOPOLOGY).read_text(encoding="utf-8"))
    ImportTopologyRequest.model_validate({"topology": raw})
