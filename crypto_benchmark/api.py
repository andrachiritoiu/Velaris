"""Benchmark execution, retrieval, and export API."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Query, Request, Response

from models.topology import Identifier
from orchestration.workflow import WorkflowError

from .errors import (
    BenchmarkBusy,
    BenchmarkGenerationError,
    BenchmarkNotFound,
    BenchmarkUnavailable,
)
from .models import BenchmarkConfig, BenchmarkList, BenchmarkResult

ServiceResolver = Callable[[Request], Any]


def create_crypto_benchmark_router(get_service: ServiceResolver) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["security-benchmark"])

    def service(request: Request) -> Any:
        return get_service(request)

    @router.post(
        "/security/benchmarks",
        response_model=BenchmarkResult,
        status_code=201,
        operation_id="runCryptoBenchmark",
    )
    def run_crypto_benchmark(
        request: Request, config: BenchmarkConfig | None = None
    ) -> BenchmarkResult:
        try:
            return service(request).run(config)
        except BenchmarkBusy:
            raise WorkflowError("conflict", "A benchmark run is already in progress") from None
        except BenchmarkUnavailable:
            raise WorkflowError(
                "dependency_unavailable", "The PQC benchmark provider is unavailable"
            ) from None
        except BenchmarkGenerationError:
            raise WorkflowError("integration_failed", "The benchmark run failed") from None

    @router.get(
        "/security/benchmarks",
        response_model=BenchmarkList,
        operation_id="listCryptoBenchmarks",
    )
    def list_crypto_benchmarks(
        request: Request, limit: int = Query(default=20, ge=1, le=100)
    ) -> BenchmarkList:
        return service(request).list(limit)

    @router.get(
        "/security/benchmarks/{benchmark_id}",
        response_model=BenchmarkResult,
        operation_id="getCryptoBenchmark",
    )
    def get_crypto_benchmark(request: Request, benchmark_id: Identifier) -> BenchmarkResult:
        try:
            return service(request).get(benchmark_id)
        except BenchmarkNotFound:
            raise WorkflowError("missing_resource", "Benchmark not found") from None

    @router.get(
        "/security/benchmarks/{benchmark_id}/export/json",
        operation_id="exportCryptoBenchmarkJson",
        response_class=Response,
    )
    def export_crypto_benchmark_json(request: Request, benchmark_id: Identifier) -> Response:
        try:
            content = service(request).export_json(benchmark_id)
        except BenchmarkNotFound:
            raise WorkflowError("missing_resource", "Benchmark not found") from None
        return Response(
            content=content,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{benchmark_id}.json"',
                "Cache-Control": "no-store",
            },
        )

    @router.get(
        "/security/benchmarks/{benchmark_id}/export/csv",
        operation_id="exportCryptoBenchmarkCsv",
        response_class=Response,
    )
    def export_crypto_benchmark_csv(request: Request, benchmark_id: Identifier) -> Response:
        try:
            content = service(request).export_csv(benchmark_id)
        except BenchmarkNotFound:
            raise WorkflowError("missing_resource", "Benchmark not found") from None
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{benchmark_id}.csv"',
                "Cache-Control": "no-store",
            },
        )

    return router


__all__ = ["create_crypto_benchmark_router"]
