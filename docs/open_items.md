# P8 Open Items

Status against `master` `65599ef`.

## Ask the team now
| # | Item | Who |
|---|---|---|
| 1 | Connect lab, graph and key adapters to the API; today every lab step returns 503 | P1, P2, P5, P6 |
| 2 | Who writes the `report(context)` adapter (listed as P8's boundary; it is code) | P1, P8 |
| 3 | Is the optimizer coming? If not by feature freeze, the pitch keeps it as "planned" | P3 |
| 4 | Baseline definition, fixed before results | P3 |
| 5 | One shared demo topology across lab, API and dashboard | P1, P6, P7 |
| 6 | Dashboard: connect to data, or label it as sample data on screen | P7 |
| 7 | Pre-emption when QKD returns and capacity is full | P3, P5 |
| 8 | Review the SOC playbook | P5, P6 |

## P8 still to do
- [ ] Customer interviews (count and findings for the Q&A)
- [ ] Rerun tests on the final commit; refresh `reports/evidence/` and every "600" and commit reference
- [ ] Record the backup demo
- [ ] Judging criteria and pitch length from the local organiser
- [ ] Publish the TAIKAI entry with location tag and challenge category

## Before submitting
- [ ] Search `[NOT YET MEASURED]`, `[NYM]`, `[TO CONFIRM]` in `pitch/` and `reports/`; fill or cut what is shown
- [ ] `python -m pytest tests/acceptance` passes
- [ ] Every number traces to evidence, a source, or is labelled an assumption
- [ ] Five disclaimers present
- [ ] Check [S] and [U] claims used on slides
