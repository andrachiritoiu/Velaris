import asyncio
import json

from httpx import ASGITransport, AsyncClient, MockTransport, Response
import pytest

from main import create_app
from orchestration import response_brief
from orchestration.adapters.lab_planning import demo_topology


def test_brief_cites_receiver_evidence_and_keeps_qkd_only_service_blocked(tmp_path):
    app = create_app(tmp_path / "response.sqlite3", lab_mode="p6", enable_qkd=False)

    async def check():
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://lab") as client:
                demo = await client.post("/api/lab/demo?incident_type=qkd_unavailable")
                assert demo.status_code == 201, demo.text
                run_id = demo.json()["run"]["run_id"]
                path = f"/api/runs/{run_id}"
                before = app.state.workflow.store.get_run(run_id)
                response = await client.post(f"{path}/response-brief")
                assert response.status_code == 200, response.text
                brief = response.json()
                assert brief["source_revision"] == before.revision
                assert brief["analysis"] == "playbook"
                assert app.state.workflow.store.get_run(run_id) == before
                services = {item["client_id"]: item for item in brief["services"]}
                assert (services["emergency"]["status"], services["emergency"]["key_source"]) == ("restored", "pqc")
                assert services["emergency"]["observed_restore_seconds"] is not None
                assert services["command"]["status"] == "blocked"
                assert services["command"]["observed_restore_seconds"] is None
                assert "QKD_KEY_UNAVAILABLE" in services["command"]["reasons"]
                assert {"escalate", "key-outage", "verify"} <= {item["id"] for item in brief["actions"]}
                for reference in {item["evidence_ref"] for item in brief["facts"] + brief["services"] if item["evidence_ref"]}:
                    assert (await client.get(f"{path}/evidence/{reference}")).status_code == 200

    asyncio.run(check())


@pytest.mark.parametrize(("model_facts", "expected_analysis"), [([1], "local_model_assisted"), ([999], "model_unavailable")])
def test_brief_preserves_scan_only_scope_and_validates_local_model(tmp_path, monkeypatch, model_facts, expected_analysis):
    monkeypatch.setenv("ORBITALSHIELD_SOC_MODEL", "test-local-model")
    app = create_app(tmp_path / "scan.sqlite3", lab_mode="p6", enable_qkd=False)

    async def check():
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://lab") as client:
                topology = demo_topology().model_dump(mode="json")
                imported = (await client.post("/api/topology/import", json={"topology": topology})).json()
                run = {key: imported[key] for key in ("run_id", "topology_version")}
                endpoint = f"/api/runs/{run['run_id']}/response-brief"
                assert (await client.post(endpoint)).status_code == 409
                assert (await client.post("/api/security/scan", json=run)).status_code == 200
                default = (await client.post(endpoint)).json()

                def local_model(request):
                    assert str(request.url) == "http://127.0.0.1:11434/api/chat"
                    data = json.loads(request.content)
                    review = data["messages"][1]["content"]
                    assert data["model"] == "test-local-model" and data["stream"] is False
                    assert data["format"]["additionalProperties"] is False
                    assert run["run_id"] not in review and "emergency-primary" not in review and "command-primary" not in review
                    return Response(200, json={"message": {"content": json.dumps({"facts": model_facts, "actions": ["verify"]})}})

                monkeypatch.setattr(response_brief.httpx, "AsyncClient", lambda **kwargs: AsyncClient(
                    transport=MockTransport(local_model), **kwargs,
                ))
                response = await client.post(endpoint, params={"use_model": "true"})
                assert response.status_code == 200, response.text
                brief = response.json()
                assert brief["analysis"] == expected_analysis
                assert all(item["status"] == "not_assessed" for item in brief["services"])
                assert any("No simulated incident" in gap for gap in brief["gaps"])
                assert brief["actions"] == default["actions"]
                if expected_analysis == "local_model_assisted":
                    assert brief["facts"] == list(reversed(default["facts"]))
                else:
                    assert brief["facts"] == default["facts"]

    asyncio.run(check())
