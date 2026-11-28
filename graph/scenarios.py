"""Pure: named demo scenarios S0-S5 (spec: .claude/p2-golden.md, section Scenarios)."""
from __future__ import annotations

from dataclasses import dataclass

from graph.constants import DataLabel, IncidentType, KeySource
from graph.incidents import apply_incident, initial_state
from graph.models import Incident, Topology
from graph.routes import evaluate_routes
from graph.views import NetworkState, RouteEvaluation

QKD, PQC = KeySource.QKD, KeySource.PQC
_BOTH = frozenset({QKD, PQC})


@dataclass(frozen=True)
class ScenarioSpec:
    description: str
    incidents: tuple[tuple[IncidentType, str], ...]
    available_key_sources: frozenset[KeySource]
    exclude_degraded: bool = True


SCENARIOS: dict[str, ScenarioSpec] = {
    "S0": ScenarioSpec("Baseline, all key sources available", (), _BOTH),
    "S1": ScenarioSpec(
        "Satellite loss SAT-A",
        ((IncidentType.SATELLITE_LOSS, "SAT-A"),),
        _BOTH,
    ),
    "S2": ScenarioSpec(
        "Gateway compromised GW-BUC",
        ((IncidentType.GATEWAY_COMPROMISED, "GW-BUC"),),
        _BOTH,
    ),
    "S3": ScenarioSpec("No incident, only PQC available", (), frozenset({PQC})),
    "S4": ScenarioSpec(
        "Satellite loss SAT-A and gateway compromised GW-BUC, only PQC available",
        ((IncidentType.SATELLITE_LOSS, "SAT-A"), (IncidentType.GATEWAY_COMPROMISED, "GW-BUC")),
        frozenset({PQC}),
    ),
    "S5": ScenarioSpec(
        "Timing degraded TS-LUX (SIMULATED)",
        ((IncidentType.TIMING_DEGRADED, "TS-LUX"),),
        _BOTH,
    ),
}


def build_scenario(t: Topology, name: str) -> tuple[NetworkState, RouteEvaluation]:
    spec = SCENARIOS[name]
    s = initial_state(t)
    for n, (typ, target) in enumerate(spec.incidents, start=1):
        s = apply_incident(
            s, Incident(id=f"INC-{name}-{n}", type=typ, target=target, label=DataLabel.SIMULATED)
        )
    return s, evaluate_routes(s, spec.available_key_sources, spec.exclude_degraded)
