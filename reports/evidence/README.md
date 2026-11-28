# Evidence records

Independent P8 re-run in an isolated Linux sandbox (not a team machine), 28 Nov 2026.

| Item | Value |
|---|---|
| Code | `master` commit `65599ef14d2eb12b776671ba9d04ce469172a834` |
| Runtime | Python 3.13.18, liboqs 0.16.0, liboqs-python 0.16.0.2, cryptography 50.0.2 |
| Extra dependency needed | `networkx` (imported by `graph/`; added to `requirements.txt` later, in `8f69856`) |
| QKD | Emulated |

| File | Produced by | SHA-256 |
|---|---|---|
| `junit-master-65599ef.xml` | `PYTHONPATH=.:backend python -m pytest --junitxml=...` (600 passed, 0 failed; host name removed) | `6799d4852f37585d648feb898ebac6dbcdec3cbc35aba54fbbb78ea0fd4faa0d` |
| `lab-demo-p4.json` | `python -m lab.demo --p4 --summary --output ...` | `a3c7cbdc814afbfeaccd36b53a7da30f787806dd87ba935faec1d702af3f714f` |
| `lab-demo-p4.txt` | Terminal summary of the same run | `d7f939649341d3f232b30282d8ce8c2683d4a1c2b5355329e5c8321c97534d20` |
| `qkd-demo.txt` | `python scripts/qkd_demo.py` | `3cb5ee6297598cf754237ce9aea9ec30f0ae1c5db65da6662e858163e142d3ee` |
| `graph-scenarios.json` | `python reports/evidence/collect_graph.py` | `e3afabc5c7a7e57c059d088e328f1a766361f7628e27d46961a352229d95bb16` |
| `api-smoke.txt` | FastAPI test client: import `data/topology_demo.p1.json`, then call endpoints | `b986f9d3c7020d75d88605fa07d4df7de2dbc24e1e3b587e5dc30ca2168206ce` |

Run IDs, session IDs and timings change on every run. The 600 tests exclude the P8 tests added afterwards.

**Scope:** these records show behaviour of separate modules in a synthetic lab. They do not show an end-to-end run through the API or dashboard, and are not a certification.
