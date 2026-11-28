"""P4-12 tests for the reproducible PQC benchmark and results schema."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BENCHMARKS = ROOT / "benchmarks"
RESULTS_FILE = BENCHMARKS / "results" / "pqc_benchmark.json"
if str(BENCHMARKS) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS))

import pqc_benchmark  # noqa: E402

STAT_KEYS = {"unit", "samples", "median", "mean", "p95", "min", "max"}
EXPECTED_SIZES = {
    "mlkem_768_public_key": 1184,
    "mlkem_768_secret_key": 2400,
    "mlkem_768_ciphertext": 1088,
    "mlkem_768_shared_secret": 32,
    "mldsa_65_public_key": 1952,
    "mldsa_65_secret_key": 4032,
    "mldsa_65_signature": 3309,
    "hkdf_sha256_output": 32,
    "hkdf_sha256_salt": 32,
}
BENCHMARK_NAMES = {
    "mlkem_768_keygen",
    "mlkem_768_encapsulation",
    "mlkem_768_decapsulation",
    "mldsa_65_keygen",
    "mldsa_65_sign",
    "mldsa_65_verify",
    "hkdf_sha256_derive",
    "authenticated_handshake",
    "session_establishment",
    "session_rotation",
}


def _assert_stat(stat: dict, samples: int) -> None:
    assert set(stat) == STAT_KEYS
    assert stat["unit"] == "ns"
    assert stat["samples"] == samples
    assert 0 <= stat["min"] <= stat["median"] <= stat["max"]
    assert 0 <= stat["min"] <= stat["mean"] <= stat["max"]
    assert 0 <= stat["min"] <= stat["p95"] <= stat["max"]


def _assert_sizes(sizes: dict) -> None:
    assert set(sizes) == set(EXPECTED_SIZES)
    for name, expected in EXPECTED_SIZES.items():
        entry = sizes[name]
        assert entry["bytes"] == expected
        assert entry["expected"] == expected
        assert entry["verified"] is True
        assert entry["unit"] == "bytes"


def test_summarize_statistics() -> None:
    stat = pqc_benchmark.summarize([1, 2, 3, 4, 5])
    assert set(stat) == STAT_KEYS
    assert stat["unit"] == "ns"
    assert stat["samples"] == 5
    assert stat["median"] == 3.0
    assert stat["mean"] == 3.0
    assert stat["p95"] == 5.0
    assert stat["min"] == 1
    assert stat["max"] == 5

    with pytest.raises(ValueError):
        pqc_benchmark.summarize([])


def test_small_benchmark_schema_and_sizes() -> None:
    result = pqc_benchmark.run_benchmark(warmup=1, iterations=3)

    assert result["schema_version"] == 1
    assert result["config"]["warmup_iterations"] == 1
    assert result["config"]["measured_iterations"] == 3
    assert result["config"]["timer"] == "time.perf_counter_ns"
    assert result["environment"]["liboqs_version"].startswith("0.16")
    assert result["environment"]["python_version"]
    assert result["environment"]["processor"]
    assert "generated_at_utc" in result

    _assert_sizes(result["object_sizes"])
    assert set(result["benchmarks"]) == BENCHMARK_NAMES
    for stat in result["benchmarks"].values():
        _assert_stat(stat, 3)

    fallback = result["fallback"]
    _assert_stat(fallback["recovery"], 3)
    assert fallback["key_source"] == "PQC"
    assert fallback["payload_verified"] is True
    assert set(fallback["phases"]) == {
        "fallback_key_issue",
        "peer_key_retrieval",
        "aes_gcm_delivery",
    }
    for stat in fallback["phases"].values():
        _assert_stat(stat, 3)

    transmission = result["transmission_sizes"]
    assert transmission["unit"] == "bytes"
    assert transmission["offer_signature"] == 3309
    assert transmission["response_signature"] == 3309
    assert transmission["confirmation_mac"] == 32
    assert transmission["total_handshake"] > 0

    # A benchmark run must never emit its synthetic secret inputs.
    text = json.dumps(result, sort_keys=True)
    assert pqc_benchmark.IKM.hex() not in text
    assert pqc_benchmark.SALT.hex() not in text
    assert pqc_benchmark.MESSAGE.hex() not in text


def test_committed_results_are_valid() -> None:
    assert RESULTS_FILE.is_file(), (
        "benchmarks/results/pqc_benchmark.json must be generated"
    )
    result = json.loads(RESULTS_FILE.read_text(encoding="utf-8"))

    assert result["schema_version"] == 1
    assert result["config"]["warmup_iterations"] == 5
    assert result["config"]["measured_iterations"] == 100
    assert result["config"]["timer"] == "time.perf_counter_ns"
    assert result["environment"]["liboqs_version"].startswith("0.16")

    _assert_sizes(result["object_sizes"])
    for name, stat in result["benchmarks"].items():
        assert name in BENCHMARK_NAMES
        _assert_stat(stat, 100)

    fallback = result["fallback"]
    _assert_stat(fallback["recovery"], 100)
    assert fallback["key_source"] == "PQC"
    assert fallback["payload_verified"] is True
    for stat in fallback["phases"].values():
        _assert_stat(stat, 100)


def test_invalid_arguments_rejected() -> None:
    with pytest.raises(ValueError):
        pqc_benchmark.run_benchmark(warmup=-1, iterations=1)
    with pytest.raises(ValueError):
        pqc_benchmark.run_benchmark(warmup=1, iterations=0)
