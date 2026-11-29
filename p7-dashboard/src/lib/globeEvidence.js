import { routePath, segmentKey } from './topologyLayout.js'
export { segmentKey } from './topologyLayout.js'

const STAGE_ORDER = ['imported', 'detected', 'protected', 'retested', 'incident', 'planned', 'recovered', 'validated', 'reported']
const DETECTED = STAGE_ORDER.indexOf('detected')
const PROTECTED = STAGE_ORDER.indexOf('protected')
const INCIDENT = STAGE_ORDER.indexOf('incident')
const PLANNED = STAGE_ORDER.indexOf('planned')
const RECOVERED = STAGE_ORDER.indexOf('recovered')
const ACTIVE_STEPS = { detected: 'scan', protected: 'protect', retested: 'retest', validated: 'validate' }
const NEXT_STEPS = { imported: 'scan', detected: 'protect', protected: 'retest', recovered: 'validate' }
const DOWN = new Set(['unavailable', 'quarantined'])
const KEY_SOURCES = new Set(['qkd_emulated', 'pqc'])
const SEVERITY = ['critical', 'high', 'medium', 'low', 'unknown']
const LABELS = {
  unassessed: 'Not assessed',
  scanned: 'Assessed',
  assessing: 'Assessment running',
  vulnerable: 'Plaintext detected',
  warning: 'Needs review',
  remediating: 'Remediation running',
  encrypted: 'Encrypted · validation pending',
  validating: 'Validation running',
  secured: 'Validated',
  planned: 'Recovery candidate',
  degraded: 'Degraded',
  unavailable: 'Unavailable',
}
const SELECTION_ORDER = [
  'assessing', 'remediating', 'validating', 'vulnerable', 'degraded', 'warning', 'planned',
  'secured', 'encrypted', 'scanned', 'unassessed', 'unavailable',
]
const DEVICE_TYPES = {
  satellite: ['satellites', 'Satellite'],
  gateway: ['gateways', 'Ground gateway'],
  terminal: ['terminals', 'Terminal'],
  client: ['clients', 'Client'],
}
const RECOVERY_REASON = {
  ALTERNATE_NOT_SELECTED: 'The plan selected another route for this client.',
  CAPACITY_EXCEEDED: 'There is insufficient remaining capacity for the client’s full bandwidth.',
  KEY_SOURCE_UNAVAILABLE: 'This route has no available key source allowed by the client’s policy.',
  NOT_SELECTED_BY_OPTIMIZER: 'The optimizer did not include this route in the recovery plan.',
  QKD_KEY_UNAVAILABLE: 'The required emulated QKD keys are unavailable on this route.',
  ROUTE_UNAVAILABLE: 'This route is unavailable in the lab.',
}

function groupByRoute(records) {
  const groups = new Map()
  for (const record of records || []) {
    if (!groups.has(record.route_id)) groups.set(record.route_id, [])
    groups.get(record.route_id).push(record)
  }
  return groups
}

function latestProbes(results = []) {
  const retests = new Map()
  const recovery = new Map()
  for (const result of results) {
    const name = result.test_name || ''
    if (name.startsWith('retest:')) retests.set(name.slice('retest:'.length), result)
    if (name.startsWith('recovery:')) recovery.set(name.slice('recovery:'.length), result)
  }
  return { retests, recovery }
}

function confirmedDelivery(record, route, path, namespaced, keySource = null) {
  const observation = record?.observation
  if (!record?.evidence_ref || observation?.route_id !== route.id || observation.receiver_outcome !== 'ACCEPTED'
      || observation.payload_matches !== true || observation.plaintext_canary_seen !== false
      || observation.data_cipher !== 'aes_256_gcm' || !KEY_SOURCES.has(observation.key_source)
      || (keySource && keySource !== observation.key_source)) return false

  const hops = observation.observed_hops
  const raw = [route.satellite_id, route.gateway_id, route.terminal_id]
  return hops?.length === raw.length && (
    hops.every((hop, index) => hop === path[index])
    || (!namespaced && hops.every((hop, index) => hop === raw[index]))
  )
}

function collectDevices(topology, incident) {
  const devices = new Map()
  const unavailableDomains = new Set((topology.failure_domains || []).filter((domain) => DOWN.has(domain.status)).map((domain) => domain.id))
  const affectedType = { satellite_loss: 'satellite', gateway_quarantined: 'gateway' }[incident?.type]
  const attachedIds = new Set()
  let namespaced = false
  for (const [kind, [collection, role]] of Object.entries(DEVICE_TYPES)) {
    for (const item of topology[collection] || []) {
      const id = `${kind}:${item.id}`
      if (kind !== 'client') {
        if (attachedIds.has(item.id)) namespaced = true
        attachedIds.add(item.id)
      }
      const impacted = affectedType === kind && item.id === incident.target_id
      const domainDown = item.failure_domains?.some((domain) => unavailableDomains.has(domain))
      const status = impacted ? (kind === 'gateway' ? 'quarantined' : 'unavailable')
        : domainDown ? 'unavailable' : item.status || 'unknown'
      devices.set(id, {
        id, kind, role, ref: item.id, name: item.name || item.id, status,
        capacityMbps: item.capacity_mbps ?? null, bandwidthMbps: item.bandwidth_mbps ?? null,
        priority: item.priority ?? null, securityPolicy: item.security_policy ?? null,
        routeIds: [], segmentKeys: new Set(),
      })
    }
  }
  return { devices, unavailableDomains, namespaced }
}

function unavailableReason(route, path, devices, unavailableDomains) {
  const device = path.map((id) => devices.get(id)).find((item) => DOWN.has(item?.status))
  if (device) return `${device.name} is ${device.status}.`
  if (DOWN.has(route.status)) return `The imported route is ${route.status}.`
  const domain = route.failure_domains?.find((id) => unavailableDomains.has(id))
  return domain ? `Failure domain ${domain} is unavailable.` : null
}

function baselineRoutes(routes, probeable) {
  const baseline = new Map()
  for (const route of routes) {
    if (!route.encryption || route.encryption === 'unknown') continue
    const previous = baseline.get(route.client_id)
    if (!previous || (!probeable.has(previous) && probeable.has(route.id))) baseline.set(route.client_id, route.id)
  }
  return new Set(baseline.values())
}

function lostQkdProvider(topology, incident) {
  if (incident?.type !== 'qkd_unavailable') return new Set()
  const providers = new Set((topology.key_providers || []).filter((item) => item.source === 'qkd_emulated').map((item) => item.id))
  // Match the P6 gateway-to-provider mapping, including its order when multiple IDs exist.
  return new Set(topology.gateways.filter(({ id }) =>
    [`qkd:${id}`, `QKD-${id}`, id].find((candidate) => providers.has(candidate)) === incident.target_id)
    .map(({ id }) => id))
}

function projectRoute(route, {
  path, findings, reasons, risks, allocation, retest, recovery, stage, pendingStep,
  namespaced, down, qkdLost, baseline, candidate, incident,
}) {
  const executed = stage >= RECOVERED
  const afterProtect = stage >= PROTECTED
  const scanProof = findings.find((finding) => finding.finding === 'encrypted_probe_verified')
  const plaintext = findings.find((finding) => finding.finding === 'plaintext' && finding.status === 'observed')
  const scanVerified = confirmedDelivery(scanProof, route, path, namespaced)
  const before = retest?.observation?.route_id === route.id ? retest.observation : null
  const after = recovery?.observation?.route_id === route.id ? recovery.observation : null
  const keySource = executed ? allocation?.key_source : before?.key_source || (scanVerified ? scanProof.observation.key_source : null)
  const allocationProtected = KEY_SOURCES.has(allocation?.key_source)
  const retestVerified = afterProtect && retest?.verdict === 'pass' && confirmedDelivery(retest, route, path, namespaced)
  const recoveryVerified = executed && allocationProtected && recovery?.verdict === 'pass'
    && confirmedDelivery(recovery, route, path, namespaced, allocation.key_source)
  const knownBefore = afterProtect ? before?.data_cipher === 'aes_256_gcm' : Boolean(plaintext || scanVerified)
  const affectedByQkd = qkdLost && before?.key_source === 'qkd_emulated'
  const stayedActive = knownBefore && !affectedByQkd
  const active = !down && Boolean(executed ? allocation : stayedActive)
  const reasonDetails = [...new Set(reasons.map(({ reason }) =>
    Object.hasOwn(RECOVERY_REASON, reason) ? RECOVERY_REASON[reason] : reason))]
  let state = 'unassessed'
  let detail = 'No traffic observation has been recorded for this route.'
  let evidenceRef = null
  let severity = null
  let cipher = null

  if (down) {
    state = 'unavailable'
    detail = down
  } else if (executed && allocation) {
    cipher = allocationProtected ? 'aes_256_gcm' : null
    evidenceRef = recovery?.evidence_ref ?? null
    if (recoveryVerified) {
      state = 'secured'
      detail = 'The recovery probe followed the recorded route. The receiver accepted an intact payload and the hops observed no readable canary.'
    } else if (pendingStep === 'validate') {
      state = 'validating'
      detail = 'A recovery probe is checking the observed hops and receiver payload.'
    } else if (recovery) {
      state = 'warning'
      detail = 'The recovery probe did not establish protected delivery over this route.'
      if (after?.plaintext_canary_seen === true) {
        state = 'vulnerable'
        severity = 'high'
        detail = 'The recovery probe exposed the plaintext canary at an observed hop.'
      }
    } else if (allocationProtected) {
      state = 'encrypted'
      detail = 'The backend executed the recovery allocation. Delivery validation is pending.'
    } else {
      state = 'warning'
      detail = 'The backend executed the recovery allocation. No key source or delivery evidence was recorded.'
    }
  } else if (allocation && !stayedActive) {
    state = 'planned'
    detail = 'The recovery plan selects this route. Execution and delivery validation are pending.'
  } else if (affectedByQkd) {
    state = 'degraded'
    detail = `The QKD outage retired the previously observed session on this route (${incident.target_id}).`
    evidenceRef = retest?.evidence_ref ?? null
  } else if (executed && knownBefore) {
    detail = 'This route carried earlier lab traffic. The executed recovery plan has no active allocation here.'
  } else if (retestVerified) {
    state = 'secured'
    cipher = before.data_cipher
    evidenceRef = retest.evidence_ref
    detail = 'The protection retest followed the recorded route. The receiver accepted an intact payload and the hops observed no readable canary.'
  } else if (candidate && ['protect', 'retest'].includes(pendingStep)) {
    state = 'remediating'
    detail = pendingStep === 'protect'
      ? 'The backend is selecting and protecting routes. This route is a candidate.'
      : 'The backend is retesting active protected sessions. No result from this route has been recorded.'
  } else if (afterProtect && retest) {
    const readable = before?.plaintext_canary_seen === true
    state = readable ? 'vulnerable' : 'warning'
    detail = readable ? 'The protection retest exposed the plaintext canary at an observed hop.'
      : 'The protection retest did not establish protected delivery over this route.'
    evidenceRef = retest.evidence_ref ?? null
    severity = readable ? 'high' : null
  } else if (reasonDetails.length) {
    const rejected = reasons.some(({ reason }) => reason === 'ROUTE_UNAVAILABLE')
    const alternate = reasons.every(({ reason }) => reason === 'ALTERNATE_NOT_SELECTED')
    state = rejected ? 'unavailable' : alternate ? 'unassessed' : 'warning'
    detail = reasonDetails[0]
  } else if (afterProtect && findings.length) {
    state = 'scanned'
    detail = 'The backend completed the protection step. No post-protection observation was recorded for this route.'
  } else if (pendingStep === 'scan' && baseline && candidate) {
    state = 'assessing'
    detail = 'The network assessment is probing this baseline route.'
  } else if (plaintext && !afterProtect) {
    state = 'vulnerable'
    severity = plaintext.severity
    cipher = 'plaintext'
    evidenceRef = plaintext.evidence_ref ?? null
    detail = 'The assessment detected readable traffic on this route.'
  } else if (scanVerified && !afterProtect) {
    state = 'encrypted'
    cipher = scanProof.observation.data_cipher
    evidenceRef = scanProof.evidence_ref
    detail = 'The assessment observed encrypted delivery. The protection retest is still pending.'
  } else if (findings.length && !afterProtect) {
    const unavailable = findings.some((finding) => finding.finding === 'route_unavailable')
    state = unavailable ? 'unavailable' : 'warning'
    detail = unavailable ? 'The scanner could not use this route.' : 'The assessment did not establish the security of this route.'
  }

  return {
    id: route.id, clientId: route.client_id, path, state, label: LABELS[state], detail,
    active, interrupted: Boolean(knownBefore && (down || affectedByQkd)), planned: Boolean(allocation),
    keySource: keySource ?? null, cipher, evidenceRef, severity,
    configuredCipher: route.encryption ?? null, configuredKeySource: route.key_source ?? null,
    plannedKeySource: allocation?.key_source ?? null, capacityMbps: route.capacity_mbps ?? null,
    allocatedMbps: allocation?.bandwidth_mbps ?? null, findings, reasons, reasonDetails, risks,
    segmentKeys: path.slice(1).map((id, index) => segmentKey(path[index], id)),
  }
}

function sharedState(routes) {
  const states = new Set(routes.map((route) => route.state))
  if (states.size === 0) return 'unassessed'
  if (states.size === 1) return routes[0].state
  for (const state of ['vulnerable', 'degraded', 'warning', 'assessing', 'remediating', 'validating', 'planned']) {
    if (states.has(state)) return state
  }
  return 'warning'
}

function finishSegment(segment, devices) {
  const endpoints = [devices.get(segment.from), devices.get(segment.to)]
  const broken = endpoints.find((device) => DOWN.has(device?.status))
  const routeStates = new Set(segment.routes.map((route) => route.state))
  segment.state = broken ? 'unavailable' : sharedState(segment.routes)
  segment.label = LABELS[segment.state]
  segment.severity = SEVERITY.find((severity) => segment.routes.some((route) => route.severity === severity)) ?? null
  segment.routeIds = segment.routes.map((route) => route.id)
  segment.activeRouteIds = segment.routes.filter((route) => route.active).map((route) => route.id)
  const verified = segment.routes.filter((route) => route.state === 'secured').length
  segment.detail = broken ? `${broken.name} is ${broken.status}.`
    : routeStates.size > 1
      ? `${segment.routes.length} routes share this segment and have different states. ${verified} have validated delivery.`
      : segment.routes[0].detail
}

function finishDevice(device, routes) {
  const memberships = device.routeIds.map((id) => routes.get(id))
  const active = memberships.filter((route) => route.active)
  if (device.kind === 'client') {
    if (active.length) device.status = 'served'
    else if (memberships.some((route) => route.interrupted)) device.status = 'interrupted'
  }
  device.state = DOWN.has(device.status) ? 'unavailable' : sharedState(memberships)
  device.label = LABELS[device.state]
  device.segmentKeys = [...device.segmentKeys]
  if (DOWN.has(device.status)) device.detail = `${device.role} is ${device.status}.`
  else if (device.status === 'interrupted') device.detail = 'The observed route was interrupted. No replacement has been activated.'
  else device.detail = `${memberships.length} ${memberships.length === 1 ? 'route' : 'routes'} · ${active.length} observed or activated in this run`
}

export function selectGlobeRoute(segments, selectedSegment, preferredRouteId) {
  const segment = segments.get(selectedSegment)
  if (!segment) return null
  const route = segment.routes.find(({ id }) => id === preferredRouteId) || segment.routes.slice().sort((left, right) =>
    SELECTION_ORDER.indexOf(left.state) - SELECTION_ORDER.indexOf(right.state)
    || Number(right.active) - Number(left.active) || left.id.localeCompare(right.id))[0]
  return { segment, route, routeIds: segment.routeIds, segmentKeys: route.segmentKeys, nodeIds: route.path }
}

export function buildGlobeEvidence(session, { pendingStep, selectedSegment, preferredRouteId } = {}) {
  const routes = new Map()
  const segments = new Map()
  if (!session?.topology) return { segments, routes, devices: new Map(), selection: null }

  const { topology, run } = session
  const stage = Math.max(0, STAGE_ORDER.indexOf(run?.stage))
  const incident = stage >= INCIDENT ? session.incident : null
  const plan = stage >= PLANNED ? session.plan : null
  const { devices, unavailableDomains, namespaced } = collectDevices(topology, incident)
  const findingsPerRoute = groupByRoute(stage >= DETECTED ? session.findings : [])
  const reasonsPerRoute = groupByRoute(plan?.rejected_routes)
  const risksPerRoute = new Map()
  for (const risk of session.risks || []) {
    for (const id of risk.route_ids) {
      if (!risksPerRoute.has(id)) risksPerRoute.set(id, [])
      risksPerRoute.get(id).push(risk)
    }
  }
  const allocations = new Map((plan?.allocations || []).map((item) => [item.route_id, item]))
  const { retests, recovery } = latestProbes(session.results)
  const disabledGateways = lostQkdProvider(topology, incident)
  const paths = new Map(topology.routes.map((route) => [route.id, routePath(route)]))
  const downByRoute = new Map()
  const probeable = new Set()
  for (const route of topology.routes) {
    const path = paths.get(route.id)
    const reason = unavailableReason(route, path, devices, unavailableDomains)
    if (reason) downByRoute.set(route.id, reason)
    else if (route.status === 'available' && path.slice(0, -1).every((id) => devices.get(id).status === 'available')) {
      probeable.add(route.id)
    }
  }
  const baseline = baselineRoutes(topology.routes, probeable)
  const requestedStep = pendingStep || (run?.status === 'running' ? ACTIVE_STEPS[run.active_step] : null)
  const currentStep = requestedStep === NEXT_STEPS[STAGE_ORDER[stage]] ? requestedStep : null

  for (const route of topology.routes) {
    const projected = projectRoute(route, {
      path: paths.get(route.id), stage, pendingStep: currentStep, namespaced, incident,
      findings: findingsPerRoute.get(route.id) || [], reasons: reasonsPerRoute.get(route.id) || [],
      risks: risksPerRoute.get(route.id) || [],
      allocation: allocations.get(route.id), retest: stage >= PROTECTED ? retests.get(route.id) : null,
      recovery: stage >= RECOVERED ? recovery.get(route.id) : null,
      down: downByRoute.get(route.id), qkdLost: disabledGateways.has(route.gateway_id),
      baseline: baseline.has(route.id), candidate: probeable.has(route.id),
    })
    routes.set(route.id, projected)
    for (const [index, id] of projected.path.entries()) {
      const device = devices.get(id)
      device.routeIds.push(route.id)
      if (index > 0) device.segmentKeys.add(projected.segmentKeys[index - 1])
      if (index === projected.segmentKeys.length) continue
      const key = projected.segmentKeys[index]
      device.segmentKeys.add(key)
      if (!segments.has(key)) segments.set(key, { key, from: id, to: projected.path[index + 1], routes: [] })
      segments.get(key).routes.push(projected)
    }
  }
  for (const segment of segments.values()) finishSegment(segment, devices)
  for (const device of devices.values()) finishDevice(device, routes)
  return { segments, devices, routes, selection: selectGlobeRoute(segments, selectedSegment, preferredRouteId) }
}
