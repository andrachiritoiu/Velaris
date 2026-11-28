# P3 Recovery optimizer

Decides, after an incident, which clients get restored, on which route, and with which key source,
without exceeding satellite and gateway capacity and without breaking any client's key policy.

## Install and run

```bash
pip install -r requirements.p1.txt -r requirements.p3.txt
python -m optimizer.benchmark                  # baseline vs optimizer table
python -m optimizer.benchmark --json out.json  # full report for P7 / P8
pytest tests/optimizer
```

## Wiring into the backend (P1)

`POST /api/recovery/optimize` already exists in P1; it calls `Integrations.optimize`. Plug P3 in with:

```python
from optimizer.integration import make_optimize
Integrations(optimize=make_optimize(key_status=<P5 key status callable>), ...)
```

`key_status` is optional. When given, live QKD availability from P5 overrides the topology's
`key_providers`, so draining QKD keys changes the plan without a second incident (P1 allows only one
incident per run).

## Model

- **Hard rules:** at most one route per client; satellite and gateway capacity; route capacity;
  routes through a lost satellite, quarantined gateway or down failure domain are excluded;
  a key source is used only if the client's policy allows it and it is available at that gateway.
- **Objective, phase 1:** maximize restored priority. Default `strict` mode: one priority-5 client
  outranks any number of lower-priority clients. `weighted` mode maximizes the plain sum.
- **Objective, phase 2:** with phase 1 fixed, prefer keeping clients on their previous route, then each
  client's preferred key source, then a deterministic tie-break. Same input gives the same plan.
- **Fallback:** if CP-SAT fails, the greedy plan is returned with status `SOLVER_FALLBACK`.
- **Explanations:** every unused route gets a reason in `rejected_routes` (e.g. `SATELLITE_LOST`,
  `NO_ALLOWED_KEY_SOURCE`, `CAPACITY_TAKEN_BY_HIGHER_PRIORITY`, `NOT_SELECTED`).

## Demo result (SAT-A lost, QKD exhausted; demand 110 Mbps, 75 Mbps left)

| Strategy | Clients restored | Priority | Mbps | Policy violations |
|---|---|---|---|---|
| Optimizer | EMS, GOV, CI | 12 | 75 | 0 |
| Greedy (by hand) | EMS | 5 | 30 | 0 |
| Naive failover | EMS, MIL (on PQC) | 10 | 50 | 1 |

Military Command is not restored because its policy is QKD-only and QKD is down; Commercial
Services is not restored because its only satellite (SAT-A) is lost.

## Assumptions and limitations

- P1's contract does not link gateways to key providers; QKD provider `QKD-<gateway_id>` is assumed
  to serve that gateway (falls back to the single QKD provider if there is only one).
- Key budgets are availability only (P1's `KeyProvider` has no counts). PQC is treated as unlimited.
- `Route` has no cost or setup time, so cost and RTO penalties are not modelled yet.
- Static capacities, no orbital/time dimension. Plans are recommendations until P6 validates them.
