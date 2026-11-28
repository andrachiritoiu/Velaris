"""Build the public P5 KeyManager for one isolated demo backend process."""

from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path

from security.key_manager import KeyManager
from security.key_provider import KeyUnavailable
from security.qkd_scenarios import drain_reserve, set_link_offline
from security.qkd_topology import build_manager_from_topology, load_topology, qkd_links_from_topology

from models.operations import Incident, IncidentType
from orchestration.adapters.pqc import native_liboqs_present
from orchestration.adapters.qkd import qkd_key_status
from orchestration.integrations import DependencyUnavailable, Integrations, LabContext


DEMO_TOPOLOGY = Path(__file__).resolve().parents[2] / "data" / "topology_demo.json"


@dataclass(frozen=True)
class QkdServices:
    manager: KeyManager

    async def apply_incident(self, _context: LabContext, incident: Incident) -> None:
        if incident.type is not IncidentType.QKD_UNAVAILABLE:
            return
        links = {link.link_id: link for link in self.manager.status()}
        target = links.get(incident.target_id)
        if target is None:
            raise DependencyUnavailable("The QKD link is not in the configured P5 demo")
        if target.online:
            set_link_offline(self.manager, target.link_id)
        if target.pool.available:
            drain_reserve(self.manager, target.link_id)

    def attach(self, integrations: Integrations) -> Integrations:
        async def apply(context: LabContext, incident: Incident) -> None:
            await self.apply_incident(context, incident)
            if integrations.incident is not None:
                await integrations.incident(context, incident)

        return replace(
            integrations,
            key_status=integrations.key_status or qkd_key_status(self.manager.status),
            incident=apply,
        )


def build_qkd_services(resources: ExitStack, topology_path: Path = DEMO_TOPOLOGY) -> QkdServices:
    topology = load_topology(topology_path)
    pqc_provider = None
    if native_liboqs_present():
        from security.pqc_bridge import build_lab_pqc, pqc_available

        if pqc_available():
            links = {
                link.link_id: (link.endpoint_a, link.endpoint_b)
                for link in qkd_links_from_topology(topology)
            }
            try:
                pqc_provider = resources.enter_context(build_lab_pqc(links))
            except KeyUnavailable:
                # P5's public diagnostics expose pqc_configured=false.
                pass
    return QkdServices(build_manager_from_topology(topology, pqc_provider=pqc_provider, warmup_rounds=1))
