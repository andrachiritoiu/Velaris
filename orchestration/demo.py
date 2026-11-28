"""Exercise the real civilian P2/P4/P5/P6 integration over the P1 HTTP boundary."""

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from httpx import ASGITransport, AsyncClient

from main import create_app
from models.topology import Topology
from orchestration.adapters.graph import load_demo_graph


async def run_slice(client: AsyncClient, topology: Topology) -> dict:
    async def call(path: str, body: dict | None = None):
        response = await (client.get(path) if body is None else client.post(path, json=body))
        if response.is_error:
            raise RuntimeError(f"{response.status_code} {path}: {response.text}")
        return response.json()

    imported = await call("/api/topology/import", {"topology": topology.model_dump(mode="json")})
    run = {key: imported[key] for key in ("run_id", "topology_version")}
    graph_risks = await call("/api/topology/risks")
    key_status = await call("/api/keys/status")
    qkd_detail = await call("/api/keys/qkd/status")
    finding = (await call("/api/security/scan", run))["findings"][0]
    before = finding["observation"]
    if before["receiver_outcome"] != "PLAINTEXT_CANARY" or before["plaintext_canary_seen"] is not True:
        raise RuntimeError("P6 did not observe the plaintext probe")
    await call("/api/security/protect", run)
    result = (await call("/api/security/retest", run))["results"][0]
    after = result["observation"]
    if (result["verdict"] != "pass" or after["receiver_outcome"] != "ACCEPTED"
            or after["plaintext_canary_seen"] is not False or after["payload_matches"] is not True
            or after["delivery_id"] == before["delivery_id"]):
        raise RuntimeError("P6 did not verify a fresh protected delivery")
    state = await call(f"/api/runs/{run['run_id']}")
    if state["stage"] != "retested" or state["status"] != "completed":
        raise RuntimeError("The workflow did not record the passing retest")
    return {
        "run": state,
        "key_source_used": after["key_source"],
        "p5_pqc_configured": qkd_detail["pqc_configured"],
        "before": before,
        "after": after,
        "evidence_ref": result["evidence_ref"],
        "graph_risks": graph_risks["findings"],
        "qkd_link_status": key_status["providers"],
    }


async def _run(url: str | None, mode: str) -> dict:
    fixture = load_demo_graph()
    if url is not None:
        async with AsyncClient(base_url=url, timeout=30, trust_env=False) as client:
            report = await run_slice(client, fixture.topology)
    else:
        with TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "demo.sqlite3", lab_mode=mode)
            async with app.router.lifespan_context(app):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://lab") as client:
                    report = await run_slice(client, fixture.topology)
    report["recorded_galileo"] = [entry.model_dump(mode="json") for entry in fixture.graph.timing]
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Running backend at http://127.0.0.1:PORT")
    parser.add_argument("--mode", choices=("pqc", "qkd_emulated"), default="pqc", help="In-process key source")
    args = parser.parse_args()
    if args.url is not None:
        address = urlsplit(args.url)
        if address.scheme != "http" or address.hostname != "127.0.0.1" or (
            address.username or address.password or address.path not in ("", "/") or address.query or address.fragment
        ):
            parser.error("--url must be an HTTP loopback address")
    print(json.dumps(asyncio.run(_run(args.url, args.mode)), indent=2))


if __name__ == "__main__":
    main()
