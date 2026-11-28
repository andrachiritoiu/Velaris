"""P8 acceptance rules for saved or mock /api/results and /api/reports responses.

The format is P1's (api/contracts.py, models/operations.py). These tests add P8's evidence and disclaimer rules.
Check a live response:  RESULTS_FILE=results.json REPORTS_FILE=reports.json python -m pytest tests/acceptance
"""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
pytest.importorskip("pydantic")

from api.contracts import ReportsResponse, ResultsResponse  # noqa: E402

DISCLAIMERS = json.loads((ROOT / "reports/disclaimers.json").read_text(encoding="utf-8"))["disclaimers"]


def _path(variable: str, default: str) -> Path:
    return Path(os.environ.get(variable) or ROOT / default)


def _results() -> ResultsResponse:
    path = _path("RESULTS_FILE", "reports/examples/results.example.json")
    return ResultsResponse.model_validate_json(path.read_text(encoding="utf-8"))


def _reports() -> ReportsResponse:
    path = _path("REPORTS_FILE", "reports/examples/reports.example.json")
    return ReportsResponse.model_validate_json(path.read_text(encoding="utf-8"))


def result_problems(results) -> list[str]:
    problems = []
    for r in results:
        if r.verdict == "pass" and (type(r.expected) is not type(r.observed) or r.expected != r.observed):
            problems.append(f"{r.run_id}/{r.test_name}: pass, but observed differs from expected")
    return problems


def report_problems(report) -> list[str]:
    problems = result_problems(report.results)
    missing = [text for text in DISCLAIMERS if text not in report.limitations]
    if missing:
        problems.append(f"missing disclaimers: {missing}")
    for r in report.results:
        if (r.run_id, r.topology_version) != (report.run_id, report.topology_version):
            problems.append(f"{r.test_name}: belongs to another run or topology")
        if r.verdict == "pass" and r.evidence_ref not in report.evidence_refs:
            problems.append(f"{r.test_name}: passing evidence is not listed in evidence_refs")
    known = {r.evidence_ref for r in report.results if r.evidence_ref}
    if not set(report.evidence_refs) <= known:
        problems.append("evidence_refs cites evidence that no result produced")
    for item in report.restorations:
        if item.observed_restore_seconds is None:
            if item.sla_met is not None:
                problems.append(f"{item.client_id}: sla_met set without an observed time")
        else:
            if not report.evidence_refs:
                problems.append(f"{item.client_id}: observed time without evidence")
            if item.sla_met is not (item.observed_restore_seconds <= item.rto_seconds):
                problems.append(f"{item.client_id}: sla_met does not match observed time and objective")
    return problems


def test_results_response_follows_rules():
    assert result_problems(_results().results) == []


def test_reports_response_follows_rules():
    problems = [p for report in _reports().reports for p in report_problems(report)]
    assert problems == []


def _example_report():
    path = ROOT / "reports/examples/reports.example.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _problems_after(change) -> list[str]:
    data = _example_report()
    change(data["reports"][0])
    return report_problems(ReportsResponse.model_validate(data).reports[0])


def test_rule_missing_disclaimer_is_caught():
    assert _problems_after(lambda r: r["limitations"].remove(DISCLAIMERS[0]))


def test_rule_sla_without_measurement_is_caught():
    assert _problems_after(lambda r: r["restorations"][0].update(sla_met=True))


def test_rule_wrong_sla_is_caught():
    def change(report):
        report["results"][0].update(observed=True, verdict="pass", evidence_ref="e1",
                                    completed_at="2026-11-28T00:00:01Z")
        report["evidence_refs"] = ["e1"]
        report["restorations"][0].update(observed_restore_seconds=999, sla_met=True)
    assert _problems_after(change)


def test_rule_pass_with_different_text_is_caught():
    def change(report):
        report["results"][1].update(observed="CAPACITY_EXCEEDED", verdict="pass", evidence_ref="e2",
                                    completed_at="2026-11-28T00:00:01Z")
        report["evidence_refs"] = ["e2"]
    assert _problems_after(change)


def test_unknown_fields_are_rejected():
    data = _example_report()
    data["reports"][0]["traffic_key"] = "x"
    with pytest.raises(ValueError):
        ReportsResponse.model_validate(data)
