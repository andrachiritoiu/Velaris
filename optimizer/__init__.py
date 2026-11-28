"""P3 recovery optimizer: choose which clients to restore, on which route, with which key source.

Public entry points:
- optimizer.problem.build_problem(topology, incidents, key_providers) -> RecoveryProblem
- optimizer.solver.solve(problem) / optimizer.baseline.greedy(problem) / naive(problem) -> Solution
- optimizer.integration.make_optimize(...) -> P1 Integrations.optimize callable
- python -m optimizer.benchmark -> baseline vs optimizer comparison
"""
