// The guided mission: six console stages over the eight backend steps, plus the plain-language
// summaries and link states the console derives from the run's own data. Nothing here is
// hard-coded to the example network; every count comes from the session.

export const STAGES = [
  {
    id: 'detect', label: 'Detect', steps: ['scan'],
    intro: 'Send test traffic over every live route and check whether anyone listening could read it.',
    action: 'Scan the network',
  },
  {
    id: 'protect', label: 'Protect', steps: ['protect', 'retest'],
    intro: 'Encrypt every route with fresh keys, then send the same test traffic again to prove it is unreadable.',
    action: 'Encrypt every route',
  },
  {
    id: 'break', label: 'Break', steps: ['incident'],
    intro: 'Knock out one satellite or ground gateway, the way an outage or an attack would.',
    action: 'Break it',
  },
  {
    id: 'recover', label: 'Recover', steps: ['optimize', 'execute'],
    intro: 'Work out the best way to move every client onto routes that still work, without weakening anyone’s security.',
    action: 'Plan the recovery',
  },
  {
    id: 'validate', label: 'Validate', steps: ['validate'],
    intro: 'Send real traffic down every new route and record what the receiver saw, hop by hop.',
    action: 'Send test traffic',
  },
  {
    id: 'report', label: 'Report', steps: ['report'],
    intro: 'Collect what broke, what was restored and the evidence behind each claim into one report.',
    action: 'Generate the report',
  },
]

// Backend run stage -> index of the console stage still to do (6 = all done).
const POSITION = {
  imported: 0, detected: 1, protected: 1, retested: 2, incident: 3, planned: 3, recovered: 4, validated: 5, reported: 6,
}

// Where the run stands: which stage is next, how many backend steps that click runs, and the
// label for the click (Recover is two clicks: plan, then execute).
export function missionState(run) {
  if (!run) return { index: -1, stage: null, steps: 0, action: '' }
  const index = POSITION[run.stage] ?? 0
  const stage = STAGES[index] ?? null
  if (!stage) return { index, stage: null, steps: 0, action: '' }
  if (stage.id === 'protect') return { index, stage, steps: run.stage === 'protected' ? 1 : 2, action: stage.action }
  if (stage.id === 'recover' && run.stage === 'planned') return { index, stage, steps: 1, action: 'Run the plan', reviewing: true }
  return { index, stage, steps: 1, action: stage.action }
}

const CLIENT_NAMES = {
  GOV: 'Government', CI: 'Critical infrastructure', EMS: 'Emergency services', COM: 'Commercial', ENE: 'Energy',
}

export function clientName(id) {
  const key = id?.split('-').slice(1).join('-')
  return CLIENT_NAMES[key] || id
}

const KEY_LABEL = { qkd_emulated: 'quantum (emulated QKD)', pqc: 'post-quantum (ML-KEM)' }
export const keyLabel = (source) => KEY_LABEL[source] || source || 'unknown keys'

const routeOf = (testName) => testName?.split(':').slice(1).join(':')

// Routes that carried traffic before the incident: the ones the retest exercised.
function liveRoutes(session) {
  const tested = new Set(session.results.filter((r) => r.test_name.startsWith('retest:')).map((r) => routeOf(r.test_name)))
  return tested.size ? tested : new Set(session.topology.routes.map((route) => route.id))
}

export function brokenNode(incident) {
  if (!incident) return null
  const kind = { satellite_loss: 'satellite', gateway_quarantined: 'gateway' }[incident.type]
  return kind ? { kind, id: incident.target_id } : null
}

const usesNode = (route, node) => node && (
  (node.kind === 'satellite' && route.satellite_id === node.id) || (node.kind === 'gateway' && route.gateway_id === node.id))

// One state per route, from the latest evidence the run holds.
export function routeStates(session) {
  const states = new Map()
  if (!session) return states
  const { topology, findings, results, incident, plan, run } = session
  const stageIndex = POSITION[run.stage] ?? 0
  const broken = brokenNode(incident)
  const readable = new Set(findings.filter((f) => f.finding === 'plaintext').map((f) => f.route_id))
  const keyed = new Map()
  for (const result of results) {
    if (!result.test_name.startsWith('retest:')) continue
    const source = result.observation?.key_source
    keyed.set(routeOf(result.test_name), result.verdict === 'pass' && source ? source : 'readable')
  }
  const allocated = new Map((plan?.allocations || []).map((a) => [a.route_id, a.key_source]))
  const validated = new Set(results.filter((r) => r.test_name.startsWith('recovery:') && r.verdict === 'pass')
    .map((r) => routeOf(r.test_name)))

  for (const route of topology.routes) {
    let state = 'idle'
    if (readable.has(route.id) && stageIndex >= 1) state = 'readable'
    if (keyed.has(route.id)) state = keyed.get(route.id) === 'readable' ? 'readable' : `keyed-${keyed.get(route.id)}`
    if (broken && usesNode(route, broken)) state = 'down'
    else if (broken && keyed.has(route.id) && !allocated.has(route.id) && stageIndex >= 4) state = 'idle'
    if (allocated.has(route.id) && state !== 'down') {
      state = stageIndex >= 4 ? `keyed-${allocated.get(route.id)}` : 'planned'
      if (validated.has(route.id)) state = 'validated'
    }
    states.set(route.id, state)
  }
  return states
}

// Who loses service if this node breaks: clients whose live route runs through it.
export function breakImpact(session, node) {
  if (!session || !node) return null
  const live = liveRoutes(session)
  const routes = session.topology.routes.filter((route) => live.has(route.id) && usesNode(route, node))
  const clients = [...new Set(routes.map((route) => route.client_id))]
  return { node, routes: routes.map((route) => route.id), clients }
}

const REASONS = [
  [/QKD_KEY_UNAVAILABLE|KEY_SOURCE_UNAVAILABLE/, 'no route left offers a key source its security policy allows, and the plan will not weaken it'],
  [/^SATELLITE_/, 'every route it could use goes through the broken satellite'],
  [/^GATEWAY_/, 'every route it could use goes through the broken gateway'],
  [/ROUTE_UNAVAILABLE/, 'the routes it could use are down'],
  [/CAPACITY_EXCEEDED/, 'the routes it could use are full with higher-priority clients'],
]

function unrestoredReason(session, clientId) {
  const broken = brokenNode(session.incident)
  const own = session.topology.routes.filter((r) => r.client_id === clientId)
  if (broken && own.length && own.every((r) => usesNode(r, broken))) {
    return own.length === 1
      ? `its only route goes through ${broken.id}, which is down`
      : `every one of its routes goes through ${broken.id}, which is down`
  }
  const routeIds = new Set(session.topology.routes.filter((r) => r.client_id === clientId).map((r) => r.id))
  const codes = (session.plan?.rejected_routes || []).filter((r) => routeIds.has(r.route_id)).map((r) => r.reason)
  for (const [pattern, text] of REASONS) if (codes.some((code) => pattern.test(code))) return text
  return 'no remaining route could serve it'
}

const plural = (n, word, many = `${word}s`) => `${n} ${n === 1 ? word : many}`
const names = (ids) => ids.map(clientName).join(', ')

// "What just happened" for a completed stage. Returns { headline, lines, why, findings }.
export function stageResult(session, stageId) {
  const { topology, findings, results, risks, incident, plan, report } = session
  if (stageId === 'detect') {
    const readable = findings.filter((f) => f.finding === 'plaintext')
    return {
      headline: readable.length
        ? `${plural(readable.length, 'route')} sent traffic anyone listening could read.`
        : 'No route sent readable traffic.',
      lines: [
        risks.length ? `${plural(risks.length, 'client')} depend on routes that look redundant but share one weak point.` : null,
      ].filter(Boolean),
      why: 'Satellite links can be intercepted from the ground. Traffic that is readable today can also be stored and decrypted later, once quantum computers are strong enough.',
      findings: [
        ...readable.map((f) => ({ id: `pt:${f.route_id}`, tone: 'ember', title: `Readable traffic · ${clientName(topology.routes.find((r) => r.id === f.route_id)?.client_id)}`, detail: 'Our test message arrived in the clear.', routes: [f.route_id] })),
        ...risks.map((r) => ({ id: `risk:${r.client_id}:${r.finding}`, tone: 'caution', title: `${riskTitle(r.finding)} · ${clientName(r.client_id)}`, detail: riskDetail(r), expert: r.message, routes: r.route_ids || [] })),
      ],
    }
  }
  if (stageId === 'protect') {
    const retests = results.filter((r) => r.test_name.startsWith('retest:'))
    const bySource = {}
    for (const r of retests) if (r.verdict === 'pass') bySource[r.observation?.key_source] = (bySource[r.observation?.key_source] || 0) + 1
    const readable = retests.filter((r) => r.verdict !== 'pass' || r.observation?.plaintext_canary_seen).length
    return {
      headline: readable ? `${plural(readable, 'route')} still readable after encryption.` : `All ${plural(retests.length, 'live route')} are now encrypted.`,
      lines: [
        bySource.qkd_emulated ? `${bySource.qkd_emulated} use keys from quantum key distribution (emulated in this lab).` : null,
        bySource.pqc ? `${bySource.pqc} use post-quantum keys (ML-KEM).` : null,
        `A retest sent the same message again: ${readable ? `${readable} could still be read` : 'none could be read'}.`,
      ].filter(Boolean),
      why: 'Quantum key distribution exposes an eavesdropper physically: if too many key bits are disturbed, the key is thrown away. Post-quantum keys cover links where quantum keys are not available.',
    }
  }
  if (stageId === 'break') {
    const node = brokenNode(incident)
    const impact = breakImpact(session, node)
    return {
      headline: node ? `${node.id} is down.` : 'The incident was recorded.',
      lines: impact?.clients.length ? [`${names(impact.clients)} lost service.`] : [],
      why: 'Outages, jamming and cyberattacks take links down without warning. In February 2022 one attack cut off tens of thousands of satellite modems across Europe.',
    }
  }
  if (stageId === 'plan' || stageId === 'recover') {
    const demand = topology.clients.reduce((sum, c) => sum + (c.bandwidth_mbps || 0), 0)
    const restored = (plan?.allocations || []).reduce((sum, a) => sum + (a.bandwidth_mbps || 0), 0)
    const served = new Set((plan?.allocations || []).map((a) => a.client_id))
    const left = topology.clients.filter((c) => !served.has(c.id)).map((c) => c.id)
    return {
      headline: stageId === 'plan'
        ? `${served.size} of ${topology.clients.length} clients can be served: ${fmt(restored)} of ${fmt(demand)} Mbps.`
        : `Traffic moved: ${served.size} of ${topology.clients.length} clients are back on encrypted routes.`,
      lines: left.map((id) => `${clientName(id)} stays down on purpose: ${unrestoredReason(session, id)}.`),
      why: 'A simple failover moves traffic to whatever is free. This plan weighs priority, capacity and each client’s key policy together, so no one is quietly moved onto weaker security.',
      planned: stageId === 'plan',
    }
  }
  if (stageId === 'validate') {
    const checks = results.filter((r) => r.test_name.startsWith('recovery:'))
    const passed = checks.filter((r) => r.verdict === 'pass').length
    return {
      headline: `${passed} of ${plural(checks.length, 'new route')} delivered the test message intact.`,
      lines: ['Each one passed through exactly the hops the plan said, and the receiver confirmed the payload.'],
      why: 'A dashboard turning green is a claim. A message the receiver actually got, through the hops the plan named, is evidence.',
    }
  }
  if (stageId === 'report') {
    return {
      headline: 'The report is ready.',
      lines: [
        report?.restorations ? `${plural(report.restorations.length, 'client')} with recovery targets recorded.` : null,
        report?.evidence_refs ? `${plural(report.evidence_refs.length, 'piece')} of evidence attached.` : null,
        report?.limitations ? `${plural(report.limitations.length, 'known limitation')} stated, including that QKD here is emulated.` : null,
      ].filter(Boolean),
      why: 'Every claim in the report points to a recorded observation, so it can be checked rather than trusted.',
    }
  }
  return null
}

function riskDetail(risk) {
  const n = risk.route_ids?.length || 0
  if (risk.finding === 'SINGLE_ROUTE') return 'It has only one route, so any failure on that route cuts it off.'
  if (risk.finding === 'SPOF') return `Its ${n} routes look separate, but they run through the same equipment. One failure cuts all of them.`
  if (risk.finding === 'FALSE_REDUNDANCY') return `Its ${n} routes look like backups for each other, but they all depend on the same site. One outage there takes them all down.`
  return risk.message
}

function riskTitle(code) {
  return { SPOF: 'Single point of failure', SINGLE_ROUTE: 'Only one route', FALSE_REDUNDANCY: 'False redundancy' }[code] ||
    code.replaceAll('_', ' ').toLowerCase().replace(/^./, (c) => c.toUpperCase())
}

const fmt = (n) => (Number.isInteger(n) ? String(n) : n.toFixed(1))

// The stage whose result the card shows: the last completed one (Recover shows the plan while
// it waits for "Run the plan").
export function lastResultId(run) {
  if (!run) return null
  return {
    detected: 'detect', protected: null, retested: 'protect', incident: 'break', planned: 'plan',
    recovered: 'recover', validated: 'validate', reported: 'report',
  }[run.stage] ?? null
}
