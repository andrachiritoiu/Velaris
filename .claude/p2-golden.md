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
Σsat counts satellites UP; Σgw counts gateways UP (DEGRADED excluded when exclude_degraded). maxflow never < Σsat in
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
