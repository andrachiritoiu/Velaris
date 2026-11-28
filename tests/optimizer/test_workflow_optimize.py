"""End to end through P1's real app: import -> scan -> protect -> retest -> incident -> optimize."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from httpx import ASGITransport, AsyncClient

from main import create_app
from models.operations import RunStatus, TestResult as Evidence
from optimizer.integration import make_optimize
from optimizer.scenarios import DEMO_TOPOLOGY
from orchestration.integrations import Integrations


async def _no_findings(_context):
    return []


async def _protected(_context):
    return RunStatus.COMPLETED


async def _retest_passes(context):
    now = datetime.now(timezone.utc)
    return [Evidence(
        **context.run.model_dump(), test_name="stub-retest", expected=True, observed=True,
        verdict="pass", started_at=now, completed_at=now, evidence_ref="stub-evidence",
    )]


@asynccontextmanager
async def client_for(path, integrations):
    application = create_app(path, integrations=integrations)
    async with application.router.lifespan_context(application):
        async with AsyncClient(transport=ASGITransport(app=application), base_url="http://lab") as client:
            yield client


def test_optimize_endpoint_returns_p3_plan(tmp_path):
    integrations = Integrations(
        scan=_no_findings, protect=_protected, retest=_retest_passes, optimize=make_optimize(),
    )
    topology = json.loads(DEMO_TOPOLOGY.read_text(encoding="utf-8"))

    async def check():
        async with client_for(tmp_path / "state.sqlite3", integrations) as client:
            run = (await client.post("/api/topology/import", json={"topology": topology})).json()
            ref = {"run_id": run["run_id"], "topology_version": run["topology_version"]}
            for step in ("/api/security/scan", "/api/security/protect", "/api/security/retest"):
                assert (await client.post(step, json=ref)).status_code == 200, step
            response = await client.post("/api/incidents", json={**ref, "type": "satellite_loss", "target_id": "SAT-A"})
            assert response.status_code == 201
            response = await client.post("/api/recovery/optimize", json=ref)
            assert response.status_code == 200, response.text
            plan = response.json()
            assert {a["client_id"] for a in plan["allocations"]} == {"CL-MIL", "CL-EMS"}
            assert all(a["key_source"] == "qkd_emulated" for a in plan["allocations"])
            assert (await client.get(f"/api/runs/{run['run_id']}")).json()["stage"] == "planned"

    asyncio.run(check())
