"""Pure: topology validation and NetworkX graph construction."""
from __future__ import annotations

import networkx as nx

from graph.models import Topology
from graph.views import DataIssue


def validate_topology(t: Topology) -> list[DataIssue]:
    raise NotImplementedError


def build_graph(t: Topology) -> nx.DiGraph:
    raise NotImplementedError


def node_domains(t: Topology, node_id: str) -> frozenset[str]:
    raise NotImplementedError
