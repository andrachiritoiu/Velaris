"""I/O: load a topology JSON file into the wire model."""
from __future__ import annotations

from pathlib import Path

from graph.models import Topology


def load_topology(path: Path) -> Topology:
    return Topology.model_validate_json(Path(path).read_text(encoding="utf-8"))
