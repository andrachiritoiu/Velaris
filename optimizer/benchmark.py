"""Baseline vs optimizer on the same scenarios.

    python -m optimizer.benchmark                 # table on stdout
    python -m optimizer.benchmark --json out.json # machine-readable, for P7 charts and P8's report
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from optimizer.candidates import build_candidates
from optimizer.integration import STRATEGIES
from optimizer.problem import PriorityMode, RecoveryProblem, Settings
from optimizer.scenarios import demo_scenarios, random_problem
from optimizer.solution import explain, metrics, violations


def run_scenario(problem: RecoveryProblem) -> dict:
    out = {}
    for name, strategy in STRATEGIES.items():
        started = time.perf_counter()
        solution = strategy(problem)
        solution.solve_ms = solution.solve_ms or (time.perf_counter() - started) * 1000
        _, unrestored = explain(problem, build_candidates(problem), solution)
        out[name] = {
            **metrics(problem, solution).as_dict(),
            "allocations": [
                {"client_id": a.client_id, "route_id": a.route_id, "key_source": a.source.value}
                for a in solution.assignments
            ],
            "unrestored": unrestored,
            "rule_violations": violations(problem, solution),
        }
    return out


def run_all(seeds: int = 5, mode: PriorityMode = PriorityMode.STRICT) -> dict:
    settings = Settings(priority_mode=mode)
    results = {name: run_scenario(problem) for name, problem in demo_scenarios(settings=settings).items()}
    for seed in range(seeds):
        problem = random_problem(seed)
        problem = RecoveryProblem(**{**problem.__dict__, "settings": settings})
        results[f"random_seed_{seed}"] = run_scenario(problem)
    return {"priority_mode": mode.value, "scenarios": results}


def print_table(report: dict) -> None:
    print(f"priority mode: {report['priority_mode']}")
    header = f"{'scenario':32} {'strategy':16} {'clients':>8} {'priority':>8} {'Mbps':>11} {'policy viol.':>12} {'ms':>8}"
    print(header)
    print("-" * len(header))
    for scenario, strategies in report["scenarios"].items():
        for name, m in strategies.items():
            print(
                f"{scenario:32} {name:16} {m['clients_restored']:>4}/{m['clients_total']:<3} {m['restored_priority']:>8} "
                f"{m['restored_mbps']:>5g}/{m['demanded_mbps']:<5g} {m['policy_violations']:>12} {m['solve_ms']:>8}"
            )
        print()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="write the full report to this file")
    parser.add_argument("--mode", choices=[m.value for m in PriorityMode], default=PriorityMode.STRICT.value)
    parser.add_argument("--seeds", type=int, default=5)
    args = parser.parse_args()
    report = run_all(args.seeds, PriorityMode(args.mode))
    print_table(report)
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.json}")


if __name__ == "__main__":
    main()
