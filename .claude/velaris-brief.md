# VELARIS team brief (read fully before your task card)
Repo root = cwd (`fmi-space-project`), branch `brand/velaris-logo`. Product name is written **VELARIS** (all caps)
in visible text; technical ids stay `velaris` / `VELARIS_*`. Old names (OrbitalShield, C3-ORBIT) must not appear
except in `reports/evidence/` (recorded runs, never edited) and the ORBITALSHIELD_* env fallback in main.py,
orchestration/response_brief.py, docker-compose.yml, .gitignore, p7-dashboard/src/lib/storageMigration.js.

## Stack
- Backend: Python 3.12+ (local 3.13), FastAPI, pydantic v2, NetworkX, OR-Tools. Run from repo root.
  Tests: `python -m pytest -q -p no:cacheprovider <paths>`. Types: `pyright <files>`.
  On this PC native liboqs is missing: ~16 PQC tests fail locally with PQCUnavailableError / BenchmarkUnavailable /
  409 "Observed checks did not all pass". That is EXPECTED; the full suite runs in Docker
  (`docker build --target p1-tests -t velaris-tests . && docker run --rm --network none velaris-tests`).
- Frontend: `p7-dashboard/` (React + Vite, Tailwind). `npm ci`, `npm test` (node --test), `npm run build`.
- A live app is running for the user: backend container on 127.0.0.1:8000, Vite on 127.0.0.1:5173.
  NEVER stop, restart or rebuild it and never bind those ports. Use 18000+/18173+ for your own servers.

## Rules
- Edit ONLY files named in your card. QA/audit cards are READ-ONLY: report problems, never fix them.
- Do not commit, push, branch, or spawn agents. No web browsing. No attribution lines anywhere.
- Never invent data or results; if something cannot be checked, say so.

## Report (final reply ≤150 words, no diffs)
`Files touched · tests: N passed / M failed (which, why) · pyright/build: result · Open issues (file:line, severity)`
