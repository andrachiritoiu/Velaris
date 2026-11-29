# Galileo navigation data: provenance and use

This note documents the one real Galileo input used by the P2 timing check (`space/galileo*.py`, `space/geometry.py`). Values come from `data/galileo/provenance.json` and the golden spec.

See [EU space data in OrbitalShield](eu-space-data.md) for the API/UI provenance surface and the Copernicus metadata integration.

## 1. What data

| Field | Value |
|---|---|
| Source URL | https://igs.bkg.bund.de/root_ftp/IGS/BRDC/2026/331/BRDC00WRD_S_20263310000_01D_MN.rnx.gz |
| Archive | BKG GNSS Data Center, IGS broadcast ephemeris (merged daily BRDC) |
| File name | `BRDC00WRD_S_20263310000_01D_MN.rnx.gz` (stored in `data/galileo/`) |
| Data day | 2026-331 (year-day of year, UTC) |
| retrieved_at | 2026-11-28T15:06:28+00:00 |
| sha256 | `56a8a5b213763ae8fe63951aa4e2cfeb069311d6b32b8367991c22f6aab0f64c` |
| Size | 1388261 bytes |
| Label | REAL_RECORDED |

The file is RINEX 3.05 mixed broadcast navigation, gzip-compressed. Only Galileo records are used; GPS, BDS, QZSS, IRNSS, GLONASS and SBAS records are skipped by the parser.

## 2. How it is used

- **Cached only.** The app never downloads anything at runtime. `scripts/fetch_galileo.py` is a manual, one-off tool that wrote the cached file and its provenance record.
- **Verified on every read.** `space/galileo_cache.py::read_cached_nav` recomputes the SHA-256 of the file and compares it with `provenance.json` on each call. A mismatch is a failure.
- **Fail-safe.** A missing or unreadable file, a bad provenance record, a sha mismatch, or a gzip error yields `TimingStatus.UNKNOWN` with a reason. The parser never raises: malformed records are counted as errors and skipped. Bad data never produces a fabricated value.
- **Effect on gateways.** If timing is UNKNOWN, the gateways that depend on it become DEGRADED with reason `TIMING_UNKNOWN`.

## 3. Health decoding

Each Galileo record carries two fields that matter: BO5 field 1 (data sources) and BO6 (SISA in field 0, SV health in field 1).

Data sources: bit0 = I/NAV E1-B, bit1 = F/NAV E5a, bit2 = I/NAV E5b.

SV health bits:

| Bit(s) | Meaning |
|---|---|
| 0 | E1-B data validity status (DVS) |
| 1-2 | E1-B health status (HS) |
| 3 | E5a DVS |
| 4-5 | E5a HS |
| 6 | E5b DVS |
| 7-8 | E5b HS |

Usability rule (`sv_usable`):

| Condition | Rule |
|---|---|
| SISA | 255 (NAPA) means unusable |
| I/NAV record | E1-B and E5b must both have HS = 0 and DVS = 0 |
| F/NAV record | E5a must have HS = 0 and DVS = 0 |
| Record choice | Latest I/NAV record with time of clock <= evaluation time; F/NAV only if no I/NAV record exists |
| Age | Record older than 4 h at evaluation time is unusable |

Decoding example: health 130 = binary 1000 0010, so E1-B HS = 1 and E5b HS = 1 (bits 1 and 7). Both signals are unhealthy, so the SV is unusable.

## 4. Results on the real file at 2026-11-27T12:00 (GST)

- 30 Galileo SVs in the file, 27 usable.
- Unusable: E09, E14, E18 (out of service, health 130: E1B HS=1, E5b HS=1).
- Visible usable above 10 degrees elevation:
  - TS-BUC (8): E02 E03 E05 E08 E12 E16 E25 E32
  - TS-LUX (6): E02 E03 E08 E16 E25 E32
- Both sites are VERIFIED at threshold 4 in real mode.

The evaluation time is taken on the RINEX (GST) scale and tagged as UTC by the parser. No leap-second offset is applied (at most 18 s, about 0.1 degree of elevation).

## 5. Effect on decisions

- Gateways GW-FRA and GW-BTZ both use timing site TS-LUX (failure domain FD-TIMING-SITE-LUX). The Government client's three apparently redundant routes therefore share one timing dependency. The risk engine classifies this as a **FALSE_REDUNDANCY**, not true redundancy.
- Real data: both sites VERIFIED at threshold 4. TS-LUX is DEGRADED at threshold 7 (only 6 visible usable SVs).
- **SIMULATED what-if S5** (label SIMULATED, TS-LUX marked unverified): only 2 eligible routes remain, 30 Mbps. This scenario is a what-if, not a measurement.

## 6. Limitations

- Health flags are constellation-wide. Differences between timing sites come only from satellite geometry (elevation masks), not from per-site health data.
- The evaluation is at the file epoch (2026-11-27T12:00), not "now".
- GST vs UTC is ignored (at most 18 s, about 0.1 degree of elevation).
- No OSNMA authentication yet. Navigation message authentication is on the roadmap, so the health data is not authenticated.
- The FRA to Betzdorf PTP timing distribution is a fictional demo assumption. GW-FRA is not really disciplined by a Betzdorf receiver.
- This is not a certified timing service. Do not use it for operational timing.

## How to reproduce

```
python scripts/fetch_galileo.py 2026 331    # one-off download; writes data/galileo/ and provenance.json
python -m pytest -q tests/space             # parser, health, cache, geometry and timing tests
```

The first command needs network access and is not run by the app or the tests. The second uses only the cached file.
