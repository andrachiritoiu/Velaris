"""End-to-end check of P5's key manager with P4's real PQC provider.

Skipped until P4's ``PQCKeyProvider`` (issue #18) is importable from
``backend/app/security/pqc_key_provider.py`` and liboqs is installed. When it
runs, it uses the real ML-KEM provider, not a fake.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

from security.key_provider import KEY_SIZE_BYTES, KeyNotFound, KeyProvider, KeySource
from security.qkd_scenarios import DEMO_LINKS, build_demo_manager, run_qkd_loss_scenario

BACKEND = Path(__file__).resolve().parents[2] / "backend"


def _real_provider() -> Any:
    if str(BACKEND) not in sys.path:
        sys.path.append(str(BACKEND))
    try:
        import app.security.pqc_key_provider as mod  # type: ignore[import-not-found]
    except Exception as exc:  # module missing or liboqs not loadable
        pytest.skip(f"P4 PQCKeyProvider not available: {type(exc).__name__}")
    # Only P4's real module counts (other tests may have imported a stub).
    if Path(getattr(mod, "__file__", "") or "").resolve().parent != BACKEND / "app" / "security":
        pytest.skip("app.security.pqc_key_provider is not P4's module")
    PQCKeyProvider = mod.PQCKeyProvider
    links = {c.link_id: (c.endpoint_a, c.endpoint_b) for c in DEMO_LINKS}
    try:
        prov = PQCKeyProvider(links=links)
    except Exception as exc:
        pytest.skip(f"P4 PQCKeyProvider cannot start: {type(exc).__name__}")
    if not all(prov.is_available(lid) for lid in links):
        pytest.skip("P4 PQCKeyProvider reports PQC unavailable (liboqs?)")
    return prov


def test_provider_satisfies_contract() -> None:
    prov = _real_provider()
    assert isinstance(prov, KeyProvider)
    assert prov.source is KeySource.PQC
    cfg = DEMO_LINKS[0]
    key = prov.get_key(cfg.link_id, cfg.endpoint_a)
    assert key.source is KeySource.PQC and key.link_id == cfg.link_id
    assert len(key.key) == KEY_SIZE_BYTES
    peer = prov.get_key_by_id(cfg.link_id, key.key_id, cfg.endpoint_b, key.handshake)
    assert peer == key  # constant-time equality, same bytes at both ends
    with pytest.raises(KeyNotFound):  # one-time delivery
        prov.get_key_by_id(cfg.link_id, key.key_id, cfg.endpoint_b, key.handshake)
    other = prov.get_key(cfg.link_id, cfg.endpoint_a)
    with pytest.raises(KeyNotFound):  # only the designated peer
        prov.get_key_by_id(cfg.link_id, other.key_id, cfg.endpoint_a, other.handshake)
    assert key.key.hex() not in repr(key)


def test_loss_scenario_falls_back_to_real_pqc() -> None:
    prov = _real_provider()
    report = run_qkd_loss_scenario(build_demo_manager(prov))
    step = next(s for s in report.steps if s.step == "qkd_offline_reserve_drained")
    by_policy = {o.client_id: o for o in step.outcomes}
    served = [o for o in by_policy.values() if o.served]
    blocked = [o for o in by_policy.values() if not o.served]
    assert served and all(o.source is KeySource.PQC for o in served)
    assert len(blocked) == 1  # the QKD-only client
    assert report.audit_valid
