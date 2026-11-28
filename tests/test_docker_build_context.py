"""Every local COPY source in the Dockerfile must survive .dockerignore.

.dockerignore is an allowlist ("**" then "!path" entries). A directory that is
COPY'd but not re-included makes `docker compose up --build` fail with
'"/<dir>": not found' (this happened with crypto_benchmark/).
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _rules() -> list[tuple[bool, str]]:
    rules = []
    for raw in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        rules.append((negated, line.lstrip("!").rstrip("/")))
    return rules


def _included(path: str, rules: list[tuple[bool, str]]) -> bool:
    """Docker semantics: the last matching rule wins; '!' re-includes."""
    included = True
    for negated, pattern in rules:
        if pattern == "**" or fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(path, pattern + "/**"):
            included = negated
    return included


def _copy_sources() -> list[str]:
    sources = []
    for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*COPY\s+(.*)", line)
        if not match or "--from=" in match.group(1):
            continue
        parts = [p for p in match.group(1).split() if not p.startswith("--")]
        sources.extend(p.rstrip("/") for p in parts[:-1] if p not in (".", "./"))
    return sources


@pytest.mark.skipif(
    not (ROOT / "Dockerfile").is_file() or not (ROOT / ".dockerignore").is_file(),
    reason="Dockerfile/.dockerignore are not part of the image (test runs from a checkout)",
)
def test_dockerfile_copy_sources_are_in_build_context() -> None:
    rules = _rules()
    sources = _copy_sources()
    assert sources, "no COPY sources parsed from Dockerfile"
    missing = [s for s in sources if not (ROOT / s).exists() or not _included(s, rules)]
    assert not missing, f"COPY sources excluded by .dockerignore or absent: {missing}"
