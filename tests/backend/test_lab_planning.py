import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from graph.p1_adapter import graph_risks_hook
from models.operations import Incident, RecoveryReceipt, RunReference, RunStage, TestResult as Observation
from models.topology import KeySource, Topology
from orchestration.adapters.lab_planning import demo_topology, graph_risks, make_report, plan_recovery
from orchestration.integrations import LabContext


NOW = datetime(2026, 11, 28, 15, tzinfo=timezone.utc)
PQC = KeySource.PQC
QKD = KeySource.QKD_EMULATED


def context_for_demo():
    topology = demo_topology()
    return LabContext(
        run=RunReference(run_id="lab-test-run", topology_version=topology.topology_version),
        topology=topology, operation_id="lab-test-run:planned", stage=RunStage.INCIDENT,
        findings=(), incident=None, plan=None, receipt=None, results=(),
    )


def test_lab_risk_uses_imported_paths_and_shared_terminal():
    context = context_for_demo()
    command, = asyncio.run(graph_risks(context.topology))
    assert command.client_id == "command"
    assert command.finding == "SPOF"
    assert command.route_ids == ["command-backup", "command-primary"]


def test_lab_risk_uses_native_p2_results_for_the_shipped_topology():
    data = Path(__file__).resolve().parents[2] / "data"
    topology = Topology.model_validate_json((data / "topology_demo.p1.json").read_bytes())
    native = graph_risks_hook(data / "topology_demo.json", data / "galileo")
    assert asyncio.run(graph_risks(topology)) == asyncio.run(native(topology))


def test_baseline_blocks_quarantined_route_and_unauthorized_pqc():
    context = context_for_demo()
    incident = Incident(
        **context.run.model_dump(), id="test-incident", type="gateway_quarantined",
        target_id="gw-primary", timestamp=NOW,
    )
    context = replace(context, incident=incident)
    plan = plan_recovery(context, {route.id: (PQC,) for route in context.topology.routes}, {})
    allocation, = plan.allocations
    assert plan.version == "baseline-v1"
    assert (allocation.route_id, allocation.key_source) == ("emergency-backup", PQC)
    assert {row.route_id: row.reason for row in plan.rejected_routes} == {
        "command-backup": "QKD_KEY_UNAVAILABLE", "command-primary": "ROUTE_UNAVAILABLE",
        "emergency-primary": "ROUTE_UNAVAILABLE",
    }


def test_baseline_enforces_per_gateway_key_budget_then_falls_back():
    context = context_for_demo()
    plan = plan_recovery(context, {"command-primary": (QKD,), "emergency-primary": (QKD, PQC)}, {"gw-primary": 1})
    assert [(row.route_id, row.key_source) for row in plan.allocations] == [
        ("command-primary", QKD), ("emergency-primary", PQC),
    ]


def test_baseline_enforces_shared_capacity_and_fractional_demand():
    context = context_for_demo()
    context.topology.clients[0].bandwidth_mbps = 30.25
    context.topology.gateways[0].capacity_mbps = 50.0
    plan = plan_recovery(context, {"command-primary": (QKD,), "emergency-primary": (PQC,)}, {"gw-primary": 1})
    allocation, = plan.allocations
    assert allocation.route_id == "command-primary"
    assert {row.route_id: row.reason for row in plan.rejected_routes}["emergency-primary"] == "CAPACITY_EXCEEDED"


def test_baseline_enforces_terminal_capacity_shared_across_clients():
    context = context_for_demo()
    routes = {route.id: route for route in context.topology.routes}
    routes["command-primary"].terminal_id = routes["emergency-primary"].terminal_id
    routes["command-primary"].capacity_mbps = 40
    routes["emergency-primary"].capacity_mbps = 40
    plan = plan_recovery(context, {"command-primary": (QKD,), "emergency-primary": (PQC,)}, {"gw-primary": 1})
    assert [row.route_id for row in plan.allocations] == ["command-primary"]
    assert {row.route_id: row.reason for row in plan.rejected_routes}["emergency-primary"] == "CAPACITY_EXCEEDED"


def test_initial_protection_prefers_a_route_until_shared_capacity_forces_an_alternative():
    context = replace(context_for_demo(), stage=RunStage.DETECTED, operation_id="lab-test-run:protected")
    sources = {"command-primary": (QKD,), "emergency-primary": (PQC,), "emergency-backup": (PQC,)}
    preferred = {"emergency": "emergency-primary"}
    plan = plan_recovery(context, sources, {"gw-primary": 1}, preferred_routes=preferred)
    assert [row.route_id for row in plan.allocations] == ["command-primary", "emergency-primary"]

    context.topology.satellites[0].capacity_mbps = 40
    plan = plan_recovery(context, sources, {"gw-primary": 1}, preferred_routes=preferred)
    assert [row.route_id for row in plan.allocations] == ["command-primary", "emergency-backup"]
    assert {row.route_id: row.reason for row in plan.rejected_routes}["emergency-primary"] == "CAPACITY_EXCEEDED"


def test_recovery_reserves_active_capacity_before_higher_priority_replacements():
    context = context_for_demo()
    context.topology.clients[0].priority = 1
    context.topology.satellites[0].capacity_mbps = 40
    eligible = {"command-primary": (QKD,), "emergency-primary": (PQC,)}
    plan = plan_recovery(context, eligible, {"gw-primary": 1}, retained_routes={"emergency": "emergency-primary"})
    assert [row.route_id for row in plan.allocations] == ["emergency-primary"]
    assert {row.route_id: row.reason for row in plan.rejected_routes}["command-primary"] == "CAPACITY_EXCEEDED"


def test_report_requires_accepted_observation_and_completed_plan_receipt():
    context = context_for_demo()
    plan = plan_recovery(context, {"emergency-backup": (PQC,)}, {})
    result = Observation(
        **context.run.model_dump(), test_name="recovery:emergency-backup", expected=True, observed=True,
        verdict="pass", started_at=NOW, completed_at=NOW, evidence_ref="evidence:accepted",
    )
    receipt = RecoveryReceipt(
        **context.run.model_dump(), plan_id=plan.plan_id, plan_version=plan.version, status="completed",
    )
    context = replace(context, plan=plan, receipt=receipt, results=(result,))
    report = make_report(context, {"emergency": 2.25, "command": 0.1})
    command, emergency = report.restorations
    assert (command.observed_restore_seconds, command.sla_met) == (None, None)
    assert (emergency.observed_restore_seconds, emergency.sla_met) == (2.25, False)
    assert report.results == [result]
    assert report.evidence_refs == ["evidence:accepted"]
    assert make_report(replace(context, results=()), {"emergency": 0.1}).restorations[1].observed_restore_seconds is None
