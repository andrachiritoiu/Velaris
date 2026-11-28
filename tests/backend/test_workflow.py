import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from models.operations import RecoveryPlan, RecoveryReceipt, Report, RunStatus, TestResult as Evidence
from orchestration.adapters.qkd import qkd_key_status
from orchestration.integrations import DependencyUnavailable, Integrations
from orchestration.storage import StateStore
from test_contracts import client_for, topology


NOW = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
SCAN_FINDING = {
    "route_id": "route-1", "finding": "plaintext", "severity": "high",
    "observed_encryption": "plaintext", "status": "observed",
}


def evidence(context, test_name, *, passes=True):
    return Evidence(
        **context.run.model_dump(), test_name=test_name, expected=True, observed=passes,
        started_at=NOW, completed_at=NOW, verdict="pass" if passes else "fail",
        evidence_ref=f"test-fixture:{test_name}:{passes}",
    )


async def imported_run(client):
    response = await client.post("/api/topology/import", json={"topology": topology()})
    assert response.status_code == 201
    return {key: response.json()[key] for key in ("run_id", "topology_version")}


def test_complete_workflow_persists_observed_artifacts_and_handles_restart(tmp_path):
    database = tmp_path / "state.sqlite3"
    operation_ids = []
    validation_attempts = 0

    async def scan(context):
        operation_ids.append(context.operation_id)
        return [SCAN_FINDING]

    async def protect(context):
        assert context.findings[0].finding == "plaintext"
        operation_ids.append(context.operation_id)
        return RunStatus.COMPLETED

    async def retest(context):
        return [evidence(context, "retest")]

    async def risks(_topology):
        return [{"client_id": "cl-1", "route_ids": [], "finding": "no_alternative",
                 "severity": "medium", "message": "Fixture risk"}]

    async def key_status():
        return [{"id": "lab-qkd", "source": "qkd_emulated", "status": "available"}]

    async def optimize(context):
        assert context.incident.target_id == "sat-1"
        return RecoveryPlan(
            **context.run.model_dump(), plan_id="plan-1", version="p1", created_at=NOW,
            allocations=[], rejected_routes=[{"route_id": "route-1", "reason": "Synthetic incident"}],
        )

    async def execute(context):
        return RecoveryReceipt(
            **context.run.model_dump(), plan_id=context.plan.plan_id,
            plan_version=context.plan.version, status="completed",
        )

    async def validate(context):
        nonlocal validation_attempts
        validation_attempts += 1
        operation_ids.append(context.operation_id)
        assert context.receipt.status == RunStatus.COMPLETED
        return [evidence(context, "validation", passes=validation_attempts > 1)]

    async def report(context):
        return Report(
            **context.run.model_dump(), generated_at=NOW, results=list(context.results),
            restorations=[], estimated_cost=None, limitations=["Synthetic test fixture"],
            evidence_refs=[item.evidence_ref for item in context.results],
        )

    async def check():
        adapters = Integrations(
            scan=scan, protect=protect, retest=retest, graph_risks=risks, key_status=key_status,
            optimize=optimize, execute=execute, validate=validate, report=report,
        )
        async with client_for(database, adapters) as client:
            run = await imported_run(client)
            assert (await client.get("/api/topology/risks")).json()["findings"][0]["route_ids"] == []
            assert (await client.get("/api/keys/status")).json()["providers"] == [
                {"id": "lab-qkd", "source": "qkd_emulated", "status": "available"}
            ]
            assert (await client.post("/api/security/scan", json=run)).status_code == 200
            assert (await client.post("/api/security/protect", json=run)).status_code == 200
            assert (await client.post("/api/security/retest", json=run)).status_code == 200

            target = {**run, "type": "satellite_loss", "target_id": "missing"}
            assert (await client.post("/api/incidents", json=target)).status_code == 404
            target["target_id"] = "sat-1"
            incident = await client.post("/api/incidents", json=target)
            assert incident.status_code == 201
            assert incident.json()["target_id"] == "sat-1"
            assert (await client.post("/api/recovery/optimize", json=run)).status_code == 200

            plan = {**run, "plan_id": "plan-1", "plan_version": "stale"}
            assert (await client.post("/api/recovery/execute", json=plan)).status_code == 409
            assert (await client.post("/api/recovery/execute", json={**plan, "plan_version": "p1"})).status_code == 202

            assert (await client.post("/api/recovery/validate", json=run)).status_code == 409
            state_url = f"/api/runs/{run['run_id']}"
            failed = (await client.get(state_url)).json()
            assert (failed["stage"], failed["status"]) == ("recovered", "failed")
            assert (await client.post("/api/reports/generate", json=run)).status_code == 409
            assert (await client.post("/api/recovery/validate", json=run)).status_code == 200
            persisted_report = await client.post("/api/reports/generate", json=run)
            assert persisted_report.status_code == 201
            assert [row["verdict"] for row in persisted_report.json()["results"]] == ["pass", "fail", "pass"]

        async with client_for(database) as client:
            completed = (await client.get(state_url)).json()
            assert (completed["stage"], completed["status"], completed["active_step"]) == ("reported", "completed", None)
            reports = (await client.get("/api/reports", params={"run_id": run["run_id"]})).json()["reports"]
            assert reports == [persisted_report.json()]
            results = (await client.get("/api/results")).json()["results"]
            assert results == reports[0]["results"]
        assert len(operation_ids) == 4
        assert operation_ids[-1] == operation_ids[-2]

    asyncio.run(check())


def test_concurrent_calls_claim_only_one_step(tmp_path):
    async def check():
        started = asyncio.Event()
        release = asyncio.Event()
        calls = 0

        async def scan(_context):
            nonlocal calls
            calls += 1
            started.set()
            await release.wait()
            return [SCAN_FINDING]

        async with client_for(tmp_path / "state.sqlite3", Integrations(scan=scan)) as client:
            run = await imported_run(client)
            first = asyncio.create_task(client.post("/api/security/scan", json=run))
            await asyncio.wait_for(started.wait(), timeout=2)
            try:
                pending = (await client.get(f"/api/runs/{run['run_id']}")).json()
                assert (pending["stage"], pending["status"], pending["active_step"]) == ("imported", "running", "detected")
                assert (await client.post("/api/security/scan", json=run)).status_code == 409
            finally:
                release.set()
                response = await first
            assert response.status_code == 200
            assert (await client.post("/api/security/scan", json=run)).status_code == 409
            assert calls == 1

    asyncio.run(check())


def test_unavailable_and_invalid_adapters_leave_state_retriable_without_leaking_errors(tmp_path):
    database = tmp_path / "state.sqlite3"

    async def unavailable(_context):
        raise DependencyUnavailable("private-material-sentinel")

    async def broken(_context):
        raise RuntimeError("private-material-sentinel")

    async def wrong_route(_context):
        return [{**SCAN_FINDING, "route_id": "not-in-topology"}]

    async def valid(_context):
        return [SCAN_FINDING]

    async def check():
        async with client_for(database, Integrations(scan=unavailable)) as client:
            run = await imported_run(client)
            response = await client.post("/api/security/scan", json=run)
            assert response.status_code == 503
            assert "private-material-sentinel" not in response.text
            persisted = StateStore(database).get_run(run["run_id"]).state
            assert (persisted["stage"], persisted["status"]) == ("imported", "unavailable")

        for adapter in (broken, wrong_route):
            async with client_for(database, Integrations(scan=adapter)) as client:
                response = await client.post("/api/security/scan", json=run)
                assert response.status_code == 502
                assert response.json()["error"]["code"] == "integration_failed"
                assert "private-material-sentinel" not in response.text
                persisted = StateStore(database).get_run(run["run_id"]).state
                assert (persisted["stage"], persisted["status"], persisted["findings"]) == ("imported", "failed", [])

        async with client_for(database, Integrations(scan=valid)) as client:
            assert (await client.post("/api/security/scan", json=run)).status_code == 200

    asyncio.run(check())


def test_p5_status_projects_only_public_metadata(tmp_path):
    links = [
        SimpleNamespace(link_id="ready", online=True, pool=SimpleNamespace(available=1)),
        SimpleNamespace(link_id="empty", online=True, pool=SimpleNamespace(available=0)),
        SimpleNamespace(link_id="offline", online=False, pool=SimpleNamespace(available=2)),
    ]
    links[0].private_data = "private-material-sentinel"

    async def check():
        adapters = Integrations(key_status=qkd_key_status(lambda: links))
        async with client_for(tmp_path / "state.sqlite3", adapters) as client:
            response = await client.get("/api/keys/status")
            assert response.status_code == 200
            assert response.json() == {"providers": [
                {"id": "ready", "source": "qkd_emulated", "status": "available"},
                {"id": "empty", "source": "qkd_emulated", "status": "unavailable"},
                {"id": "offline", "source": "qkd_emulated", "status": "unavailable"},
            ]}
            assert "private-material-sentinel" not in response.text

    asyncio.run(check())


def test_cancelled_operation_stays_incomplete_across_restart(tmp_path):
    database = tmp_path / "state.sqlite3"

    async def check():
        started = asyncio.Event()

        async def scan(_context):
            started.set()
            await asyncio.Event().wait()

        async with client_for(database, Integrations(scan=scan)) as client:
            run = await imported_run(client)
            action = asyncio.create_task(client.post("/api/security/scan", json=run))
            await asyncio.wait_for(started.wait(), timeout=2)
            action.cancel()
            with pytest.raises(asyncio.CancelledError):
                await action

        async with client_for(database, Integrations(scan=scan)) as client:
            state = (await client.get(f"/api/runs/{run['run_id']}")).json()
            assert (state["stage"], state["status"], state["active_step"]) == (
                "imported", "running", "detected",
            )
            assert (await client.post("/api/security/scan", json=run)).status_code == 409

    asyncio.run(check())
