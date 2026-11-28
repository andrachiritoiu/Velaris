import json
import sys

from lab.demo import main, run_demo


def test_demo_exports_real_scanner_recovery_and_receiver_results():
    result = json.loads(json.dumps(run_demo()))
    before, protected, incident, recovered = result["stages"]
    assert result["schema_version"] == 1
    assert [stage["id"] for stage in result["stages"]] == ["before", "protected", "incident", "recovered"]
    assert before["scan"]["outcome"] == "PLAINTEXT_DETECTED"
    assert before["probes"][0]["wire_preview"]["encoding"] == "utf-8"
    assert protected["scan"]["outcome"] == "NO_CANARY_OBSERVED"
    assert protected["probes"][0]["wire_preview"]["encoding"] == "hex"
    assert len(protected["probes"][0]["wire_preview"]["value"]) == 48
    assert [probe["outcome"] for probe in protected["probes"]] == [
        "ACCEPTED", "INVALID_FRAME", "REPLAY_REJECTED", "ACCEPTED",
    ]
    assert incident["crypto_map"]["qkd_link_up"] is False
    assert incident["crypto_map"]["qkd_keys_available"] == 0
    assert incident["probes"][0]["outcome"] == "ROUTE_UNAVAILABLE"
    flexible, strict = recovered["execution"]["allocations"]
    assert (flexible["route_id"], flexible["key_source"]) == ("emergency-backup", "PQC")
    assert strict["state"] == "BLOCKED" and strict["reason"] == "QKD_KEY_UNAVAILABLE"

    delivery, = result["recovered_deliveries"]
    assert delivery["route_id"] == "emergency-backup" and delivery["elapsed_since_outage_ms"] >= 0
    events = [event for event in result["events"] if event.get("delivery_id") == delivery["delivery_id"]]
    assert [event.get("component_id") for event in events[:-1]] == [
        "sat-backup", "gw-backup", "terminal-emergency",
    ]
    assert events[-1]["type"] == "receiver_verdict" and events[-1]["outcome"] == "ACCEPTED"
    assert recovered["probes"][0]["receiver_event_index"] == events[-1]["index"]
    assert recovered["probes"][0]["payload_matches"] is True
    assert all(event["context"]["run_id"] == result["run_id"] for event in result["events"])


def test_cli_prints_machine_paths_and_exports_the_same_run(monkeypatch, capsys, tmp_path):
    output = tmp_path / "demo.json"
    monkeypatch.setattr(sys, "argv", ["lab.demo", "--summary", "--output", str(output)])
    main()

    summary = capsys.readouterr().out
    run = json.loads(output.read_text(encoding="utf-8"))
    assert run["run_id"] in summary
    assert "sat-primary -> gw-primary -> terminal-emergency -> client:emergency" in summary
    assert "Observed path | sat-backup -> gw-backup -> terminal-emergency" in summary
    assert "primary_unavailable | ROUTE_UNAVAILABLE" in summary
    assert "command-backup | BLOCKED | QKD_KEY_UNAVAILABLE" in summary
    assert "Verified recoveries | 1" in summary
