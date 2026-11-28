"""Pure: incident application. Every function returns a NEW NetworkState."""
from __future__ import annotations

from collections.abc import Sequence

from graph.models import Incident, Topology
from graph.views import NetworkState, TimingAssessment


def initial_state(t: Topology) -> NetworkState:
    raise NotImplementedError


def apply_incident(s: NetworkState, i: Incident) -> NetworkState:
    raise NotImplementedError


def apply_timing_assessment(s: NetworkState, a: Sequence[TimingAssessment]) -> NetworkState:
    raise NotImplementedError
