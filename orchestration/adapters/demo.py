"""Bind the available teammate services for the opt-in civilian demo."""

from models.topology import EncryptionType, KeySource
from orchestration.adapters.graph import load_demo_graph
from orchestration.adapters.lab import DemoLab
from orchestration.integrations import Integrations


def build_demo_integrations(source: KeySource) -> Integrations:
    fixture = load_demo_graph()
    eligible = fixture.eligible_routes(source)
    route = next((
        item for item in fixture.topology.routes
        if item.client_id == "CL-EMS" and item.encryption is EncryptionType.PLAINTEXT and item.id in eligible
    ), None)
    lab = DemoLab(fixture.topology, route, source)
    return Integrations(
        graph_risks=fixture.risks,
        scan=lab.scan,
        protect=lab.protect,
        retest=lab.retest,
    )
