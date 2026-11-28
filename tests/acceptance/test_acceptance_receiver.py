"""P8: reports from the integrated p6 lab must match what the lab receiver recorded (synthetic lab, QKD emulated)."""
import asyncio
import json
import sys
from hashlib import sha256
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
pytest.importorskip("networkx")
pytest.importorskip("ortools")
pytest.importorskip("cryptography.hazmat.primitives.asymmetric.mldsa")

from httpx import ASGITransport, AsyncClient  # noqa: E402

from api.contracts import ReportsResponse  # noqa: E402
from main import create_app  # noqa: E402
from orchestration.adapters.lab_planning import demo_topology  # noqa: E402
from orchestration.adapters.pqc import native_liboqs_present  # noqa: E402
from test_acceptance_contract import report_problems  # noqa: E402

pytestmark = pytest.mark.skipif(not native_liboqs_present(), reason="native liboqs is not installed")
INCIDENTS = ("gateway_quarantined", "satellite_loss", "qkd_unavailable")


def with_lab(database, use):
    async def run():
        app = create_app(database, lab_mode="p6")
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://lab", timeout=60) as client:
                return await use(client)
    return asyncio.run(run())


@pytest.fixture(scope="module", params=INCIDENTS)
def demo(request, tmp_path_factory):
    async def use(client):
        response = await client.post("/api/lab/demo", params={"incident_type": request.param})
        assert response.status_code == 201, response.text
        data = response.json()
        run_id = data["run"]["run_id"]
        data["saved"] = (await client.get("/api/reports", params={"run_id": run_id})).json()
        data["proofs"] = {}
        for reference in data["report"]["evidence_refs"]:
            proof = await client.get(f"/api/runs/{run_id}/evidence/{reference}")
            assert proof.status_code == 200
            data["proofs"][reference] = proof.json()
        return data
    return with_lab(tmp_path_factory.mktemp("p8") / "state.sqlite3", use)


def verdict_event(demo, delivery_id):
    event, = [e for e in demo["events"] if e["type"] == "receiver_verdict" and e["delivery_id"] == delivery_id]
    return event


def test_saved_report_follows_p8_rules(demo):
    saved = ReportsResponse.model_validate(demo["saved"]).reports
    assert [report.model_dump(mode="json") for report in saved] == [demo["report"]]
    assert report_problems(saved[0]) == []


def test_every_result_matches_receiver_journal(demo):
    for result in demo["report"]["results"]:
        observation = result["observation"]
        event = verdict_event(demo, observation["delivery_id"])
        assert (event["index"], event["route_id"], event["outcome"]) == (
            observation["receiver_event_index"], observation["route_id"], observation["receiver_outcome"])


def test_evidence_reference_is_a_hash_of_the_saved_proof(demo):
    for result in demo["report"]["results"]:
        proof = dict(demo["proofs"][result["evidence_ref"]])
        assert proof.pop("evidence_ref") == result["evidence_ref"]
        canonical = json.dumps(proof, sort_keys=True, separators=(",", ":")).encode()
        assert result["evidence_ref"] == "p6-" + sha256(canonical).hexdigest()
        assert proof["passed"] is (result["verdict"] == "pass")
        assert proof["receiver_verdict"]["delivery_id"] == result["observation"]["delivery_id"]


def test_restore_times_recompute_from_journal(demo):
    incident, = [e for e in demo["events"] if e["type"] == "incident"]
    routes = {item["client_id"]: item["route_id"] for item in demo["plan"]["allocations"]}
    results = {result["test_name"]: result for result in demo["report"]["results"]}
    timed = [row for row in demo["report"]["restorations"] if row["observed_restore_seconds"] is not None]
    assert timed
    for row in timed:
        observation = results[f"recovery:{routes[row['client_id']]}"]["observation"]
        event = verdict_event(demo, observation["delivery_id"])
        assert event["outcome"] == "ACCEPTED"
        assert (event["elapsed_ms"] - incident["elapsed_ms"]) / 1000 == pytest.approx(
            row["observed_restore_seconds"], abs=0.00001)


def test_client_without_a_time_is_explained(demo):
    served = {item["client_id"] for item in demo["plan"]["allocations"]}
    for row in demo["report"]["restorations"]:
        if row["observed_restore_seconds"] is not None:
            continue
        note, = [line for line in demo["report"]["limitations"] if line.startswith(f"Client {row['client_id']}:")]
        assert ("not restored" in note) is (row["client_id"] not in served)


@pytest.mark.xfail(reason="Open gap: with no usable recovery route, validation returns 409 and no report is produced")
def test_total_backup_failure_still_produces_a_report(tmp_path):
    async def use(client):
        topology = demo_topology().model_dump(mode="json")
        for route in topology["routes"]:
            if route["id"].endswith("-backup"):
                route["status"] = "unavailable"
        state = (await client.post("/api/topology/import", json={"topology": topology})).json()
        run = {key: state[key] for key in ("run_id", "topology_version")}
        for step in ("scan", "protect", "retest"):
            assert (await client.post(f"/api/security/{step}", json=run)).status_code == 200
        incident = {**run, "type": "gateway_quarantined", "target_id": "gw-primary"}
        assert (await client.post("/api/incidents", json=incident)).status_code == 201
        plan = (await client.post("/api/recovery/optimize", json=run)).json()
        assert plan["allocations"] == []
        await client.post("/api/recovery/execute", json={**run, "plan_id": plan["plan_id"], "plan_version": plan["version"]})
        await client.post("/api/recovery/validate", json=run)
        assert (await client.post("/api/reports/generate", json=run)).status_code == 201
    with_lab(tmp_path / "state.sqlite3", use)
