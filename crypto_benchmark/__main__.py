"""CLI: run the actual classical/PQC benchmark without the dashboard."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from orchestration.storage import StateStore

from .exporters import export_csv, export_json
from .models import BenchmarkConfig, NetworkScenario
from .runner import BenchmarkUnavailable
from .service import BenchmarkService


def _scenario(value: str) -> NetworkScenario:
    parts = value.split(":", 2)
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("use NAME:BANDWIDTH_MBPS:ROUND_TRIP_MS")
    name, bandwidth, rtt = parts
    try:
        return NetworkScenario(
            name=name,
            description=f"CLI-supplied illustrative scenario {name}",
            bandwidth_mbps=float(bandwidth),
            round_trip_ms=float(rtt),
        )
    except Exception as exc:  # noqa: BLE001
        raise argparse.ArgumentTypeError(str(exc)) from exc


def parser() -> argparse.ArgumentParser:
    default = BenchmarkConfig()
    result = argparse.ArgumentParser(
        prog="python -m crypto_benchmark",
        description=(
            "Measure X25519/Ed25519 versus ML-KEM-768/ML-DSA-65 with the same "
            "HKDF-SHA256 and AES-256-GCM operations."
        ),
    )
    result.add_argument("--warmup", type=int, default=default.warmup_iterations)
    result.add_argument("--iterations", type=int, default=default.measured_iterations)
    result.add_argument(
        "--payload-size",
        type=int,
        action="append",
        dest="payload_sizes",
        help="repeatable payload size in bytes; defaults to 64,1024,16384,65536,1048576",
    )
    result.add_argument(
        "--scenario",
        type=_scenario,
        action="append",
        dest="scenarios",
        help="repeatable NAME:BANDWIDTH_MBPS:ROUND_TRIP_MS; replaces the defaults",
    )
    result.add_argument("--include-raw-samples", action="store_true")
    result.add_argument("--max-additional-handshake-ms", type=float, default=None)
    result.add_argument("--max-handshake-bytes", type=int, default=None)
    result.add_argument("--database", type=Path, default=None, help="optional SQLite path to persist the result")
    result.add_argument("--json", type=Path, default=None, help="write the full result JSON here")
    result.add_argument("--csv", type=Path, default=None, help="write the tidy comparison CSV here")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        config = BenchmarkConfig(
            warmup_iterations=args.warmup,
            measured_iterations=args.iterations,
            payload_sizes=args.payload_sizes or default_payload_sizes(),
            scenarios=args.scenarios or list(BenchmarkConfig().scenarios),
            include_raw_samples=args.include_raw_samples,
            max_additional_handshake_ms=args.max_additional_handshake_ms,
            max_handshake_bytes=args.max_handshake_bytes,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"invalid benchmark configuration: {exc}", file=sys.stderr)
        return 2

    try:
        result = BenchmarkService(
            StateStore(args.database) if args.database is not None else _NoStore()
        ).run(config)
    except BenchmarkUnavailable as exc:
        print(f"benchmark unavailable: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001
        print(f"benchmark failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    content = export_json(result)
    if args.json is not None:
        args.json.write_bytes(content)
    else:
        sys.stdout.buffer.write(content)
    if args.csv is not None:
        args.csv.write_bytes(export_csv(result))
    print(
        f"benchmark {result.benchmark_id}: classical median "
        f"{result.classical.operations['handshake'].median} ms / "
        f"{result.classical.handshake.serialized_bytes} bytes; PQC median "
        f"{result.pqc.operations['handshake'].median} ms / "
        f"{result.pqc.handshake.serialized_bytes} bytes",
        file=sys.stderr,
    )
    return 0


def default_payload_sizes() -> list[int]:
    return list(BenchmarkConfig().payload_sizes)


class _NoStore:
    """Minimal store-shaped object for CLI runs that do not persist."""

    def save_crypto_benchmark(self, benchmark_id: str, document: dict, created_at: str) -> None:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
