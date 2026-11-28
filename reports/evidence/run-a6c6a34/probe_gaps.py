"""P8 gap probes on the integrated p6 lab: total backup failure, P2 fixture report, false-report acceptance."""
import asyncio, json, sys, tempfile
from dataclasses import replace
from pathlib import Path
from httpx import ASGITransport, AsyncClient
from main import create_app
from orchestration.adapters.lab_planning import demo_topology

async def flow(c, topology, target="gw-primary", kind="gateway_quarantined"):
    imported = (await c.post("/api/topology/import", json={"topology": topology}))
    ref = {k: imported.json()[k] for k in ("run_id", "topology_version")}
    steps = {}
    async def step(name, url, body):
        r = await c.post(url, json=body)
        steps[name] = r.status_code if r.status_code < 300 else [r.status_code, r.json()]
        return r.json() if r.status_code < 300 else None
    for n in ("scan", "protect", "retest"):
        await step(n, f"/api/security/{n}", ref)
    await step("incident", "/api/incidents", {**ref, "type": kind, "target_id": target})
    plan = await step("optimize", "/api/recovery/optimize", ref)
    if plan:
        await step("execute", "/api/recovery/execute", {**ref, "plan_id": plan["plan_id"], "plan_version": plan["version"]})
        await step("validate", "/api/recovery/validate", ref)
    report = await step("report", "/api/reports/generate", ref)
    return ref, steps, plan, report

async def main():
    out = {}
    app = create_app(Path(tempfile.mkdtemp()) / "a.sqlite3", lab_mode="p6")
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://lab", timeout=60) as c:
            t = demo_topology().model_dump(mode="json")
            for r in t["routes"]:
                if r["id"].endswith("-backup"): r["status"] = "unavailable"
            ref, steps, plan, report = await flow(c, t)
            state = (await c.get(f"/api/runs/{ref['run_id']}")).json()
            out["all_backups_down"] = {"steps": steps, "allocations": plan and plan["allocations"], "report_created": report is not None, "run_state": state}
            p2 = json.loads(Path("data/topology_demo.p1.json").read_text()); p2 = p2.get("topology", p2)
            gw = next(g["id"] for g in p2["gateways"] if "FRA" in g["id"])
            ref, steps, plan, report = await flow(c, p2, gw)
            out["p2_fixture"] = {"target": gw, "steps": steps, "allocations": plan and plan["allocations"], "rejected": plan and plan["rejected_routes"],
                "restorations": report and report["restorations"], "tests": report and [(r["test_name"], r["verdict"]) for r in report["results"]], "limitations": report and report["limitations"][5:]}
    # F1: a faulty report hook that invents a recovery time and drops the disclaimers.
    from orchestration.adapters.p6_workflow import LabAdapters
    original = LabAdapters.report
    async def false_report(self, context):
        report = await original(self, context)
        rows = [r.model_copy(update={"observed_restore_seconds": 0.001, "sla_met": True}) for r in report.restorations]
        return report.model_copy(update={"restorations": rows, "limitations": []})
    LabAdapters.report = false_report
    app = create_app(Path(tempfile.mkdtemp()) / "b.sqlite3", lab_mode="p6")
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://lab", timeout=60) as c:
            _, steps, _, report = await flow(c, demo_topology().model_dump(mode="json"))
            out["false_report"] = {"status": steps["report"], "restorations": report and report["restorations"], "limitations": report and report["limitations"]}
    print(json.dumps(out, indent=2))
asyncio.run(main())
