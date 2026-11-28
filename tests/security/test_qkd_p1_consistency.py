"""P1's public key status must agree with P5's own QKD availability.

P1's adapter (orchestration/adapters/qkd.py) marks a QKD link available when
it is ``online`` and its pool has keys; P5 serves QKD from the reserve even
while a link is offline. The two only diverge for an offline link that still
holds reserve keys, which P1's flows never create: its qkd_unavailable incident
takes the link offline AND drains the reserve. This test runs P1's real adapter
and incident handler so a change on either side is caught. Skipped if P1's
orchestration package is not importable.
"""

from __future__ import annotations

import asyncio
from contextlib import ExitStack
from typing import Any

import pytest

P1 = pytest.importorskip("orchestration.adapters.key_manager")
qkd_adapter = pytest.importorskip("orchestration.adapters.qkd")
operations = pytest.importorskip("models.operations")
topology_models = pytest.importorskip("models.topology")


def _views(svc: Any) -> tuple[dict[str, bool], dict[str, bool]]:
    km = svc.manager
    providers = asyncio.run(qkd_adapter.qkd_key_status(km.status)())
    available = topology_models.ResourceStatus.AVAILABLE
    p1 = {p.id: p.status is available for p in providers}
    p5 = {s.link_id: km.qkd_available(s.link_id) for s in km.status()}
    return p1, p5


def test_p1_key_status_matches_p5_through_p1_flows() -> None:
    with ExitStack() as resources:
        svc = P1.build_qkd_services(resources)
        p1, p5 = _views(svc)
        assert p1 == p5 and all(p5.values())  # startup: every link has keys

        for link_id in sorted(p5):  # P1's incident path, one link at a time
            incident = operations.Incident.model_construct(
                type=operations.IncidentType.QKD_UNAVAILABLE, target_id=link_id
            )
            asyncio.run(svc.apply_incident(None, incident))
            p1, p5 = _views(svc)
            assert p1 == p5
            assert p5[link_id] is False
