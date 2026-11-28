"""End-to-end checks of P5 key management with P4's native PQC provider."""

from __future__ import annotations

from contextlib import ExitStack
from hmac import compare_digest
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from security.key_provider import KEY_SIZE_BYTES, KeyMaterial, KeyNotFound, KeyProvider, KeySource
from security.qkd_scenarios import DEMO_LINKS, build_demo_manager, run_qkd_loss_scenario

if TYPE_CHECKING:
    from app.security.handshake import SessionConfirmation, SignedOffer, SignedResponse
    from app.security.pqc_provider import PQCKeyProvider
    from app.security.session import SessionManager

BACKEND = Path(__file__).resolve().parents[2] / "backend"


class InProcessSessionTransport:
    def __init__(self) -> None:
        self.managers: dict[str, SessionManager] = {}

    def request_handshake(self, peer_id: str, offer: SignedOffer) -> SignedResponse:
        return self.managers[peer_id].accept_offer(offer)

    def deliver_confirmation(self, peer_id: str, confirmation: SessionConfirmation) -> None:
        self.managers[peer_id].receive_confirmation(confirmation)


class LabKeyProvider:
    """Dispatch the scenario's endpoint requests to their local providers."""

    source = KeySource.PQC

    def __init__(self, providers: dict[str, PQCKeyProvider]) -> None:
        self._providers = providers

    def is_available(self, link_id: str) -> bool:
        return any(provider.is_available(link_id) for provider in self._providers.values())

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        return self._provider(requester_id).get_key(link_id, requester_id)

    def get_key_by_id(
        self,
        link_id: str,
        key_id: str,
        requester_id: str,
        handshake: bytes | None = None,
    ) -> KeyMaterial:
        return self._provider(requester_id).get_key_by_id(link_id, key_id, requester_id, handshake)

    def _provider(self, requester_id: str) -> PQCKeyProvider:
        provider = self._providers.get(requester_id)
        if provider is None:
            raise KeyNotFound("key not found")
        return provider


@pytest.fixture
def real_provider(monkeypatch):
    monkeypatch.syspath_prepend(str(BACKEND))
    from app.security.authentication import MLDSASigningKey, TrustStore
    from app.security.handshake import HandshakeEndpoint
    from app.security.pqc_provider import PQCKeyProvider, PQCLink
    from app.security.session import SessionManager

    links = [PQCLink(config.link_id, config.endpoint_a, config.endpoint_b) for config in DEMO_LINKS]
    peer_ids = sorted({peer for link in links for peer in link.endpoints()})
    transport = InProcessSessionTransport()
    with ExitStack() as stack:
        keys = {peer: stack.enter_context(MLDSASigningKey.generate()) for peer in peer_ids}
        trust = TrustStore({peer: key.public_key for peer, key in keys.items()})
        for peer, key in keys.items():
            endpoint = HandshakeEndpoint(peer, key, trust)
            stack.callback(endpoint.close)
            transport.managers[peer] = SessionManager(endpoint, transport)
        providers = {
            peer: PQCKeyProvider(peer, manager, links)
            for peer, manager in transport.managers.items()
        }
        yield LabKeyProvider(providers)


def test_provider_satisfies_contract(real_provider) -> None:
    prov = real_provider
    assert isinstance(prov, KeyProvider)
    assert prov.source is KeySource.PQC
    cfg = DEMO_LINKS[0]
    key = prov.get_key(cfg.link_id, cfg.endpoint_a)
    assert key.source is KeySource.PQC and key.link_id == cfg.link_id
    assert len(key.key) == KEY_SIZE_BYTES
    peer = prov.get_key_by_id(cfg.link_id, key.key_id, cfg.endpoint_b, key.handshake)
    assert compare_digest(peer.key, key.key)
    assert (peer.source, peer.link_id, peer.key_id) == (key.source, key.link_id, key.key_id)
    with pytest.raises(KeyNotFound):  # one-time delivery
        prov.get_key_by_id(cfg.link_id, key.key_id, cfg.endpoint_b, key.handshake)
    other = prov.get_key(cfg.link_id, cfg.endpoint_a)
    with pytest.raises(KeyNotFound):  # only the designated peer
        prov.get_key_by_id(cfg.link_id, other.key_id, cfg.endpoint_a, other.handshake)
    assert key.key.hex() not in repr(key)


def test_loss_scenario_falls_back_to_real_pqc(real_provider) -> None:
    prov = real_provider
    report = run_qkd_loss_scenario(build_demo_manager(prov))
    step = next(s for s in report.steps if s.step == "qkd_offline_reserve_drained")
    by_policy = {o.client_id: o for o in step.outcomes}
    served = [o for o in by_policy.values() if o.served]
    blocked = [o for o in by_policy.values() if not o.served]
    assert served and all(o.source is KeySource.PQC for o in served)
    assert len(blocked) == 1  # the QKD-only client
    assert report.audit_valid
