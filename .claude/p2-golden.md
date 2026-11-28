# P2 golden spec — demo topology + expected results (source of truth for tests)

## Topology (`data/topology_demo.json`, version 1). JSON uses model field names; Link uses "from"/"to".
Satellites (no declared failure_domains): SAT-A 60 GEO slot 19.2 · SAT-B 45 GEO 28.2 · SAT-C 30 GEO 23.5
Gateways (all supported_key_sources [QKD, PQC]):
- GW-BUC 40 Mbps, lat 44.43 lon 26.10, timing TS-BUC, FDs [FD-POWER-RO, FD-TIMING-SITE-BUC], qkd_link_id QKD-GW-BUC
- GW-FRA 80 Mbps, lat 50.11 lon 8.68,  timing TS-LUX, FDs [FD-POWER-DE, FD-TIMING-SITE-LUX], qkd_link_id QKD-GW-FRA
- GW-BTZ 60 Mbps, lat 49.69 lon 6.33,  timing TS-LUX, FDs [FD-POWER-LU, FD-TIMING-SITE-LUX], qkd_link_id QKD-GW-BTZ
Timing sites: TS-BUC (44.43, 26.10, failure_domain FD-TIMING-SITE-BUC) · TS-LUX (49.69, 6.33, FD-TIMING-SITE-LUX)
  (fictional: GW-FRA is disciplined over PTP by the Galileo receiver at Betzdorf)
Failure domains: FD-POWER-RO/DE/LU kind power · FD-TIMING-SITE-BUC/LUX kind timing
Clients (rto_seconds 300 all; encryption_required/authentication_required true):
| id | name | Mbps | prio | allowed_key_sources | terminals (satellite) |
| CL-MIL | Military Command | 20 | 5 | [QKD] | T-MIL-1 (SAT-A), T-MIL-2 (SAT-C) |
| CL-GOV | Government | 25 | 4 | [QKD, PQC] | T-GOV-1 (SAT-A), T-GOV-2 (SAT-B) |
| CL-EMS | Emergency Services | 30 | 5 | [QKD, PQC] | T-EMS-1 (SAT-C), T-EMS-2 (SAT-B) |
| CL-CI | Critical Infrastructure | 20 | 3 | [PQC, QKD] | T-CI-1 (SAT-B) |
| CL-COM | Commercial Services | 15 | 1 | [PQC, QKD] | T-COM-1 (SAT-A) |
Terminals: no declared FDs, supported_key_sources [QKD, PQC].
Links (id `L:{from}:{to}`): FEEDER GW-FRA→SAT-A, GW-FRA→SAT-B, GW-BTZ→SAT-B, GW-BTZ→SAT-C, GW-BUC→SAT-C (encryption
NONE; all others CLASSICAL); USER_BEAM sat→terminal per table (8); ACCESS terminal→client (8).
Totals: demand 110, Σsat 135, Σgw 180; 19 nodes, 21 links.

## Routes (13). Short form gw-sat-term; full id e.g. R:GW-FRA:SAT-A:T-MIL-1. capacity = min(sat, gw).
MIL: FRA-A-MIL1(60) · BUC-C-MIL2(30, NONE) · BTZ-C-MIL2(30)
GOV: FRA-A-GOV1(60) · FRA-B-GOV2(45) · BTZ-B-GOV2(45)
EMS: BUC-C-EMS1(30, NONE) · BTZ-C-EMS1(30) · FRA-B-EMS2(45) · BTZ-B-EMS2(45)
CI:  FRA-B-CI1(45) · BTZ-B-CI1(45)
COM: FRA-A-COM1(60)
security_status: UNPROTECTED for the 2 NONE routes, CLASSICAL otherwise. key_source None.

## Scenarios (incidents applied in order to initial_state; version = 1 + number of incidents)
- S0 baseline, available {QKD, PQC}
- S1 SATELLITE_LOSS SAT-A
- S2 GATEWAY_COMPROMISED GW-BUC
- S3 no incident, available {PQC}
- S4 S1 + S2, available {PQC}
- S5 TIMING_DEGRADED TS-LUX (label SIMULATED), available {QKD, PQC}, exclude_degraded=True

| | eligible | rejected (primary reason) | Σsat/Σgw/maxflow | clients w/o eligible |
| S0 | 13 | – | 135/180/135 | – |
| S1 | 10 | FRA-A-MIL1, FRA-A-GOV1, FRA-A-COM1 (NODE_DOWN SAT-A) | 75/180/75 | COM |
| S2 | 11 | BUC-C-MIL2, BUC-C-EMS1 (NODE_QUARANTINED GW-BUC) | 135/140/135 | – |
| S3 | 10 | 3 MIL routes (KEY_SOURCE_UNAVAILABLE) | 135/180/135 | MIL |
| S4 | 7 | 3 NODE_DOWN + 2 NODE_QUARANTINED + BTZ-C-MIL2 (KEY_SOURCE_UNAVAILABLE) | 75/140/75 | MIL, COM |
| S5 | 2 (BUC-C-MIL2, BUC-C-EMS1) | 11 (TIMING_UNVERIFIED TS-LUX) | 30/40/30 | GOV, CI, COM |
S4 detail: FRA-A-MIL1 reasons [NODE_DOWN SAT-A, KEY_SOURCE_UNAVAILABLE]; BUC-C-MIL2 [NODE_QUARANTINED GW-BUC,
KEY_SOURCE_UNAVAILABLE]. S4 eligible: FRA-B-GOV2, BTZ-B-GOV2, BTZ-C-EMS1, FRA-B-EMS2, BTZ-B-EMS2, FRA-B-CI1, BTZ-B-CI1.
S5 with exclude_degraded=False: 13 eligible, 11 with status DEGRADED; maxflow 135.
Σsat counts satellites UP that have at least one usable feeder gateway (S5: only SAT-C via GW-BUC = 30); Σgw counts gateways UP (DEGRADED excluded when exclude_degraded). maxflow never < Σsat in
S0–S4 (gateways never silently cap). Order of S1/S2 incidents does not change the evaluation (commutative).
Feasibility (test oracle, brute force, ≤1 route per client, sat+gw capacities): S0 all 5 clients fit (110);
S4 best set {EMS, GOV, CI} = 75 Mbps, EMS only via BTZ-C-EMS1, GOV and CI not both via GW-BTZ.

## Risks (find_risks; cut_domains = all minimal cuts, each a sorted tuple, list sorted)
S0: CL-GOV FALSE_REDUNDANCY eff 1, apparent 3, cuts [(FD-TIMING-SITE-LUX)]
    CL-CI SPOF eff 1, apparent 2, cuts [(FD-TIMING-SITE-LUX), (NODE:SAT-B), (NODE:T-CI-1)]
    CL-COM SINGLE_ROUTE apparent 1; CL-MIL, CL-EMS no finding (eff 2)
S1: MIL SPOF (cuts incl NODE:SAT-C, NODE:T-MIL-2) · GOV SPOF (NODE:SAT-B, NODE:T-GOV-2, FD-TIMING-SITE-LUX) · CI SPOF ·
    COM NO_ROUTE · EMS none
S2: MIL FALSE_REDUNDANCY (FD-TIMING-SITE-LUX) · EMS FALSE_REDUNDANCY (FD-TIMING-SITE-LUX) · GOV FALSE_REDUNDANCY · CI SPOF ·
    COM SINGLE_ROUTE
S3: identical to S0 (keys ignored)
S4: GOV SPOF · EMS FALSE_REDUNDANCY · CI SPOF · MIL SINGLE_ROUTE (BTZ-C-MIL2) · COM NO_ROUTE
Severity: NO_ROUTE CRITICAL; SINGLE_ROUTE, SPOF, FALSE_REDUNDANCY HIGH; DATA_GAP MEDIUM.
DATA_GAP: a gateway with empty failure_domains (or dangling refs) on a client's routes -> that client gets DATA_GAP
instead of a classification. Satellites/terminals may have no declared FDs.

## Galileo (hand-checked by lead from the real file)
Cached file: data/galileo/BRDC00WRD_S_20263310000_01D_MN.rnx.gz (RINEX 3.05 mixed, gzip; provenance.json holds
URL, sha256, retrieved_at, label REAL_RECORDED). Galileo record = 8 lines: SV/epoch/clock line + 7 orbit lines, fields
19 chars wide starting at col 4 (col 23 for 2nd value of the first line). BO5 field 1 = data sources (bit0 I/NAV E1-B,
bit1 F/NAV E5a, bit2 I/NAV E5b); BO6 field 0 = SISA (m; 255 = NAPA -> unusable), field 1 = SV health:
bit0 E1B DVS, bits1-2 E1B HS, bit3 E5a DVS, bits4-5 E5a HS, bit6 E5b DVS, bits7-8 E5b HS.
Usable = SISA != 255 and HS=0 and DVS=0 on the signals of the record's source (I/NAV: E1B+E5b; F/NAV: E5a) and
record age <= 4 h at the evaluation time. Per SV use the latest I/NAV record with toc <= at (F/NAV only if no I/NAV).
Other constellations (G, R, C, J, S, I lines) are skipped (GPS/BDS/QZSS/IRNSS records 8 lines, GLONASS/SBAS 4).
tests/data/rinex_snippet.rnx: G06 (skip) · E11 I/NAV ds 517 health 0 SISA 3.12 -> usable ·
  E09 I/NAV ds 517 health 130 -> E1B HS=1, E5b HS=1 -> unusable · E18 F/NAV ds 258 health 24 -> E5a DVS=1, HS=1 -> unusable.
tests/data/rinex_snippet_corrupt.rnx: E11 ok + E09 with garbage health field -> 1 record, 1 error (no crash).
Real file at 2026-11-27T12:00:00Z: 30 Galileo SVs, 27 usable, unusable E09, E14, E18 (health 130). TimingStatus
VERIFIED for both sites (27 >= 4) in real mode; what_if marking all but 3 usable unusable -> DEGRADED.
Missing file or sha mismatch -> UNKNOWN; UNKNOWN timing -> gateways DEGRADED with reason TIMING_UNKNOWN.
