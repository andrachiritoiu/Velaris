"""MANUAL, one-off: download a daily broadcast navigation file (RINEX 3/4, mixed
constellations incl. Galileo) from the BKG IGS archive and record provenance.

Never imported or called at runtime: the app only reads the cached copy in
data/galileo/ (see space/galileo_cache.py).

Usage:  python scripts/fetch_galileo.py 2026 331
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ARCHIVE = "https://igs.bkg.bund.de/root_ftp/IGS/BRDC/{y}/{d:03d}/BRDC00WRD_S_{y}{d:03d}0000_01D_MN.rnx.gz"
OUT_DIR = Path("data/galileo")


def main(year: int, doy: int) -> None:
    url = ARCHIVE.format(y=year, d=doy)
    name = url.rsplit("/", 1)[1]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "c3-orbit-hackathon/0.1"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    (OUT_DIR / name).write_bytes(data)
    provenance = {
        "file_name": name,
        "source_url": url,
        "source_archive": "BKG GNSS Data Center, IGS broadcast ephemeris (merged daily BRDC)",
        "retrieved_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size_bytes": len(data),
        "label": "REAL_RECORDED",
        "data_day": f"{year}-{doy:03d} (year-day of year, UTC)",
        "notes": "Merged broadcast navigation messages as recorded by IGS stations; P2 uses Galileo records only.",
    }
    (OUT_DIR / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(provenance, indent=2))


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
