"""Run the P6 protection and recovery demo and export dashboard data."""

import argparse
import json
from collections import defaultdict
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Any

from security.encryption import PqcTrafficProvider

from .engine import PLAINTEXT_CANARY, LabEngine
from .models import (
    AllocationRequest, Client, Component, ComponentKind, Frame, FrameObservation,
    Incident, IncidentEvent, IncidentKind, KeySource, LabEvent, ReceiverOutcome,
    ReceiverVerdict, Route, SecurityPolicy, Topology,
)


_EVENT_TYPES = {
    FrameObservation: "frame_observed",
    IncidentEvent: "incident",
    ReceiverVerdict: "receiver_verdict",
}


def _topology() -> Topology:
    qkd, pqc = KeySource.QKD_EMULATED, KeySource.PQC
    return Topology(
        version="p6-demo-v1",
        components=(
            Component("sat-primary", ComponentKind.SATELLITE, 60),
            Component("sat-backup", ComponentKind.SATELLITE, 60),
            Component("gw-primary", ComponentKind.GATEWAY, 60, ("ground-a",)),
            Component("gw-backup", ComponentKind.GATEWAY, 60, ("ground-b",)),
            Component("terminal-emergency", ComponentKind.TERMINAL, 30),
            Component("terminal-command", ComponentKind.TERMINAL, 20),
        ),
        clients=(
            Client("emergency", 30, 5, 2, SecurityPolicy((qkd, pqc))),
            Client("command", 20, 5, 2, SecurityPolicy((qkd,))),
        ),
        routes=(
            Route("emergency-primary", "emergency", "sat-primary", "gw-primary", "terminal-emergency"),
            Route("emergency-backup", "emergency", "sat-backup", "gw-backup", "terminal-emergency"),
            Route("command-primary", "command", "sat-primary", "gw-primary", "terminal-command"),
            Route("command-backup", "command", "sat-backup", "gw-backup", "terminal-command"),
        ),
    )


def _elapsed_ms(started: float, ended: float) -> float:
    return round((ended - started) * 1000, 3)


def _record_event(event: LabEvent, started: float) -> dict[str, Any]:
    record = asdict(event)
    record["elapsed_ms"] = _elapsed_ms(started, record.pop("timestamp"))
    return {"type": _EVENT_TYPES[type(event)], **record}


def _record_probe(
    frame: Frame,
    verdict: ReceiverVerdict,
    label: str,
    *,
    expected_payload: bytes | None = None,
    preview: bool = False,
) -> dict[str, Any]:
    record = {
        "label": label,
        "route_id": verdict.route_id,
        "probe_id": verdict.probe_id,
        "delivery_id": verdict.delivery_id,
        "receiver_event_index": verdict.index,
        "outcome": verdict.outcome,
        "payload_matches": (sha256(expected_payload).hexdigest() == verdict.payload_digest
                            if expected_payload is not None else None),
    }
    if preview:
        # Only the known lab canary or a bounded ciphertext preview appears here.
        if frame.session_id is None and frame.body == PLAINTEXT_CANARY:
            record["wire_preview"] = {"encoding": "utf-8", "value": frame.body.decode("utf-8")}
        elif frame.session_id is not None:
            record["wire_preview"] = {"encoding": "hex", "value": frame.body[:24].hex()}
    return record


def run_demo(*, use_p4_handshake: bool = False) -> dict[str, Any]:
    """Run a fresh lab fixture and return its JSON-serializable result."""
    topology = _topology()
    if use_p4_handshake:
        from app.security.p6_transport import provision_lab_exchange

        peers = (peer for route in topology.routes for peer in route.peers)
        with provision_lab_exchange(peers) as exchange:
            return _run_demo(topology, exchange)
    return _run_demo(topology)


def _run_demo(topology: Topology, pqc_exchange: PqcTrafficProvider | None = None) -> dict[str, Any]:
    started = monotonic()
    lab = LabEngine(topology, plaintext_routes=("emergency-primary",), qkd_keys=3, pqc_exchange=pqc_exchange)

    before_frame = lab.prepare_probe("emergency-primary", probe_id="plaintext-canary")
    before_verdict = lab.deliver(before_frame)
    before = {
        "id": "before",
        "crypto_map": asdict(lab.crypto_map()),
        "scan": asdict(lab.scan_plaintext("emergency-primary")),
        "probes": [_record_probe(before_frame, before_verdict, "plaintext_canary", expected_payload=PLAINTEXT_CANARY,
                                 preview=True)],
    }

    initial = lab.create_plan((AllocationRequest("emergency-primary"), AllocationRequest("command-primary")))
    protection = lab.execute(initial)
    protected_frame = lab.prepare_probe("emergency-primary", probe_id="protected-canary")
    protected_verdict = lab.deliver(protected_frame)
    protected_scan = lab.scan_plaintext("emergency-primary", after=before_verdict.index)
    altered = lab.prepare_probe("emergency-primary", probe_id="altered-frame")
    altered = replace(altered, body=altered.body[:-1] + bytes([altered.body[-1] ^ 1]))
    altered_verdict = lab.deliver(altered)
    replayed_verdict = lab.deliver(protected_frame)
    command_frame = lab.prepare_probe("command-primary", probe_id="command-before-incident")
    command_verdict = lab.deliver(command_frame)
    protected = {
        "id": "protected",
        "crypto_map": asdict(lab.crypto_map()),
        "scan": asdict(protected_scan),
        "execution": asdict(protection),
        "probes": [
            _record_probe(protected_frame, protected_verdict, "protected_canary", expected_payload=PLAINTEXT_CANARY,
                          preview=True),
            _record_probe(altered, altered_verdict, "altered_frame"),
            _record_probe(protected_frame, replayed_verdict, "duplicate_frame"),
            _record_probe(command_frame, command_verdict, "command_before_incident",
                          expected_payload=PLAINTEXT_CANARY),
        ],
    }

    in_flight = lab.prepare_probe("emergency-primary", probe_id="in-flight-at-outage")
    outage = lab.inject(Incident(IncidentKind.GATEWAY_QUARANTINE, "gw-primary"))
    lab.inject(Incident(IncidentKind.QKD_LINK_DOWN))
    lab.inject(Incident(IncidentKind.QKD_KEYS_EXHAUSTED))
    incident = {
        "id": "incident",
        "crypto_map": asdict(lab.crypto_map()),
        "probes": [_record_probe(in_flight, lab.deliver(in_flight), "primary_unavailable")],
    }

    plan = lab.create_plan((AllocationRequest("emergency-backup"), AllocationRequest("command-backup")))
    recovery = lab.execute(plan)
    recovered = {"id": "recovered", "crypto_map": asdict(lab.crypto_map()), "execution": asdict(recovery), "probes": []}
    recovered_deliveries = []
    emergency = recovery.allocations[0]
    if emergency.session_id is not None:
        payload = b"C3-ORBIT synthetic post-recovery telemetry"
        route = next(route for route in topology.routes if route.id == emergency.route_id)
        frame = lab.prepare_probe(route.id, payload, probe_id="pqc-recovery")
        verdict = lab.deliver(frame)
        record = _record_probe(frame, verdict, "pqc_recovery", expected_payload=payload)
        recovered["probes"].append(record)
        hops = tuple(event for event in lab.observations(after=outage.index) if event.delivery_id == verdict.delivery_id)
        if (verdict.outcome is ReceiverOutcome.ACCEPTED and record["payload_matches"]
                and verdict.session_id == emergency.session_id and verdict.receiver_id == route.peers[1]
                and tuple(hop.component_id for hop in hops) == route.path):
            recovered_deliveries.append({
                "client_id": route.client_id,
                "route_id": verdict.route_id,
                "delivery_id": verdict.delivery_id,
                "elapsed_since_outage_ms": _elapsed_ms(outage.timestamp, verdict.timestamp),
            })

    return {
        "schema_version": 1,
        "scenario_id": "p6-protect-and-recover",
        "run_id": outage.context.run_id,
        "timing_source": "in_process_monotonic_clock",
        "topology": asdict(topology),
        "stages": [before, protected, incident, recovered],
        "events": [_record_event(event, started) for event in lab.events()],
        "recovered_deliveries": recovered_deliveries,
    }


def _format_summary(run: dict[str, Any]) -> str:
    lines = [f"C3-ORBIT lab run {run['run_id']}", "", "Configured machine routes"]
    for route in run["topology"]["routes"]:
        path = (route["satellite_id"], route["gateway_id"], route["terminal_id"], f"client:{route['client_id']}")
        lines.append(f"  {route['id']} | {' -> '.join(path)}")

    hops_by_delivery = defaultdict(list)
    for event in run["events"]:
        if event["type"] == "frame_observed":
            hops_by_delivery[event["delivery_id"]].append(event["component_id"])

    for stage in run["stages"]:
        lines.extend(("", f"[{stage['id']}]"))
        crypto_map = stage["crypto_map"]
        qkd_link = "up" if crypto_map["qkd_link_up"] else "down"
        lines.append(f"  QKD link {qkd_link} | {crypto_map['qkd_keys_available']} usable keys")
        if "scan" in stage:
            lines.append(f"  Scanner | {stage['scan']['outcome']}")
        if stage["id"] == "incident":
            for event in run["events"]:
                if event["type"] == "incident":
                    incident = event["incident"]
                    target = f" on {incident['target_id']}" if incident["target_id"] else ""
                    lines.append(f"  {incident['kind']}{target} at {event['elapsed_ms']:.3f} ms")
        for allocation in stage.get("execution", {}).get("allocations", ()):
            detail = allocation["key_source"] or allocation["reason"]
            lines.append(f"  {allocation['route_id']} | {allocation['state']} | {detail}")
        for probe in stage["probes"]:
            lines.append(f"  {probe['route_id']} | {probe['label']} | {probe['outcome']}")
            hops = hops_by_delivery.get(probe["delivery_id"], ())
            lines.append(f"    Observed path | {' -> '.join(hops) if hops else '0 hops observed'}")
            if probe["payload_matches"] is not None:
                match = "yes" if probe["payload_matches"] else "no"
                lines.append(f"    Receiver payload matches | {match}")
            if "wire_preview" in probe:
                preview = probe["wire_preview"]
                lines.append(f"    Wire preview ({preview['encoding']}) | {preview['value']}")

    lines.extend(("", f"Verified recoveries | {len(run['recovered_deliveries'])}"))
    for delivery in run["recovered_deliveries"]:
        elapsed = delivery["elapsed_since_outage_ms"]
        lines.append(f"  {delivery['client_id']} via {delivery['route_id']} in {elapsed:.3f} ms of lab time")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", action="store_true", help="Show machine paths and verification results in the terminal")
    parser.add_argument("--output", type=Path, help="Save the run as UTF-8 JSON")
    parser.add_argument("--p4", action="store_true", help="Use the team's P4 authenticated liboqs handshake for PQC")
    args = parser.parse_args()
    result = run_demo(use_p4_handshake=args.p4)
    if args.output is not None:
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if args.summary:
        print(_format_summary(result))
    elif args.output is None:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
