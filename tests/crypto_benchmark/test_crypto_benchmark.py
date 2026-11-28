"""Real execution tests for the classical versus PQC benchmark.

No wall-clock threshold or fabricated performance value is asserted here.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from fastapi.testclient import TestClient

from crypto_benchmark.__main__ import main as cli_main
from crypto_benchmark.analysis import migration_assessment
from crypto_benchmark.errors import BenchmarkBusy, BenchmarkGenerationError
from crypto_benchmark.exporters import export_json
from crypto_benchmark.models import BenchmarkConfig, BenchmarkResult, NetworkScenario
from crypto_benchmark.profiles import ClassicalProfile, run_profile
from crypto_benchmark.runner import BenchmarkRunner
from crypto_benchmark.service import BenchmarkService
from crypto_benchmark.stats import (
    compare,
    percentile_nearest_rank,
    summarize,
    throughput_mib_s,
    transmission_ms,
)
from main import create_app
from models.operations import RunStage, RunState, RunStatus
from models.topology import Topology
from orchestration.storage import StateStore
from security_evidence.exporters import export_pdf
from security_evidence.integrity import verify_digest
from security_evidence.service import SecurityEvidenceService

TOPOLOGY_FILE = Path(__file__).resolve().parents[2] / "data" / "topology_demo.p1.json"


def small_config() -> BenchmarkConfig:
    return BenchmarkConfig(
        warmup_iterations=2,
        measured_iterations=5,
        payload_sizes=[64, 1024],
        scenarios=[
            NetworkScenario(
                name="test-leo",
                description="Test-only illustrative link",
                bandwidth_mbps=20,
                round_trip_ms=40,
            )
        ],
    )


@pytest.fixture(scope="module")
def result() -> BenchmarkResult:
    return BenchmarkRunner().run(small_config())


def _keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {item for child in value.values() for item in _keys(child)}
    if isinstance(value, list):
        return {item for child in value for item in _keys(child)}
    return set()


def test_actual_profiles_establish_authenticated_sessions(result: BenchmarkResult) -> None:
    assert result.classical.profile.value == "classical"
    assert result.pqc.profile.value == "pqc"
    for profile in (result.classical, result.pqc):
        assert profile.handshake.authentication_outcome is True
        assert profile.handshake.session_established is True
        assert profile.handshake.encrypted_payload_exchange is True
        assert profile.handshake.messages == 2
        assert profile.handshake.sequential_round_trips == 1
        assert profile.operations["handshake"].samples == 5
        assert profile.operations["handshake"].median is not None
        assert profile.operations["handshake"].p95 is not None
        assert profile.operations["handshake"].p99 is None
        assert profile.operations["identity_key_generation"].samples >= 1
        assert profile.operations["handshake"].failed_samples == 0
        assert profile.handshake.serialized_bytes > 0
        assert profile.handshake.raw_key_establishment_bytes > 0
        assert profile.handshake.raw_signature_bytes > 0
        assert profile.handshake.serialization_overhead_bytes >= 0
        assert len(profile.payloads) == 2
        for payload in profile.payloads:
            assert payload.encryption.samples == 5
            assert payload.decryption.samples == 5
            assert payload.ciphertext_size_bytes == payload.payload_size_bytes + 16
            assert payload.total_encrypted_overhead_bytes == 16
            assert payload.encryption_throughput_mib_s is not None

    assert result.classical.sizes["key_establishment_public_key_bytes"] == 32
    assert result.classical.sizes["authentication_public_key_bytes"] == 32
    assert result.classical.sizes["signature_bytes"] == 64
    assert result.classical.sizes["key_establishment_message_bytes"] == 64
    assert result.classical.sizes["authentication_message_bytes"] == 128

    assert result.pqc.sizes["key_establishment_public_key_bytes"] == 1184
    assert result.pqc.sizes["key_establishment_private_key_bytes"] == 2400
    assert result.pqc.sizes["authentication_public_key_bytes"] == 1952
    assert result.pqc.sizes["authentication_private_key_bytes"] == 4032
    assert result.pqc.sizes["signature_bytes"] == 3309
    assert result.pqc.sizes["key_establishment_message_bytes"] == 1184 + 1088
    assert result.pqc.sizes["authentication_message_bytes"] == 3309 * 2
    assert result.pqc.handshake.serialized_bytes > result.classical.handshake.serialized_bytes


def test_comparisons_network_and_migration_are_derived_from_actual_data(
    result: BenchmarkResult,
) -> None:
    assert result.comparisons
    assert result.payload_comparisons
    assert len(result.payload_comparisons) == 2
    assert len(result.network) == 2
    assert {item.profile.value for item in result.network} == {"classical", "pqc"}
    assert result.network[0].packet_loss_modeled is False
    assert result.network[0].assumptions
    assert result.migration.outcome == "informational"
    assert result.migration.additional_handshake_bytes == (
        result.pqc.handshake.serialized_bytes - result.classical.handshake.serialized_bytes
    )
    assert "not a production-readiness" in " ".join(result.migration.notes)
    assert result.environment.python_version
    assert result.limitations and any("actual local execution" in item for item in result.limitations)
    assert result.git_commit is None or len(result.git_commit) == 40


def test_migration_thresholds_are_optional_and_explicit(result: BenchmarkResult) -> None:
    assert result.migration.outcome == "informational"
    exceeding = migration_assessment(
        result.config.model_copy(update={"max_handshake_bytes": 1}),
        result.classical,
        result.pqc,
    )
    assert exceeding.outcome == "exceeds_threshold"
    generous = migration_assessment(
        result.config.model_copy(update={"max_handshake_bytes": 10**9}),
        result.classical,
        result.pqc,
    )
    assert generous.outcome == "within_threshold"
    assert "not a production-readiness decision" in " ".join(generous.notes)


def test_stats_are_nearest_rank_and_p99_needs_100_samples() -> None:
    assert percentile_nearest_rank([4, 1, 3, 2], 95) == 4
    assert summarize([1.0] * 99).p99 is None
    assert summarize([1.0] * 100).p99 == 1.0
    assert summarize([1.0, 2.0], include_raw_samples=True).samples_exported == [1.0, 2.0]
    empty = summarize([], failed_samples=3)
    assert empty.samples == 0 and empty.failed_samples == 3 and empty.median is None
    no_baseline = compare("x", "ms", 0, 2)
    assert no_baseline.ratio is None and no_baseline.relative_overhead_percent is None
    assert compare("x", "ms", 2, 4).ratio == 2
    assert transmission_ms(1000, 1) == 8
    assert throughput_mib_s(1024 * 1024, 1000) == 1


def test_serialized_result_has_no_secret_material(result: BenchmarkResult) -> None:
    document = json.loads(export_json(result))
    forbidden = {"key", "secret", "shared_secret", "session_key", "private_key", "plaintext"}
    assert not (forbidden & _keys(document))
    text = json.dumps(document)
    assert "BEGIN PRIVATE" not in text
    assert "BEGIN OPENSSH" not in text
    assert "-----BEGIN" not in text


def test_service_rejects_a_concurrent_run(tmp_path: Path) -> None:
    service = BenchmarkService(StateStore(tmp_path / "bench.sqlite3"))
    assert service._run_lock.acquire(blocking=False) is True
    try:
        with pytest.raises(BenchmarkBusy):
            service.run(BenchmarkConfig(measured_iterations=1, payload_sizes=[64], scenarios=[]))
    finally:
        service._run_lock.release()


def test_service_maps_execution_bugs_to_generation_errors(tmp_path: Path) -> None:
    class ExplodingRunner:
        def run(self, config):
            raise RuntimeError("intentional execution bug")

    service = BenchmarkService(StateStore(tmp_path / "bench.sqlite3"), runner=ExplodingRunner())
    with pytest.raises(BenchmarkGenerationError):
        service.run(BenchmarkConfig(measured_iterations=1, payload_sizes=[64], scenarios=[]))


def test_failed_iterations_are_reported_not_fabricated() -> None:
    class FailingProfile(ClassicalProfile):
        def handshake(self, payload_size: int = 64):
            raise RuntimeError("intentional failure")

    outcome = run_profile(
        FailingProfile(),
        BenchmarkConfig(
            warmup_iterations=0,
            measured_iterations=2,
            payload_sizes=[64],
            scenarios=[],
        ),
    )
    assert outcome.handshake.messages == 0
    assert outcome.handshake.authentication_outcome is False
    assert outcome.payloads == []
    assert outcome.operations["identity_key_generation"].samples >= 1


def test_api_runs_persists_lists_and_exports_benchmark() -> None:
    config = {
        "warmup_iterations": 0,
        "measured_iterations": 2,
        "payload_sizes": [64],
        "scenarios": [
            {
                "name": "api-test",
                "description": "API test link",
                "bandwidth_mbps": 20,
                "round_trip_ms": 40,
            }
        ],
    }
    with TemporaryDirectory() as directory:
        app = create_app(Path(directory) / "benchmark.sqlite3", lab_mode="disabled")
        with TestClient(app) as client:
            response = client.post("/api/security/benchmarks", json=config)
            assert response.status_code == 201, response.text
            body = response.json()
            benchmark_id = body["benchmark_id"]
            assert body["classical"]["handshake"]["authentication_outcome"] is True
            assert body["pqc"]["handshake"]["authentication_outcome"] is True

            listed = client.get("/api/security/benchmarks")
            assert listed.status_code == 200
            assert listed.json()["benchmarks"][0]["benchmark_id"] == benchmark_id
            fetched = client.get(f"/api/security/benchmarks/{benchmark_id}")
            assert fetched.status_code == 200
            assert fetched.json()["environment"]["python_version"]

            json_export = client.get(f"/api/security/benchmarks/{benchmark_id}/export/json")
            assert json_export.status_code == 200
            assert json_export.headers["content-type"].startswith("application/json")
            exported = json.loads(json_export.content)
            assert exported["benchmark_id"] == benchmark_id

            csv_export = client.get(f"/api/security/benchmarks/{benchmark_id}/export/csv")
            assert csv_export.status_code == 200
            assert csv_export.headers["content-type"].startswith("text/csv")
            rows = list(csv.DictReader(io.StringIO(csv_export.text)))
            assert any(row["section"] == "comparison" for row in rows)
            assert any(row["section"] == "operation" for row in rows)

            assert client.get("/api/security/benchmarks/missing").status_code == 404
            assert client.get("/api/security/benchmarks/missing/export/json").status_code == 404
            assert client.get("/api/security/benchmarks/missing/export/csv").status_code == 404


def test_security_report_includes_latest_benchmark_evidence_without_changing_status(
    tmp_path: Path,
) -> None:
    topology = Topology.model_validate(json.loads(TOPOLOGY_FILE.read_text(encoding="utf-8")))
    store = StateStore(tmp_path / "integration.sqlite3")
    run = RunState(
        run_id="benchmark-report-integration",
        topology_version=topology.topology_version,
        stage=RunStage.REPORTED,
        status=RunStatus.COMPLETED,
    )
    store.create_run(
        run.run_id,
        run.topology_version,
        topology.model_dump(mode="json"),
        run.model_dump(mode="json"),
    )
    benchmark = BenchmarkService(store).run(
        BenchmarkConfig(
            warmup_iterations=0,
            measured_iterations=2,
            payload_sizes=[64],
            scenarios=[],
        )
    )
    report = SecurityEvidenceService(store, simulation_mode="p6").generate_for_run(run.run_id)
    assert report.benchmark_evidence is not None
    assert report.benchmark_evidence["benchmark_id"] == benchmark.benchmark_id
    assert report.benchmark_evidence["classical_handshake_median_ms"] == pytest.approx(
        benchmark.classical.operations["handshake"].median
    )
    assert report.overall_status.value == "PASS"
    assert verify_digest(report)
    exported = json.loads(json.dumps(report.model_dump(mode="json")))
    assert exported["benchmark_evidence"]["benchmark_id"] == benchmark.benchmark_id
    pdf = export_pdf(report)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000


def test_cli_runs_without_the_dashboard(tmp_path: Path) -> None:
    json_path = tmp_path / "benchmark.json"
    csv_path = tmp_path / "benchmark.csv"
    code = cli_main(
        [
            "--iterations",
            "1",
            "--warmup",
            "0",
            "--payload-size",
            "64",
            "--scenario",
            "cli:20:40",
            "--json",
            str(json_path),
            "--csv",
            str(csv_path),
        ]
    )
    assert code == 0
    document = json.loads(json_path.read_text(encoding="utf-8"))
    assert document["classical"]["operations"]["handshake"]["samples"] == 1
    assert document["pqc"]["operations"]["handshake"]["samples"] == 1
    assert "section,profile,metric" in csv_path.read_text(encoding="utf-8")
