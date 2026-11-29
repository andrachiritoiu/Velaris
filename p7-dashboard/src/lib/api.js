// Thin client for the P1 FastAPI backend (see api/openapi.json in the repo root).
// Requests go through the Vite proxy, so paths are relative.

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message)
    this.status = status
    this.code = code
  }
}

async function request(method, path, body, signal) {
  let response
  try {
    response = await fetch(path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal,
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, 'offline', 'Backend unreachable')
  }
  const text = await response.text()
  let data = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    // Non-JSON body (e.g. proxy error page) falls through to the generic error below.
  }
  if (!response.ok) {
    const error = data?.error
    if (response.status >= 500 && !error) throw new ApiError(0, 'offline', 'Backend unreachable')
    throw new ApiError(response.status, error?.code || 'http_error', error?.message || `HTTP ${response.status}`)
  }
  return data
}

const ref = (run) => ({ run_id: run.run_id, topology_version: run.topology_version })

export const api = {
  health: () => request('GET', '/health'),
  labDemo: (incidentType, signal) => {
    const query = incidentType ? `?${new URLSearchParams({ incident_type: incidentType })}` : ''
    return request('POST', `/api/lab/demo${query}`, undefined, signal)
  },
  importTopology: (topology) => request('POST', '/api/topology/import', { topology }),
  topology: (version) => request('GET', `/api/topology?topology_version=${encodeURIComponent(version)}`),
  run: (runId) => request('GET', `/api/runs/${encodeURIComponent(runId)}`),
  risks: (version) => request('GET', `/api/topology/risks${version ? `?topology_version=${encodeURIComponent(version)}` : ''}`),
  qkdStatus: (signal) => request('GET', '/api/keys/qkd/status', undefined, signal),
  qkdMetrics: (signal) => request('GET', '/api/keys/qkd/metrics?history=50', undefined, signal),
  qkdAudit: (signal) => request('GET', '/api/keys/qkd/audit?limit=100', undefined, signal),
  keyStatus: (runId) => request('GET', `/api/keys/status${runId ? `?run_id=${encodeURIComponent(runId)}` : ''}`),
  securityReport: (runId) => request('GET', `/api/simulations/${encodeURIComponent(runId)}/security-report`),
  spaceGalileo: (signal) => request('GET', '/api/space/galileo', undefined, signal),
  spaceCopernicus: (refresh = false, signal) =>
    request('GET', `/api/space/copernicus${refresh ? '?refresh=true' : ''}`, undefined, signal),
  cryptoBenchmarks: (limit = 20) => request('GET', `/api/security/benchmarks?limit=${encodeURIComponent(limit)}`),
  cryptoBenchmark: (benchmarkId) => request('GET', `/api/security/benchmarks/${encodeURIComponent(benchmarkId)}`),
  runCryptoBenchmark: (config) => request('POST', '/api/security/benchmarks', config),
  scan: (run) => request('POST', '/api/security/scan', ref(run)),
  protect: (run) => request('POST', '/api/security/protect', ref(run)),
  retest: (run) => request('POST', '/api/security/retest', ref(run)),
  incident: (run, type, targetId) => request('POST', '/api/incidents', { ...ref(run), type, target_id: targetId }),
  optimize: (run) => request('POST', '/api/recovery/optimize', ref(run)),
  execute: (run, plan) => request('POST', '/api/recovery/execute', { ...ref(run), plan_id: plan.plan_id, plan_version: plan.version }),
  validate: (run) => request('POST', '/api/recovery/validate', ref(run)),
  results: (runId) => request('GET', `/api/results?run_id=${encodeURIComponent(runId)}`),
  reports: (runId) => request('GET', `/api/reports?run_id=${encodeURIComponent(runId)}`),
  report: (run) => request('POST', '/api/reports/generate', ref(run)),
  evidence: (runId, reference) => request('GET', `/api/runs/${encodeURIComponent(runId)}/evidence/${encodeURIComponent(reference)}`),
  responseBrief: (runId, signal) => request('POST', `/api/runs/${encodeURIComponent(runId)}/response-brief?use_model=true`, undefined, signal),
}

// Workflow order enforced by the backend (orchestration/workflow.py STAGES).
// Each entry: the stage the run must be in -> the step that advances it.
export const NEXT_STEP = {
  imported: { id: 'scan', label: 'Scan', pillar: 'Detect' },
  detected: { id: 'protect', label: 'Protect', pillar: 'Protect' },
  protected: { id: 'retest', label: 'Retest', pillar: 'Protect' },
  retested: { id: 'incident', label: 'Inject incident', pillar: 'Incident' },
  incident: { id: 'optimize', label: 'Optimize recovery', pillar: 'Recover' },
  planned: { id: 'execute', label: 'Execute plan', pillar: 'Recover' },
  recovered: { id: 'validate', label: 'Validate', pillar: 'Validate' },
  validated: { id: 'report', label: 'Generate report', pillar: 'Report' },
}
