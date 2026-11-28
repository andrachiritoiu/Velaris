"""Shared fixtures for the P2 Galileo suites (spec: .claude/p2-golden.md, section Galileo)."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pytest

from graph.constants import DataLabel, IncidentType, TimingStatus
from graph.incidents import apply_incident, initial_state
from graph.loader import load_topology
from graph.models import Incident, Topology
from graph.views import NetworkState, TimingAssessment

AT = datetime(2026, 11, 27, 12, 0, 0, tzinfo=timezone.utc)
DATA_DIR = Path("tests/data")
GALILEO_DIR = Path("data/galileo")


@pytest.fixture(scope="session")
def topo() -> Topology:
    return load_topology(Path("data/topology_demo.json"))


def build_state(topo: Topology, incidents: tuple[tuple[IncidentType, str], ...]) -> NetworkState:
    s = initial_state(topo)
    for n, (typ, target) in enumerate(incidents, start=1):
        s = apply_incident(
            s, Incident(id=f"INC-{n}", type=typ, target=target, label=DataLabel.SIMULATED)
        )
    return s


def timing_assessment(
    site: str, status: TimingStatus, label: DataLabel = DataLabel.SIMULATED
) -> TimingAssessment:
    return TimingAssessment(
        timing_site_id=site, status=status, usable_svs=None, reason=f"test {status.value}",
        label=label,
    )


@pytest.fixture
def make_assessment() -> Callable[..., TimingAssessment]:
    return timing_assessment
