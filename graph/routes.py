"""Pure: route enumeration, eligibility and capacity."""
from __future__ import annotations

from graph.constants import KeySource
from graph.models import Route
from graph.views import CapacitySummary, NetworkState, RouteEvaluation


def route_id(gw: str, sat: str, term: str) -> str:
    return f"R:{gw}:{sat}:{term}"


def enumerate_routes(s: NetworkState) -> list[Route]:
    raise NotImplementedError


def evaluate_routes(
    s: NetworkState, available_key_sources: frozenset[KeySource], exclude_degraded: bool = True
) -> RouteEvaluation:
    raise NotImplementedError


def capacity_summary(s: NetworkState, exclude_degraded: bool = True) -> CapacitySummary:
    raise NotImplementedError
