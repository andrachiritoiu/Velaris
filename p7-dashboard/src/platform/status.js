// Shared operational status model. Everything here is derived from the run's
// actual data (scan findings, retest/recovery observations, incidents, plans)
// or from the tracked operation jobs. Nothing is fabricated.
import { brokenNode, clientName, keyLabel } from '../console/mission.js'

export const STATUS = {
  not_assessed: { label: 'Not assessed', tone: 'neutral', detail: 'No assessment has run for this connection' },
  assessment_running: { label: 'Assessment running', tone: 'info', detail: 'The security checks are executing' },
  assessed: { label: 'Assessed', tone: 'info', detail: 'Assessed; no readable traffic was found' },
  vulnerable: { label: 'Vulnerable', tone: 'critical', detail: 'Readable test traffic was observed' },
  warning: { label: 'Warning', tone: 'warning', detail: 'A resilience warning needs attention' },
  remediation_running: { label: 'Remediation running', tone: 'info', detail: 'Protection is being applied' },
  validation_pending: { label: 'Validation pending', tone: 'warning', detail: 'Protection is applied but not yet verified' },
  recovering: { label: 'Recovery running', tone: 'info', detail: 'An alternative route is being established' },
  secured: { label: 'Secured', tone: 'success', detail: 'Protected delivery was verified' },
  degraded: { label: 'Degraded', tone: 'warning', detail: 'The connection is not operating at its verified state' },
  unavailable: { label: 'Unavailable', tone: 'critical', detail: 'The connection cannot currently carry traffic' },
}

export const TONE = {
  neutral: 'border-space-line text-space-dim bg-space-panel',
  info: 'border-space-sky/50 text-space-sky bg-space-sky/10',
  critical: 'border-space-coral/60 text-space-coral bg-space-coral/10',
  warning: 'border-space-gold/60 text-space-gold bg-space-gold/10',
  success: 'border-space-teal/60 text-space-teal bg-space-teal/10',
}

export const TONE_DOT = {
  neutral: '#9A90AD',
  info: '#A59CFF',
  critical: '#FF653F',
  warning: '#FF9C6E',
  success: '#FFC85C',
}

export const STATUS_LEGEND = [
  ['neutral', 'Not assessed / unknown'],
  ['info', 'Selected / assessment running'],
  ['warning', 'Warning / validation pending'],
  ['critical', 'Vulnerable / unavailable'],
  ['success', 'Verified secure'],
]

const RANK = {
  unavailable: 8, vulnerable: 7, degraded: 6, warning: 5, validation_pending: 4,
  assessment_running: 3, remediation_running: 3, recovering: 3, not_assessed: 2, assessed: 1, secured: 0,
}

export const statusMeta = (code, detail) => ({ code, ...(STATUS[code] || STATUS.not_assessed), detail: detail || (STATUS[code] || STATUS.not_assessed).detail })

export function routeFindings(session, routeId) {
  return (session?.findings || []).filter((finding) => finding.route_id === routeId)
}

export function routeRisks(session, route) {
  if (!route) return []
  return (session?.risks || []).filter((risk) =>
    risk.client_id === route.client_id || (risk.route_ids || []).includes(route.id))
}

export function routeRetest(session, routeId) {
  return [...(session?.results || [])].reverse().find((result) => result.test_name === `retest:${routeId}`)
}

export function routeRecovery(session, routeId) {
  return [...(session?.results || [])].reverse().find((result) => result.test_name === `recovery:${routeId}`)
}

export function routeAllocation(session, routeId) {
  return (session?.plan?.allocations || []).find((allocation) => allocation.route_id === routeId)
}

export function observedKey(result) {
  return result?.observation?.key_source || null
}

export function connectionStatus(session, route, job) {
  if (!session || !route) return statusMeta('not_assessed')
  const { run, incident, plan } = session
  if (job?.status === 'running' && job.connectionId === route.id) {
    if (job.type === 'assessment') return statusMeta('assessment_running', 'Assessment is executing')
    if (job.type === 'protection') return statusMeta('remediation_running', 'Applying protection and re-testing traffic')
    if (job.type === 'recovery') return statusMeta('recovering', 'Planning or executing the recovery')
    if (job.type === 'validation') return statusMeta('validation_pending', 'Validating recovered delivery')
  }
  const broken = brokenNode(incident)
  const usesBroken = broken && ((broken.kind === 'satellite' && route.satellite_id === broken.id) ||
    (broken.kind === 'gateway' && route.gateway_id === broken.id))
  const retest = routeRetest(session, route.id)
  const recovery = routeRecovery(session, route.id)
  const scanFinding = routeFindings(session, route.id)[0]
  const finding = routeFindings(session, route.id).find((item) => item.observed_encryption === 'plaintext' || item.finding === 'plaintext')
  const risks = routeRisks(session, route)
  const allocation = routeAllocation(session, route.id)

  if (route.status !== 'available') return statusMeta('unavailable', `Route status is ${route.status}`)
  if (usesBroken) {
    if (allocation) {
      if (recovery?.verdict === 'pass') return statusMeta('secured', 'Restored on an alternative route and validated')
      return statusMeta('degraded', 'Moved to an alternative route; validation pending')
    }
    return statusMeta('unavailable', `Affected by ${broken.kind} ${broken.id}`)
  }
  if (retest?.verdict === 'pass' && observedKey(retest)) {
    const residual = risks.length
    return statusMeta('secured', `Verified ${cipherLabel(retest.observation?.data_cipher)} · ${keyLabel(observedKey(retest))}${residual ? ` · ${residual} resilience warning${residual === 1 ? '' : 's'}` : ''}`)
  }
  if (recovery && recovery.verdict === 'pass') return statusMeta('secured', 'Recovery delivery validated')
  if (run.stage === 'imported') return statusMeta('not_assessed', 'Declared configuration only; nothing has been verified in this run')
  if (finding) return statusMeta('vulnerable', 'Readable test traffic was observed on this connection')
  if (retest && retest.verdict !== 'pass') return statusMeta('degraded', 'The retest did not verify protected delivery')
  if (risks.length) return statusMeta('warning', `${risks.length} resilience warning${risks.length === 1 ? '' : 's'} for this client`)
  if (allocation && run.stage === 'planned') return statusMeta('validation_pending', 'Recovery is planned but not executed')
  if (recovery && recovery.verdict !== 'pass') return statusMeta('degraded', 'Recovery delivery was not validated')
  if (retest?.verdict === 'pass') return statusMeta('assessed', 'Retest passed but no key source was reported')
  if (scanFinding) return statusMeta('assessed', `Scan observed ${cipherLabel(scanFinding.observed_encryption)}; no verified retest`)
  return statusMeta('not_assessed', 'No route-level evidence was recorded in this run (standby or not covered by the lab probe)')
}

export function deviceStatus(session, kind, id, job) {
  if (!session?.topology) return statusMeta('not_assessed')
  const routes = session.topology.routes.filter((route) => route[`${kind}_id`] === id)
  if (!routes.length) return { ...statusMeta('not_assessed', 'No connections through this device'), routes: 0 }
  const statuses = routes.map((route) => connectionStatus(session, route, job))
  const worst = statuses.reduce((acc, item) => ((RANK[item.code] ?? 0) > (RANK[acc.code] ?? 0) ? item : acc), statuses[0])
  return { ...worst, routes: routes.length }
}

export function routeEndpoints(topology, route) {
  if (!topology || !route) return []
  const find = (list, id) => list?.find((item) => item.id === id)
  return [
    { kind: 'satellite', id: route.satellite_id, label: find(topology.satellites, route.satellite_id)?.name || route.satellite_id },
    { kind: 'gateway', id: route.gateway_id, label: find(topology.gateways, route.gateway_id)?.name || route.gateway_id },
    { kind: 'terminal', id: route.terminal_id, label: find(topology.terminals, route.terminal_id)?.name || route.terminal_id },
    { kind: 'client', id: route.client_id, label: clientName(route.client_id) },
  ]
}

export const routeLabel = (route) => `${route.satellite_id} → ${route.gateway_id} → ${route.terminal_id}`

export function deviceName(topology, kind, id) {
  const list = topology?.[`${kind}s`]
  return list?.find((item) => item.id === id)?.name || id
}

export function deviceRoutes(session, kind, id) {
  return (session?.topology?.routes || []).filter((route) => route[`${kind}_id`] === id)
}

export function assessmentSummary(session, routeId) {
  if (!session || session.run.stage === 'imported') return null
  const findings = (session.findings || []).filter((finding) => !routeId || finding.route_id === routeId)
  const retests = (session.results || []).filter((result) =>
    result.test_name.startsWith('retest:') && (!routeId || result.test_name === `retest:${routeId}`))
  const isCritical = (finding) => finding.observed_encryption === 'plaintext' || finding.finding === 'plaintext'
  const resolvedFindings = findings.filter((finding) => {
    const retest = routeRetest(session, finding.route_id)
    const recovery = routeRecovery(session, finding.route_id)
    return (retest?.verdict === 'pass' && observedKey(retest)) || recovery?.verdict === 'pass'
  })
  const critical = findings.filter(isCritical).length
  const activeCritical = findings.filter(isCritical).length - resolvedFindings.filter(isCritical).length
  const warnings = findings.length - critical
  const passed = retests.filter((result) => result.verdict === 'pass').length
  const failed = retests.filter((result) => result.verdict && result.verdict !== 'pass').length
  return {
    assessedAt: retests.at(-1)?.completed_at || retests.at(-1)?.started_at || null,
    findings: findings.length,
    activeFindings: findings.length - resolvedFindings.length,
    resolved: resolvedFindings.length,
    critical,
    activeCritical,
    warnings,
    retests: retests.length,
    passed,
    failed,
    inconclusive: retests.filter((result) => result.verdict === 'unknown' || result.verdict === 'skipped').length,
  }
}

const isPlaintextFinding = (finding) => finding.observed_encryption === 'plaintext' || finding.finding === 'plaintext'

// The single authority for whether the contextual Encrypt action is allowed.
// False until an assessment has produced a current, actionable finding, the
// route is available, the run is at the remediation stage and no job is active.
export function canEncrypt(session, route, job) {
  if (!session || !route) return false
  if (job?.status === 'running') return false
  if (route.status !== 'available') return false
  if (session.run.stage !== 'detected') return false
  return routeFindings(session, route.id).some(isPlaintextFinding)
}

export function findingStatus(session, finding) {
  const retest = routeRetest(session, finding.route_id)
  const recovery = routeRecovery(session, finding.route_id)
  if ((retest?.verdict === 'pass' && observedKey(retest)) || recovery?.verdict === 'pass') return 'resolved'
  const route = session.topology.routes.find((item) => item.id === finding.route_id)
  if (route && connectionStatus(session, route).code === 'vulnerable') return 'active'
  return 'historical'
}

export const cipherLabel = (value) => ({ aes_256_gcm: 'AES-256-GCM', plaintext: 'Plaintext', unknown: 'Unknown' }[value] || value || 'Not observed')

const RESULT_TITLES = {
  retest: 'Protected traffic retest',
  recovery: 'Recovery delivery validation',
}

function resultEvent(result) {
  const [kind, ...rest] = result.test_name.split(':')
  const route = rest.join(':')
  const title = RESULT_TITLES[kind] || kind.replaceAll('_', ' ')
  const key = result.observation?.key_source ? ` · ${keyLabel(result.observation.key_source)}` : ''
  const cipher = result.observation?.data_cipher ? ` · ${cipherLabel(result.observation.data_cipher)}` : ''
  return {
    id: result.evidence_ref || `${result.test_name}:${result.started_at}`,
    time: result.completed_at || result.started_at,
    title: `${title} · ${route}`,
    detail: `${result.verdict}${key}${cipher}`,
    tone: result.verdict === 'pass' ? 'success' : result.verdict === 'fail' ? 'critical' : 'warning',
  }
}

export function buildEvents(session, jobs = []) {
  if (!session) return []
  const events = []
  for (const result of session.results || []) events.push(resultEvent(result))
  if (session.incident) {
    events.push({
      id: session.incident.id,
      time: session.incident.timestamp,
      title: `Incident declared · ${session.incident.type.replaceAll('_', ' ')}`,
      detail: session.incident.target_id,
      tone: 'critical',
    })
  }
  if (session.plan) {
    events.push({
      id: session.plan.plan_id,
      time: session.plan.created_at,
      title: 'Recovery plan created',
      detail: `${(session.plan.allocations || []).length} allocation(s), ${(session.plan.rejected_routes || []).length} rejected route(s)`,
      tone: 'info',
    })
  }
  if (session.report) {
    events.push({
      id: `report:${session.report.run_id}`,
      time: session.report.generated_at,
      title: 'Operational report generated',
      detail: `${(session.report.evidence_refs || []).length} evidence reference(s)`,
      tone: 'success',
    })
  }
  for (const job of jobs) {
    events.push({
      id: job.id,
      time: job.completedAt || job.startedAt,
      title: job.label,
      detail: job.error || `${job.status}${job.connectionId ? ` · ${job.connectionId}` : ''}`,
      tone: job.status === 'failed' ? 'critical' : job.status === 'running' ? 'info' : 'success',
    })
  }
  return events
    .filter((event) => event.time)
    .sort((a, b) => new Date(b.time).getTime() - new Date(a.time).getTime())
}

export function highestSeverity(findings) {
  if (!findings?.length) return null
  if (findings.some((finding) => finding.severity === 'critical' || finding.observed_encryption === 'plaintext')) return 'critical'
  if (findings.some((finding) => finding.severity === 'high' || finding.severity === 'warning')) return 'high'
  return 'info'
}

export function keyProviderList(topology) {
  return topology?.key_providers || []
}

export function policyForClient(topology, clientId) {
  const client = topology?.clients?.find((item) => item.id === clientId)
  const policy = client?.security_policy
  if (!policy) return null
  return { ...policy, allowedLabels: (policy.allowed_key_sources || []).map(keyLabel) }
}

export function routeDeclaredSecurity(route) {
  return {
    encryption: route.encryption || 'unknown',
    keySource: route.key_source || null,
    status: route.security_status || 'UNVERIFIED',
  }
}

export function routeVerifiedSecurity(session, route) {
  const retest = routeRetest(session, route.id)
  const recovery = routeRecovery(session, route.id)
  const result = retest || recovery
  if (!result?.observation) return null
  return {
    verifiedAt: result.completed_at || result.started_at,
    cipher: result.observation.data_cipher || null,
    keySource: result.observation.key_source || null,
    plaintext: result.observation.plaintext_canary_seen,
    integrity: result.observation.payload_matches ?? result.verdict === 'pass',
    outcome: result.observation.receiver_outcome || null,
    verdict: result.verdict,
    test: result.test_name.split(':')[0],
  }
}

export function evidenceUrl(runId, reference) {
  return `/api/runs/${encodeURIComponent(runId)}/evidence/${encodeURIComponent(reference)}`
}
