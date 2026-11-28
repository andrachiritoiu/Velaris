"""End-to-end check of P5's key manager with P4's real PQC (liboqs required).

Skipped when liboqs / P4 is not available. Uses the real ML-KEM-768 + ML-DSA-65
provider through ``build_lab_pqc`` (in-memory lab transport), not a fake.
"""

from __future__ import annotations

import hmac
from collections.abc import Iterator

import pytest

from security.key_provider import KEY_SIZE_BYTES, KeyNotFound, KeyProvider, KeySource
from security.pqc_bridge import EndpointRoutedPQCProvider, build_lab_pqc, pqc_available
from security.qkd_scenarios import DEMO_LINKS, build_demo_manager, run_qkd_loss_scenario

pytestmark = pytest.mark.skipif(not pqc_available(), reason="P4 PQC / liboqs not available")


@pytest.fixture()
def prov() -> Iterator[EndpointRoutedPQCProvider]:
    links = {c.link_id: (c.endpoint_a, c.endpoint_b) for c in DEMO_LINKS}
    with build_lab_pqc(links) as p:
        yield p


def test_provider_satisfies_contract(prov: EndpointRoutedPQCProvider) -> None:
    assert isinstance(prov, KeyProvider)
    assert prov.source is KeySource.PQC
    cfg = DEMO_LINKS[0]
    assert prov.is_available(cfg.link_id)
    key = prov.get_key(cfg.link_id, cfg.endpoint_a)
    assert key.source is KeySource.PQC and key.link_id == cfg.link_id
    assert len(key.key) == KEY_SIZE_BYTES
    peer = prov.get_key_by_id(cfg.link_id, key.key_id, cfg.endpoint_b, key.handshake)
    assert peer.key_id == key.key_id and hmac.compare_digest(peer.key, key.key)
    with pytest.raises(KeyNotFound):  # one-time delivery
        prov.get_key_by_id(cfg.link_id, key.key_id, cfg.endpoint_b, key.handshake)
    other = prov.get_key(cfg.link_id, cfg.endpoint_a)
    with pytest.raises(KeyNotFound):  # only the designated peer
        prov.get_key_by_id(cfg.link_id, other.key_id, cfg.endpoint_a, other.handshake)
    assert key.key.hex() not in repr(key)


def test_loss_scenario_falls_back_to_real_pqc(prov: EndpointRoutedPQCProvider) -> None:
    report = run_qkd_loss_scenario(build_demo_manager(prov))
    step = next(s for s in report.steps if s.step == "qkd_offline_reserve_drained")
    served = [o for o in step.outcomes if o.served]
    blocked = [o for o in step.outcomes if not o.served]
    assert served and all(o.source is KeySource.PQC for o in served)
    assert len(blocked) == 1  # only the QKD-only client (CL-MIL)
    assert blocked[0].client_id == "CL-MIL"
    assert report.audit_valid
