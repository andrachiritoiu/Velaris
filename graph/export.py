"""Pure: payloads for P7 (Cytoscape) and P3 (eligible routes)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from graph.models import Finding
from graph.views import NetworkState, RouteEvaluation


def to_cytoscape(s: NetworkState, ev: RouteEvaluation, findings: Sequence[Finding]) -> dict[str, Any]:
    raise NotImplementedError


def to_eligible_payload(scenarios: Mapping[str, tuple[NetworkState, RouteEvaluation]]) -> dict[str, Any]:
    raise NotImplementedError
