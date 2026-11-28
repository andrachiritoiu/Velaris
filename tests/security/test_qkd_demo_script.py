"""Run the terminal demo in-process: headers, placeholder banner, no key bytes."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

from security.pqc_bridge import pqc_available

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "qkd_demo.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("qkd_demo_script", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_demo_runs(capsys: pytest.CaptureFixture[str]) -> None:
    demo = _load()
    assert demo.main(["--seed", "1", "--no-color"]) == 0
    out = capsys.readouterr().out
    for header in ("[A]", "[B]", "[C]", "[D]", "[E]", "[F]", "[G]"):
        assert header in out
    assert "EMULATED" in out
    if pqc_available():
        assert "PQC: real ML-KEM-768 + ML-DSA-65 (P4 provider, in-memory lab transport)" in out
        assert "PLACEHOLDER" not in out
    else:
        assert "PQC: PLACEHOLDER (not ML-KEM) - P4 PQC/liboqs unavailable" in out
    assert "ABORT: qber_above_threshold" in out
    assert "ABORT: auth_failed" in out
    assert "chain verify(): True" in out
    assert "[G] Satellite pass: keys banked in the pass, spent after it" in out
    assert "reserve_exhausted_t_s: " in out and "reserve_exhausted_t_s: None" not in out
    assert "\033[" not in out
    assert not re.search(r"\b[0-9a-fA-F]{64}\b", out)


def test_demo_deterministic_body(capsys: pytest.CaptureFixture[str]) -> None:
    demo = _load()
    demo.main(["--seed", "3", "--no-color"])
    a = capsys.readouterr().out
    demo.main(["--seed", "3", "--no-color"])
    b = capsys.readouterr().out
    strip = lambda s: [ln for ln in s.splitlines() if not ln.startswith("head hash")]  # noqa: E731
    assert strip(a) == strip(b)


def test_find_real_provider_matches_availability() -> None:
    demo = _load()
    prov = demo.find_real_pqc_provider()
    try:
        assert (prov is not None) == pqc_available()
        if prov is not None:
            assert all(prov.is_available(c.link_id) for c in demo.DEMO_LINKS)
    finally:
        if prov is not None:
            prov.close()
