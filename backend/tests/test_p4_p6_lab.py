"""Exercise real P4 authenticated key establishment with the P6 data plane."""

from lab.demo import run_demo


def test_p4_authenticated_handshake_delivers_p6_aes_gcm_probe():
    result = run_demo(use_p4_handshake=True)
    recovered = result["stages"][-1]
    recovery, blocked = recovered["execution"]["allocations"]
    assert recovery["key_source"] == "PQC"
    assert blocked["reason"] == "QKD_KEY_UNAVAILABLE"

    probe, = recovered["probes"]
    assert probe["outcome"] == "ACCEPTED"
    assert probe["payload_matches"] is True
    route = next(route for route in recovered["crypto_map"]["routes"] if route["route_id"] == probe["route_id"])
    assert route["data_cipher"] == "AES-256-GCM"
    delivery, = result["recovered_deliveries"]
    assert delivery["delivery_id"] == probe["delivery_id"]
