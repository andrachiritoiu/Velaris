"""Bind the P2 projection and recorded Galileo pipeline for the civilian demo."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from graph.loader import load_topology
from graph.models import Topology as GraphTopology
from graph.p1_adapter import eligibility_for_p1, risks_for_p1, state_from_p1, to_p1_topology
from graph.views import NetworkState

from models.operations import TopologyRisk
from models.topology import KeySource, Topology
from orchestration.integrations import DependencyUnavailable
from space.pipeline import with_real_timing


DEMO_DATA = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class GraphFixture:
    sidecar: GraphTopology
    galileo_dir: Path
    graph: NetworkState
    topology: Topology

    async def risks(self, topology: Topology) -> list[TopologyRisk]:
        try:
            findings = risks_for_p1(topology, self.sidecar, self.galileo_dir)
        except ValueError:
            raise DependencyUnavailable("No matching P2 graph sidecar for this import") from None
        return [TopologyRisk.model_validate(finding) for finding in findings]

    def eligible_routes(self, source: KeySource) -> set[str]:
        assessment = eligibility_for_p1(self.topology, self.sidecar, galileo_dir=self.galileo_dir)
        return {item["route_id"] for item in assessment["eligible"] if source.value in item["key_sources"]}


def load_demo_graph(data: Path = DEMO_DATA) -> GraphFixture:
    source = load_topology(data / "topology_demo.json")
    clients = tuple(client for client in source.clients if client.id != "CL-MIL")
    client_ids = {client.id for client in clients}
    terminals = tuple(terminal for terminal in source.terminals if terminal.client_id in client_ids)
    excluded = {item.id for item in (*source.clients, *source.terminals)} - {
        item.id for item in (*clients, *terminals)
    }
    civilian = source.model_copy(update={
        "clients": clients,
        "terminals": terminals,
        "links": tuple(link for link in source.links if not excluded.intersection((link.source, link.target))),
    })
    document = to_p1_topology(civilian)
    # Provider availability is measured by P5, separately from the topology import.
    for provider in document["key_providers"]:
        provider["status"] = "unknown"
    draft = Topology.model_validate(document)
    digest = sha256(draft.model_dump_json().encode()).hexdigest()
    topology = draft.model_copy(update={"topology_version": f"p2-civilian-{digest}"})
    state, _ = state_from_p1(topology, civilian)
    galileo_dir = data / "galileo"
    return GraphFixture(civilian, galileo_dir, with_real_timing(state, galileo_dir), topology)
