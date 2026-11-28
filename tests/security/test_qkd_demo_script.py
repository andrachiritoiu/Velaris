"""Run the terminal demo in-process: headers, placeholder banner, no key bytes."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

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
    for header in ("[A]", "[B]", "[C]", "[D]", "[E]", "[F]"):
        assert header in out
    assert "EMULATED" in out
    if demo.find_real_pqc_provider() is None:
        assert "PQC: PLACEHOLDER (not ML-KEM) - P4 provider not integrated yet" in out
    assert "ABORT: qber_above_threshold" in out
    assert "ABORT: auth_failed" in out
    assert "chain verify(): True" in out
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


def test_finds_p4_provider_when_present(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A PQCKeyProvider at the agreed path is picked up and built with the demo links."""
    demo = _load()
    pkg = tmp_path / "app" / "security"
    pkg.mkdir(parents=True)
    (tmp_path / "app" / "__init__.py").write_text("")
    (pkg / "__init__.py").write_text("")
    (pkg / "pqc_key_provider.py").write_text(
        "from security.key_provider import KeySource\n"
        "class PQCKeyProvider:\n"
        "    source = KeySource.PQC\n"
        "    def __init__(self, links):\n"
        "        self.links = links\n"
        "    def is_available(self, link_id):\n"
        "        return link_id in self.links\n"
        "    def get_key(self, link_id, requester_id):\n"
        "        raise NotImplementedError\n"
        "    def get_key_by_id(self, link_id, key_id, requester_id, handshake=None):\n"
        "        raise NotImplementedError\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    for name in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
        monkeypatch.delitem(sys.modules, name)
    prov = demo.find_real_pqc_provider()
    assert prov is not None and type(prov).__name__ == "PQCKeyProvider"
    assert set(prov.links) == {c.link_id for c in demo.DEMO_LINKS}  # type: ignore[attr-defined]
