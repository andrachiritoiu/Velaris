"""Exercise P1 against the real P5 manager and its namespaced router."""

import asyncio
from datetime import datetime, timezone

from httpx import ASGITransport, AsyncClient

from main import create_app
from orchestration.adapters import key_manager
from orchestration.integrations import Integrations
from test_contracts import topology


def test_real_qkd_manager_routes_and_incident(tmp_path, monkeypatch):
    # Exercise the explicit missing-PQC mode on every machine.
    monkeypatch.setattr(key_manager, "native_liboqs_present", lambda: False)

    async def scan(_context):
        return []

    async def protect(_context):
        return "completed"

    async def retest(context):
        now = datetime.now(timezone.utc)
        return [{
            **context.run.model_dump(), "test_name": "workflow_fixture", "expected": True,
            "observed": True, "verdict": "pass", "started_at": now, "completed_at": now,
            "evidence_ref": "test-fixture:workflow",
        }]

    app = create_app(tmp_path / "qkd.sqlite3", integrations=Integrations(
        scan=scan, protect=protect, retest=retest,
    ))

    async def check():
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://lab") as client:
                simple = (await client.get("/api/keys/status")).json()["providers"]
                detail = (await client.get("/api/keys/qkd/status")).json()
                expected = {"QKD-GW-BUC", "QKD-GW-FRA", "QKD-GW-BTZ"}
                assert {item["id"] for item in simple} == {link["link_id"] for link in detail["links"]} == expected
                assert all(set(item) == {"id", "source", "status"} for item in simple)
                assert detail["qkd_emulated"] and detail["audit_valid"]
                assert detail["pqc_configured"] is False
                assert (await client.get("/api/keys/qkd/metrics")).status_code == 200

                payload = topology()
                payload["key_providers"] = [{"id": link, "source": "qkd_emulated"} for link in sorted(expected)]
                imported = await client.post("/api/topology/import", json={"topology": payload})
                assert imported.status_code == 201
                reference = {name: imported.json()[name] for name in ("run_id", "topology_version")}
                for step in ("scan", "protect", "retest"):
                    assert (await client.post(f"/api/security/{step}", json=reference)).status_code == 200

                incident = await client.post("/api/incidents", json={
                    **reference, "type": "qkd_unavailable", "target_id": "QKD-GW-FRA",
                })
                assert incident.status_code == 201
                assert incident.json()["target_id"] == "QKD-GW-FRA"

                after = (await client.get("/api/keys/qkd/status")).json()
                by_id = {link["link_id"]: link for link in after["links"]}
                assert by_id["QKD-GW-FRA"]["online"] is False
                assert by_id["QKD-GW-FRA"]["pool"]["available"] == 0
                assert all(by_id[name]["online"] for name in expected - {"QKD-GW-FRA"})
                assert after["audit_valid"]
                audit = (await client.get("/api/keys/qkd/audit")).json()
                assert any(event["link_id"] == "QKD-GW-FRA" and event["event"] == "fault_injected" for event in audit)
                assert not any(
                    field in str(audit) for field in ("key_bytes", "key_material", "traffic_key", "shared_secret")
                )

    asyncio.run(check())
