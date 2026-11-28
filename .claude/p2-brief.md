# P2 brief — Graph & EU Space (read fully before your task card)
Stack: Python 3.11+ (local 3.13), pydantic v2 (frozen models), networkx 3.x, numpy, pytest, pyright. No new deps.
Run from repo root. Tests: `python -m pytest -q -x <test file>`. Types: `pyright <files you touched>` BEFORE pytest.

## Ownership
- P2 (you may edit ONLY files named in your card): `graph/`, `space/`, `data/topology_demo.json`, `data/galileo/`,
  `fixtures/`, `scripts/export_fixtures.py`, `scripts/fetch_galileo.py`, `tests/graph/`, `tests/space/`, `tests/data/`.
- Teammates (READ-ONLY, never edit): `security/` (P5 QKD, P4 PQC), `backend/`, `scripts/qkd_*`, `tests/security/`,
  `docs/` except `docs/galileo_provenance.md`, `requirements.txt`, `README.md`.
- Contracts owned by lead (read, don't edit): `graph/constants.py`, `graph/_stub_models.py`, `graph/models.py`, `graph/views.py`.

## Rules
- Import wire models ONLY via `from graph.models import ...`; enums from `graph.constants`; my types from `graph.views`.
- Pure functions: no I/O, no clock, no randomness, never mutate inputs; return new objects (`model_copy(update=...)`).
  I/O only in `graph/loader.py`, `space/galileo_cache.py`, `scripts/`.
- Deterministic output: sort by id. Route id = `R:{gateway_id}:{satellite_id}:{terminal_id}`.
- Never fabricate data. Galileo parse/cache problems -> `TimingStatus.UNKNOWN` + reason. Every Galileo output carries
  `DataLabel.REAL_RECORDED` or `SIMULATED`.
- Test file names must be globally unique (no `__init__.py` in tests): `tests/graph/test_graph_*.py`, `tests/space/test_galileo_*.py`.
- Do not commit, push, create branches or spawn agents. Do not browse the web.
- Golden values: `.claude/p2-golden.md`. If golden and code disagree, STOP and report — never edit golden or tests you don't own.

## Signatures (P = pure)
```
graph/loader.py      load_topology(path: Path) -> Topology                          # I/O
graph/builder.py     validate_topology(t: Topology) -> list[DataIssue]              # P
                     build_graph(t: Topology) -> nx.DiGraph                         # P  node attrs: kind, capacity_mbps, failure_domains
                     node_domains(t: Topology, node_id: str) -> frozenset[str]      # P  declared FDs | {"NODE:<id>"}
graph/incidents.py   initial_state(t: Topology) -> NetworkState                     # P  version = t.version, all UP
                     apply_incident(s: NetworkState, i: Incident) -> NetworkState    # P  version+1, event appended
                     apply_timing_assessment(s, a: Sequence[TimingAssessment]) -> NetworkState  # P
graph/routes.py      route_id(gw: str, sat: str, term: str) -> str                  # P
                     enumerate_routes(s: NetworkState) -> list[Route]               # P  all 13 incl. down ones, sorted
                     evaluate_routes(s, available_key_sources: frozenset[KeySource],
                                     exclude_degraded: bool = True) -> RouteEvaluation  # P
                     capacity_summary(s, exclude_degraded: bool = True) -> CapacitySummary  # P (nx.maximum_flow)
graph/dependencies.py min_hitting_sets(sets: Sequence[frozenset[str]], max_k: int = 3) -> tuple[int, list[frozenset[str]]]  # P
                     find_risks(s: NetworkState) -> list[Finding]                   # P  client-level, sorted by client_id
graph/export.py      to_cytoscape(s, ev: RouteEvaluation, findings: Sequence[Finding]) -> dict  # P
                     to_eligible_payload(scenarios: Mapping[str, tuple[NetworkState, RouteEvaluation]]) -> dict  # P
space/galileo.py     parse_galileo_nav(text: str) -> NavParseResult; decode_health(raw: int) -> SignalHealth;
                     sv_usable(r) -> tuple[bool, str]; assess_constellation(recs, at: datetime) -> ConstellationHealth;
                     what_if(h, unhealthy: set[str]) -> ConstellationHealth;
                     assess_timing_sites(sites, h, prov: Provenance, min_usable: int = 4) -> list[TimingAssessment]  # all P
space/galileo_cache.py read_cached_nav(dir: Path) -> CachedNav                       # I/O
```
Semantics: route domains = node_domains of gw, sat, terminal (client excluded). Route status: any node DOWN or declared
domain lost -> DOWN; gateway QUARANTINED -> EXCLUDED; gateway DEGRADED -> DEGRADED. Rejection reasons are a list sorted
by `REASON_PRECEDENCE`; key policy reasons are added even when the route is also down. Key eligibility: gateway ∩ terminal
supported ∩ client allowed (empty -> NO_SHARED_KEY_SOURCE) ∩ available (empty -> KEY_SOURCE_UNAVAILABLE).
Risk classification per client: 0 routes NO_ROUTE; 1 SINGLE_ROUTE; a single NODE:* cuts all -> SPOF; else a single
declared domain cuts all -> FALSE_REDUNDANCY. Risks are topological (ignore keys); routes DOWN/EXCLUDED don't count.

## Report (reply ≤150 words, no diffs)
`Files touched · pytest: N passed / M failed (which) · pyright: errors · Open issues / questions for lead`
