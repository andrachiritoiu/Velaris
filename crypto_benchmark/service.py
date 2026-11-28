"""Persist, retrieve, list, and export actual benchmark executions."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

from orchestration.storage import StateStore

from .errors import (
    BenchmarkBusy,
    BenchmarkGenerationError,
    BenchmarkNotFound,
    BenchmarkUnavailable,
)
from .evidence import summary_from_document
from .exporters import export_csv, export_json
from .models import BenchmarkConfig, BenchmarkList, BenchmarkResult, BenchmarkSummary
from .runner import BenchmarkRunner


class BenchmarkService:
    """API-facing facade over the runner, SQLite storage, and exporters."""

    def __init__(self, store: StateStore, runner: BenchmarkRunner | None = None) -> None:
        self.store = store
        self.runner = runner or BenchmarkRunner()
        self._run_lock = threading.Lock()

    def run(self, config: BenchmarkConfig | None = None) -> BenchmarkResult:
        """Execute one bounded synchronous benchmark; concurrent runs are rejected."""
        if not self._run_lock.acquire(blocking=False):
            raise BenchmarkBusy("a benchmark run is already in progress")
        try:
            try:
                result = self.runner.run(config or BenchmarkConfig())
            except BenchmarkUnavailable:
                raise
            except Exception as exc:  # noqa: BLE001
                raise BenchmarkGenerationError(
                    f"benchmark execution failed: {type(exc).__name__}"
                ) from exc
            try:
                self.store.save_crypto_benchmark(
                    result.benchmark_id,
                    result.model_dump(mode="json"),
                    datetime.now(timezone.utc).isoformat(),
                )
            except Exception as exc:  # noqa: BLE001
                raise BenchmarkGenerationError(
                    f"benchmark persistence failed: {type(exc).__name__}"
                ) from exc
            return result
        finally:
            self._run_lock.release()

    def get(self, benchmark_id: str) -> BenchmarkResult:
        document = self.store.get_crypto_benchmark(benchmark_id)
        if document is None:
            raise BenchmarkNotFound(benchmark_id)
        return BenchmarkResult.model_validate(document)

    def list(self, limit: int = 20) -> BenchmarkList:
        summaries: list[BenchmarkSummary] = []
        for document in self.store.list_crypto_benchmarks(limit=limit):
            evidence = summary_from_document(document)
            if evidence is None:
                continue
            summaries.append(
                BenchmarkSummary(
                    benchmark_id=evidence["benchmark_id"],
                    generated_at=evidence["generated_at"],
                    schema_version=int(evidence.get("schema_version") or 0),
                    classical_handshake_median_ms=evidence["classical_handshake_median_ms"],
                    pqc_handshake_median_ms=evidence["pqc_handshake_median_ms"],
                    classical_handshake_bytes=evidence["classical_handshake_bytes"],
                    pqc_handshake_bytes=evidence["pqc_handshake_bytes"],
                )
            )
        return BenchmarkList(benchmarks=summaries)

    def export_json(self, benchmark_id: str) -> bytes:
        return export_json(self.get(benchmark_id))

    def export_csv(self, benchmark_id: str) -> bytes:
        return export_csv(self.get(benchmark_id))

    def latest_evidence(self) -> dict[str, Any] | None:
        documents = self.store.list_crypto_benchmarks(limit=1)
        return summary_from_document(documents[0]) if documents else None


__all__ = [
    "BenchmarkBusy",
    "BenchmarkGenerationError",
    "BenchmarkNotFound",
    "BenchmarkService",
]
