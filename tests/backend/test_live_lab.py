import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
from urllib.parse import quote

from httpx import ASGITransport, AsyncClient
import pytest

from main import create_app
from test_contracts import topology as small_topology


@asynccontextmanager
async def live_client(database):
    app = create_app(database, lab_mode="p6")
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://lab") as client:
            yield client


def test_user_defined_topology_distinguishes_plaintext_encrypted_and_unverified_probes(tmp_path):
    topology = small_topology("custom-operator-test")
    for name in ("satellites", "gateways", "terminals"):
        for resource in topology[name]:
            resource["status"] = "available"
            if "capacity_mbps" in resource:
                resource["capacity_mbps"] = 40
    original = topology["routes"][0]
    original.update(status="available", encryption="plaintext", capacity_mbps=10)
    topology["routes"].append({**original, "id": "route-standby", "encryption": "unknown"})
    topology["key_providers"] = [
        {"id": "qkd:gw-1", "source": "qkd_emulated"}, {"id": "pqc:lab", "source": "pqc"},
    ]
    pqc_only = {**topology["security_policies"][0], "id": "pqc-only", "allowed_key_sources": ["pqc"]}
    topology["security_policies"].append(pqc_only)
    for suffix, source in (("encrypted", "pqc"), ("policy-mismatch", "qkd_emulated")):
        terminal_id, client_id = f"term-{suffix}", f"client-{suffix}"
        topology["terminals"].append({"id": terminal_id, "name": suffix, "status": "available"})
        topology["clients"].append({**topology["clients"][0], "id": client_id, "security_policy": pqc_only})
        topology["routes"].append({
            **original, "id": f"route-{suffix}", "terminal_id": terminal_id, "client_id": client_id,
            "encryption": "aes_256_gcm", "key_source": source,
        })

    async def check():
        async with live_client(tmp_path / "operator.sqlite3") as client:
            imported = await client.post("/api/topology/import", json={"topology": topology})
            assert imported.status_code == 201, imported.text
            run = {key: imported.json()[key] for key in ("run_id", "topology_version")}
            scan = await client.post("/api/security/scan", json=run)
            assert scan.status_code == 200, scan.text
            findings = {item["route_id"]: item for item in scan.json()["findings"]}
            assert set(findings) == {"route-1", "route-encrypted", "route-policy-mismatch"}
            exposed = findings["route-1"]
            assert exposed["observed_encryption"] == "plaintext"
            assert exposed["recommended_key_source"] == "qkd_emulated"
            assert exposed["observation"]["plaintext_canary_seen"] is True
            secure = findings["route-encrypted"]
            assert secure["observed_encryption"] == "aes_256_gcm"
            assert secure["observation"]["key_source"] == "pqc"
            assert secure["observation"]["plaintext_canary_seen"] is False
            assert findings["route-policy-mismatch"]["observed_encryption"] == "unknown"
            assert findings["route-policy-mismatch"]["evidence_ref"] is None
            path = f"/api/runs/{run['run_id']}/evidence/{secure['evidence_ref']}"
            proof = (await client.get(path)).json()
            assert proof["passed"] and proof["receiver_verdict"]["outcome"] == "ACCEPTED"
            assert (await client.post("/api/security/protect", json=run)).status_code == 200
            retest = await client.post("/api/security/retest", json=run)
            assert retest.status_code == 200, retest.text
            protected = next(item for item in retest.json()["results"] if item["test_name"] == "retest:route-1")
            assert protected["verdict"] == "pass"
            assert protected["observation"]["key_source"] == "qkd_emulated"
            assert protected["observation"]["plaintext_canary_seen"] is False

    asyncio.run(check())


def test_dashboard_fixture_runs_every_stage_with_measured_key_availability(tmp_path):
    path = Path(__file__).resolve().parents[2] / "fixtures" / "topology_p1_demo.json"
    topology = json.loads(path.read_text(encoding="utf-8"))
    assert {item["status"] for item in topology["key_providers"]} == {"unknown"}

    async def check():
        async with live_client(tmp_path / "dashboard.sqlite3") as client:
            async def advance(path, body, status=200):
                response = await client.post(f"/api/{path}", json=body)
                assert response.status_code == status, response.text
                return response.json()

            imported = await advance("topology/import", {"topology": topology}, 201)
            run = {key: imported[key] for key in ("run_id", "topology_version")}
            scoped_keys = await client.get("/api/keys/status", params={"run_id": run["run_id"]})
            assert {item["status"] for item in scoped_keys.json()["providers"]} == {"unknown"}
            scan = await advance("security/scan", run)
            finding, = scan["findings"]
            assert finding["observation"]["plaintext_canary_seen"] is True
            assert finding["evidence_ref"].startswith("p6-")
            protected = await advance("security/protect", run)
            assert protected["status"] == "completed"
            retest = await advance("security/retest", run)
            assert any(result["observation"]["receiver_outcome"] == "ACCEPTED" for result in retest["results"])
            await advance("incidents", {**run, "type": "gateway_quarantined", "target_id": "GW-BUC"}, 201)
            plan = await advance("recovery/optimize", run)
            assert plan["allocations"]
            assert plan["version"].startswith("p3-cp-sat-v1:")
            await advance("recovery/execute", {**run, "plan_id": plan["plan_id"], "plan_version": plan["version"]}, 202)
            await advance("recovery/validate", run)
            await advance("reports/generate", run, 201)
            assert (await client.get(f"/api/runs/{run['run_id']}")).json()["stage"] == "reported"
            assert (await client.post("/api/lab/demo")).status_code == 201
            scoped_keys = await client.get("/api/keys/status", params={"run_id": run["run_id"]})
            assert {item["id"] for item in scoped_keys.json()["providers"]} == {
                item["id"] for item in topology["key_providers"]
            }

    asyncio.run(check())


def test_imported_p2_topology_keeps_live_capacity_while_recovering(tmp_path):
    topology_path = Path(__file__).resolve().parents[2] / "data" / "topology_demo.p1.json"
    topology = json.loads(topology_path.read_text(encoding="utf-8"))

    async def check():
        async with live_client(tmp_path / "p2.sqlite3") as client:
            imported = await client.post("/api/topology/import", json={"topology": topology})
            assert imported.status_code == 201, imported.text
            run = {key: imported.json()[key] for key in ("run_id", "topology_version")}
            scan = await client.post("/api/security/scan", json=run)
            assert scan.status_code == 200, scan.text
            assert len(scan.json()["findings"]) == 2
            for step in ("protect", "retest"):
                response = await client.post(f"/api/security/{step}", json=run)
                assert response.status_code == 200, response.text

            incident = await client.post("/api/incidents", json={
                **run, "type": "gateway_quarantined", "target_id": "GW-BUC",
            })
            assert incident.status_code == 201, incident.text
            response = await client.post("/api/recovery/optimize", json=run)
            assert response.status_code == 200, response.text
            plan = response.json()
            assert {row["client_id"] for row in plan["allocations"]} == {"CL-CI", "CL-GOV", "CL-COM", "CL-MIL"}
            assert any(row["reason"] == "CAPACITY_EXCEEDED" for row in plan["rejected_routes"])
            executed = await client.post("/api/recovery/execute", json={
                **run, "plan_id": plan["plan_id"], "plan_version": plan["version"],
            })
            assert executed.status_code == 202, executed.text
            validated = await client.post("/api/recovery/validate", json=run)
            assert validated.status_code == 200, validated.text
            assert all(row["verdict"] == "pass" for row in validated.json()["results"])
            report = await client.post("/api/reports/generate", json=run)
            assert report.status_code == 201, report.text
            emergency = next(row for row in report.json()["restorations"] if row["client_id"] == "CL-EMS")
            assert emergency["observed_restore_seconds"] is None

    asyncio.run(check())


def test_live_demo_protects_and_recovers_with_persisted_observer_evidence(tmp_path):
    database = tmp_path / "live.sqlite3"

    async def check():
        async with live_client(database) as client:
            response = await client.post("/api/lab/demo")
            assert response.is_success, response.text
            demo = response.json()
            run = demo["run"]
            assert (run["stage"], run["status"]) == ("reported", "completed")
            assert demo["plan"]["version"].startswith("p3-cp-sat-v1:")
            route_findings = {row["route_id"]: row for row in demo["findings"]}
            assert route_findings["emergency-primary"]["observed_encryption"] == "plaintext"
            assert demo["incident"]["target_id"] == "gw-primary"

            allocation, = demo["plan"]["allocations"]
            assert (allocation["client_id"], allocation["route_id"], allocation["key_source"]) == (
                "emergency", "emergency-backup", "pqc",
            )
            rejections = {item["route_id"]: item["reason"] for item in demo["plan"]["rejected_routes"]}
            assert rejections["command-backup"] == "QKD_KEY_UNAVAILABLE"
            assert demo["receipt"]["plan_id"] == demo["plan"]["plan_id"]
            assert demo["receipt"]["status"] == "completed"
            assert demo["report"]["results"] == demo["results"]
            disclaimers = Path(__file__).resolve().parents[2] / "reports" / "disclaimers.json"
            assert set(json.loads(disclaimers.read_text(encoding="utf-8"))["disclaimers"]) <= set(demo["report"]["limitations"])
            restorations = {row["client_id"]: row for row in demo["report"]["restorations"]}
            assert restorations["emergency"]["observed_restore_seconds"] >= 0
            assert restorations["command"]["observed_restore_seconds"] is None

            proofs = []
            scan_ref = quote(demo["scan_evidence"]["emergency-primary"], safe="")
            finding = route_findings["emergency-primary"]
            assert finding["evidence_ref"] == demo["scan_evidence"]["emergency-primary"]
            assert finding["observation"]["plaintext_canary_seen"] is True
            scan_url = f"/api/runs/{run['run_id']}/evidence/{scan_ref}"
            scan_response = await client.get(scan_url)
            assert scan_response.status_code == 200, scan_response.text
            plaintext_proof = scan_response.json()
            assert plaintext_proof["passed"] and plaintext_proof["receiver_verdict"]["outcome"] == "PLAINTEXT_CANARY"
            proofs.append((scan_url, plaintext_proof))
            for result in demo["results"]:
                assert result["verdict"] == "pass"
                reference = quote(result["evidence_ref"], safe="")
                url = f"/api/runs/{run['run_id']}/evidence/{reference}"
                proof_response = await client.get(url)
                assert proof_response.status_code == 200, proof_response.text
                proof = proof_response.json()
                assert proof["evidence_ref"] == result["evidence_ref"]
                proofs.append((url, proof))

            rejected_outcomes = {"INVALID_FRAME", "REPLAY_REJECTED"}
            control_checks = [
                proof for _, proof in proofs
                if proof.get("receiver_verdict", {}).get("outcome") in rejected_outcomes
            ]
            assert {proof["receiver_verdict"]["outcome"] for proof in control_checks} == rejected_outcomes
            assert all(
                proof["passed"] and proof["receiver_verdict"]["payload_digest"] is None
                for proof in control_checks
            )

            recovered, = [proof for _, proof in proofs if (
                proof.get("receiver_verdict", {}).get("route_id") == allocation["route_id"]
                and proof["receiver_verdict"]["outcome"] == "ACCEPTED"
            )]
            verified = recovered["receiver_verdict"]
            assert recovered["passed"] and verified["payload_digest"] == recovered["expected"]["payload_digest"]
            assert [hop["component_id"] for hop in recovered["hop_observations"]] == [
                "sat-backup", "gw-backup", "terminal-emergency-backup",
            ]
            assert any(event["type"] == "receiver_verdict" and event["delivery_id"] == verified["delivery_id"]
                       for event in demo["events"])

        async with live_client(database) as client:
            stored_run = await client.get(f"/api/runs/{run['run_id']}")
            assert stored_run.json() == run
            scope = {"run_id": run["run_id"]}
            assert (await client.get("/api/results", params=scope)).json()["results"] == demo["results"]
            assert (await client.get("/api/reports", params=scope)).json()["reports"] == [demo["report"]]
            for url, expected in proofs:
                persisted_proof = await client.get(url)
                assert persisted_proof.status_code == 200
                assert persisted_proof.json() == expected

    asyncio.run(check())


@pytest.mark.parametrize(("incident_type", "target_id", "event_kind"), (
    ("satellite_loss", "sat-primary", "SATELLITE_LOSS"),
    ("qkd_unavailable", "qkd:gw-primary", "QKD_LINK_DOWN"),
))
def test_live_demo_records_selected_incident_and_verifies_pqc(tmp_path, incident_type, target_id, event_kind):
    async def check():
        async with live_client(tmp_path / "scenario.sqlite3") as client:
            response = await client.post("/api/lab/demo", params={"incident_type": incident_type})
            assert response.status_code == 201, response.text
            demo = response.json()
            assert (demo["incident"]["type"], demo["incident"]["target_id"]) == (incident_type, target_id)
            observed = [event["incident"] for event in demo["events"] if event["type"] == "incident"]
            assert observed == [{"kind": event_kind, "target_id": target_id}]

            allocation, = demo["plan"]["allocations"]
            assert (allocation["client_id"], allocation["key_source"]) == ("emergency", "pqc")
            route_id = allocation["route_id"]
            route = next(item for item in demo["crypto_map"]["routes"] if item["route_id"] == route_id)
            assert (route["active_source"], route["data_cipher"]) == ("PQC", "AES-256-GCM")
            result = next(item for item in demo["results"] if item["test_name"] == f"recovery:{route_id}")
            assert (result["verdict"], result["observed"]) == ("pass", True)
            summary = result["observation"]
            assert (summary["key_source"], summary["receiver_outcome"], summary["payload_matches"]) == (
                "pqc", "ACCEPTED", True,
            )
            reference = quote(result["evidence_ref"], safe="")
            proof_response = await client.get(f"/api/runs/{demo['run']['run_id']}/evidence/{reference}")
            assert proof_response.status_code == 200, proof_response.text
            proof = proof_response.json()
            assert proof["passed"] and proof["receiver_verdict"]["outcome"] == "ACCEPTED"
            if incident_type == "qkd_unavailable":
                assert {provider["id"]: provider["status"] for provider in demo["key_providers"]} == {
                    target_id: "unavailable", "pqc:lab": "available",
                }

    asyncio.run(check())
