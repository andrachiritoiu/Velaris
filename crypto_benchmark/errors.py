"""Dependency-light benchmark errors shared by the API and service."""

from __future__ import annotations


class BenchmarkUnavailable(RuntimeError):
    """A needed cryptographic provider is unavailable in this environment."""


class BenchmarkNotFound(LookupError):
    """No stored benchmark has the requested identifier."""


class BenchmarkBusy(RuntimeError):
    """A synchronous benchmark run is already in progress."""


class BenchmarkGenerationError(RuntimeError):
    """A benchmark run could not be executed or persisted."""


__all__ = [
    "BenchmarkBusy",
    "BenchmarkGenerationError",
    "BenchmarkNotFound",
    "BenchmarkUnavailable",
]
