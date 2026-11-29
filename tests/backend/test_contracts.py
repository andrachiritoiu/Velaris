import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path

from httpx import ASGITransport, AsyncClient
import pytest
from pydantic import ValidationError

from main import app, create_app
from models.operations import TestResult as Result
from models.topology import Client, Topology
from orchestration.storage import StateStore


def topology(version="v1"):
    policy = {
        "id": "continuity",
        "encryption_required": True,
        "authentication_required": True,
        "allowed_key_sources": ["qkd_emulated", "pqc"],
    }
    return {
        "topology_version": version,
        "satellites": [{"id": "sat-1", "name": "Lab satellite", "capacity_mbps": 12}],
        "gateways": [{"id": "gw-1", "name": "Lab gateway", "capacity_mbps": 12}],
        "terminals": [{"id": "tm-1", "name": "Lab terminal"}],
        "clients": [{
            "id": "cl-1", "priority": 5, "bandwidth_mbps": 10,
            "rto_seconds": 30, "security_policy": policy.copy(),
        }],
        "routes": [{
            "id": "route-1", "satellite_id": "sat-1", "gateway_id": "gw-1",
            "terminal_id": "tm-1", "client_id": "cl-1", "capacity_mbps": 10,
            "failure_domains": ["lab-site"],
        }],
        "failure_domains": [{"id": "lab-site"}],
        "key_providers": [{"id": "lab-qkd", "source": "qkd_emulated"}],
        "security_policies": [policy],
    }


@asynccontextmanager
async def client_for(path, integrations=None):
    application = create_app(path, integrations=integrations, enable_qkd=False)
    async with application.router.lifespan_context(application):
        async with AsyncClient(transport=ASGITransport(app=application), base_url="http://lab") as client:
            yield client


def test_openapi_matches_running_app():
    schema = app.openapi()
    snapshot = Path(__file__).resolve().parents[2] / "api" / "openapi.json"
    assert json.loads(snapshot.read_text(encoding="utf-8")) == schema
    expected_paths = {
        "/health": "get",
        "/api/topology": "get",
        "/api/topology/import": "post",
        "/api/topology/risks": "get",
        "/api/runs/{run_id}": "get",
        "/api/runs/{run_id}/evidence/{evidence_ref}": "get",
        "/api/runs/{run_id}/response-brief": "post",
        "/api/lab/demo": "post",
        "/api/security/scan": "post",
        "/api/security/protect": "post",
        "/api/security/retest": "post",
        "/api/keys/status": "get",
        "/api/keys/qkd/status": "get",
        "/api/keys/qkd/audit": "get",
        "/api/keys/qkd/metrics": "get",
        "/api/incidents": "post",
        "/api/recovery/optimize": "post",
        "/api/recovery/execute": "post",
        "/api/recovery/validate": "post",
        "/api/reports/generate": "post",
        "/api/results": "get",
        "/api/reports": "get",
        "/api/security/reports": "get",
        "/api/security/reports/{report_id}": "get",
        "/api/security/reports/{report_id}/export/json": "get",
        "/api/security/reports/{report_id}/export/pdf": "get",
        "/api/simulations/{simulation_id}/security-report": "get",
        "/api/space/galileo": "get",
        "/api/space/copernicus": "get",
        "/api/security/benchmarks": ["post", "get"],
        "/api/security/benchmarks/{benchmark_id}": "get",
        "/api/security/benchmarks/{benchmark_id}/export/json": "get",
        "/api/security/benchmarks/{benchmark_id}/export/csv": "get",
    }
    assert {path: list(methods) for path, methods in schema["paths"].items()} == {
        path: method if isinstance(method, list) else [method]
        for path, method in expected_paths.items()
    }
    expected_operations = sum(
        len(method) if isinstance(method, list) else 1
        for method in expected_paths.values()
    )
    assert len({operation["operationId"] for path in schema["paths"].values() for operation in path.values()}) == expected_operations
    required_models = {
        "Satellite", "Gateway", "Terminal", "Client", "Route", "Incident",
        "SecurityPolicy", "Topology", "Finding", "RecoveryPlan", "TestResult", "Report",
    }
    assert required_models <= schema["components"]["schemas"].keys()


def test_topology_endpoints_persist_runs_and_versions(tmp_path):
    database = tmp_path / "state.sqlite3"

    async def check():
        async with client_for(database) as client:
            assert (await client.get("/health")).json() == {"status": "ok"}
            assert (await client.get("/api/topology")).status_code == 404

            imported = await client.post("/api/topology/import", json={"topology": topology()})
            assert imported.status_code == 201
            run = imported.json()
            assert (run["topology_version"], run["stage"], run["status"]) == ("v1", "imported", "pending")
            assert StateStore(database).get_run(run["run_id"]).state == run

            changed = topology()
            changed["satellites"][0]["capacity_mbps"] = 16
            conflict = await client.post("/api/topology/import", json={"topology": changed})
            assert conflict.status_code == 409
            assert conflict.json()["error"]["code"] == "conflict"
            assert (await client.post("/api/topology/import", json={"topology": topology("v2")})).status_code == 201

        async with client_for(database) as client:
            assert (await client.get("/api/topology")).json()["topology_version"] == "v2"
            stored = (await client.get("/api/topology", params={"topology_version": "v1"})).json()
            assert stored["satellites"][0]["capacity_mbps"] == 12
            assert stored["routes"][0]["security_status"] == "UNVERIFIED"
            assert stored["routes"][0]["key_source"] is None

    asyncio.run(check())


def test_typed_errors_and_unavailable_operations(tmp_path):
    async def check():
        async with client_for(tmp_path / "db.sqlite3") as client:
            invalid = await client.post("/api/topology/import", content='{"unexpected": "secret-sentinel"}')
            assert invalid.status_code == 422
            assert invalid.json() == {
                "error": {"code": "validation_error", "message": "Request does not match the API contract"}
            }
            assert "secret-sentinel" not in invalid.text
            assert (await client.post("/api/topology/import", content="{bad-json")).status_code == 422

            verified = topology()
            verified["routes"][0]["security_status"] = "VERIFIED"
            assert (await client.post("/api/topology/import", json={"topology": verified})).status_code == 422

            body = {"run_id": "missing", "topology_version": "v1"}
            missing = await client.post("/api/security/scan", json=body)
            assert missing.status_code == 404
            assert missing.json()["error"]["code"] == "missing_resource"

            response = await client.post("/api/topology/import", json={"topology": topology()})
            body["run_id"] = response.json()["run_id"]
            stale = await client.post("/api/security/scan", json={**body, "topology_version": "stale"})
            assert stale.status_code == 409
            assert stale.json()["error"]["code"] == "conflict"

            for response in (
                await client.get("/api/topology/risks"),
                await client.post("/api/security/scan", json=body),
                await client.get("/api/keys/status"),
            ):
                assert response.status_code == 503
                assert response.json()["error"]["code"] == "dependency_unavailable"

            unchanged = (await client.get(f"/api/runs/{body['run_id']}")).json()
            assert (unchanged["stage"], unchanged["status"], unchanged["active_step"]) == (
                "imported", "unavailable", None,
            )
            invalid_order = await client.post("/api/security/protect", json=body)
            assert invalid_order.status_code == 409
            assert (await client.get("/api/results", params={"run_id": body["run_id"]})).json() == {"results": []}
            assert (await client.get("/api/reports")).json() == {"reports": []}

    asyncio.run(check())


@pytest.mark.parametrize("collection", ["satellites", "routes", "failure_domains", "security_policies"])
def test_duplicate_topology_identifiers_are_rejected(collection):
    payload = topology()
    payload[collection].append(payload[collection][0])
    with pytest.raises(ValidationError, match="Duplicate identifiers"):
        Topology.model_validate(payload)


@pytest.mark.parametrize("field", ["satellite_id", "gateway_id", "terminal_id", "client_id"])
def test_dangling_route_identifier_is_rejected(field):
    payload = topology()
    payload["routes"][0][field] = "missing"
    with pytest.raises(ValidationError, match="unknown member"):
        Topology.model_validate(payload)


def test_failure_domain_and_policy_references_are_validated():
    payload = topology()
    payload["satellites"][0]["failure_domains"] = ["missing"]
    with pytest.raises(ValidationError, match="Unknown failure domain"):
        Topology.model_validate(payload)

    payload = topology()
    payload["clients"][0]["security_policy"]["authentication_required"] = False
    with pytest.raises(ValidationError, match="registered policy"):
        Topology.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", " untrimmed"), ("priority", True), ("priority", "5"), ("priority", 6),
        ("bandwidth_mbps", -1), ("bandwidth_mbps", float("nan")),
        ("rto_seconds", 0), ("rto_seconds", float("inf")),
    ],
)
def test_client_values_are_strict_and_finite(field, value):
    payload = topology()["clients"][0]
    with pytest.raises(ValidationError):
        Client.model_validate({**payload, field: value})


def test_passing_result_requires_a_completed_observation_and_evidence():
    payload = {
        "run_id": "run-1", "topology_version": "v1", "test_name": "integrity",
        "expected": True, "observed": None, "started_at": "2026-11-28T12:00:00+02:00",
        "verdict": "pass",
    }
    with pytest.raises(ValidationError, match="requires expected and observed values"):
        Result.model_validate(payload)

    unknown = Result.model_validate({**payload, "verdict": "unknown"})
    assert unknown.observed is None and unknown.evidence_ref is None

    verified = {
        **payload, "observed": True, "completed_at": "2026-11-28T10:01:00Z", "evidence_ref": "lab-evidence-1",
    }
    result = Result.model_validate(verified)
    assert result.observed is True
    assert result.model_dump(mode="json")["started_at"] == "2026-11-28T10:00:00Z"

    with pytest.raises(ValidationError, match="boolean observation must match"):
        Result.model_validate({**verified, "observed": False})

    with pytest.raises(ValidationError, match="Completion cannot precede start"):
        Result.model_validate({**verified, "completed_at": "2026-11-28T09:59:59Z"})
