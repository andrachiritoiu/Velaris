"""Execute both benchmark profiles and assemble one reproducible result."""

from __future__ import annotations

import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .analysis import comparisons, migration_assessment, network_results, payload_comparisons
from .errors import BenchmarkUnavailable
from .models import BenchmarkConfig, BenchmarkResult, ExecutionEnvironment
from .profiles import ClassicalProfile, PQCProfile, run_profile

APPLICATION_VERSION = "0.1.0"
_PROJECT_ROOT = Path(__file__).resolve().parents[1]

LIMITATIONS = [
    "Every timing in this report came from actual local execution; it is not a universal performance claim.",
    "Both profiles execute a simplified two-message authenticated handshake in isolated local instances.",
    "The production P4/P6 handshake has additional state, validation, and orchestration work not measured here.",
    "Network scenarios are illustrative models of serialization and propagation, not measured link behavior.",
    "Packet loss, jitter, retransmission, queueing, and CPU frequency scaling are not simulated.",
    "CPU process time and tracemalloc peak are coarse resource indicators, not a dedicated memory profile.",
    "No cryptographic primitive is implemented by this benchmark; providers retain their native implementations.",
    "A benchmark result alone does not establish production readiness, security certification, or quantum safety.",
    "QKD is not part of this comparison; the PQC profile uses ML-KEM-768 and ML-DSA-65.",
]


def _git_commit() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=_PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = completed.stdout.strip()
    return value if completed.returncode == 0 and value else None


def execution_environment() -> ExecutionEnvironment:
    try:
        import cryptography

        cryptography_version = cryptography.__version__
    except Exception:  # noqa: BLE001
        cryptography_version = "unavailable"
    try:
        import oqs

        liboqs_version = oqs.oqs_version()
        liboqs_python_version = oqs.oqs_python_version()
    except Exception:  # noqa: BLE001
        liboqs_version = None
        liboqs_python_version = None
    return ExecutionEnvironment(
        platform=platform.platform(),
        system=platform.system(),
        machine=platform.machine(),
        processor=platform.processor() or None,
        python_version=platform.python_version(),
        python_implementation=platform.python_implementation(),
        cpu_count=os.cpu_count(),
        cryptography_version=cryptography_version,
        liboqs_version=liboqs_version,
        liboqs_python_version=liboqs_python_version,
    )


class BenchmarkRunner:
    """Run the classical and PQC profiles back-to-back with one configuration."""

    def run(self, config: BenchmarkConfig) -> BenchmarkResult:
        classical = run_profile(ClassicalProfile(), config)
        pqc = run_profile(PQCProfile(), config)
        generated_at = datetime.now(timezone.utc)
        return BenchmarkResult(
            benchmark_id=f"bench-{uuid4().hex}",
            generated_at=generated_at,
            application_version=APPLICATION_VERSION,
            git_commit=_git_commit(),
            environment=execution_environment(),
            config=config,
            classical=classical,
            pqc=pqc,
            comparisons=comparisons(classical, pqc),
            payload_comparisons=payload_comparisons(classical, pqc),
            network=network_results(config, classical, pqc),
            migration=migration_assessment(config, classical, pqc),
            limitations=LIMITATIONS,
        )


__all__ = [
    "APPLICATION_VERSION",
    "BenchmarkRunner",
    "BenchmarkUnavailable",
    "execution_environment",
]
