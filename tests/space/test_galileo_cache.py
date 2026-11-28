"""Cache reading: sha256 verification and failure modes (never fabricate -> UNKNOWN)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from graph.constants import DataLabel, TimingStatus
from space.galileo_cache import read_cached_nav  # pyright: ignore[reportMissingImports]

SRC = Path("data/galileo")


def test_real_cache_ok() -> None:
    c = read_cached_nav(SRC)
    assert c.text and "RINEX VERSION" in c.text
    assert c.provenance is not None
    assert c.provenance.label == DataLabel.REAL_RECORDED
    assert c.provenance.sha256 == json.loads((SRC / "provenance.json").read_text())["sha256"]
    assert c.status != TimingStatus.UNKNOWN


def test_sha_mismatch(tmp_path: Path) -> None:
    for f in SRC.iterdir():
        shutil.copy(f, tmp_path / f.name)
    p = json.loads((tmp_path / "provenance.json").read_text())
    p["sha256"] = "0" * 64
    (tmp_path / "provenance.json").write_text(json.dumps(p))
    c = read_cached_nav(tmp_path)
    assert c.status == TimingStatus.UNKNOWN
    assert c.text is None
    assert "sha" in c.reason.lower()


def test_missing_dir(tmp_path: Path) -> None:
    c = read_cached_nav(tmp_path / "nope")
    assert c.status == TimingStatus.UNKNOWN
    assert c.text is None and c.reason


def test_missing_data_file(tmp_path: Path) -> None:
    shutil.copy(SRC / "provenance.json", tmp_path / "provenance.json")
    c = read_cached_nav(tmp_path)
    assert c.status == TimingStatus.UNKNOWN and c.text is None
