"""Exercise the actual P2/P6 modules and, when installed, P4 liboqs."""

import asyncio

import pytest

pytest.importorskip("networkx")
pytest.importorskip("cryptography.hazmat.primitives.asymmetric.mldsa")

from orchestration.adapters.pqc import native_liboqs_present
from orchestration.demo import _run


@pytest.mark.parametrize("mode", [
    "qkd_emulated",
    pytest.param("pqc", marks=pytest.mark.skipif(not native_liboqs_present(), reason="native P4 liboqs unavailable")),
])
def test_real_civilian_plaintext_to_secure_delivery(mode):
    report = asyncio.run(_run(None, mode))
    assert report["key_source_used"] == mode
    assert report["before"]["plaintext_canary_seen"] is True
    assert report["after"]["receiver_outcome"] == "ACCEPTED"
    assert report["after"]["payload_matches"]
    assert report["after"]["plaintext_canary_seen"] is False
    assert report["after"]["observed_hops"] == report["before"]["observed_hops"]
    assert report["run"]["stage"] == "retested"
    assert report["recorded_galileo"]
    assert all(site["label"] == "REAL_RECORDED" and site["source_sha256"] for site in report["recorded_galileo"])
    assert {site["status"] for site in report["recorded_galileo"]} == {"VERIFIED"}
    assert any(finding["finding"] == "FALSE_REDUNDANCY" for finding in report["graph_risks"])
    assert {item["id"] for item in report["qkd_link_status"]} == {"QKD-GW-BUC", "QKD-GW-FRA", "QKD-GW-BTZ"}
