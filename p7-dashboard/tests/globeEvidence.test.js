import assert from 'node:assert/strict'
import test from 'node:test'

import { buildGlobeEvidence, segmentKey } from '../src/lib/globeEvidence.js'

const available = (id) => ({ id, status: 'available' })
const route = (id, satellite_id, gateway_id, client_id, encryption) => ({
  id, satellite_id, gateway_id, terminal_id: 'receiver', client_id, encryption, status: 'available',
})
const primary = route('primary', 'sat-a', 'gw-a', 'emergency', 'plaintext')
const backup = route('backup', 'sat-b', 'gw-b', 'emergency', 'unknown')
const shared = route('shared', 'sat-b', 'gw-a', 'industry', 'plaintext')
const topology = {
  satellites: [available('sat-a'), available('sat-b')],
  gateways: [{ ...available('gw-a'), name: 'Gateway A' }, available('gw-b')],
  terminals: [available('receiver')],
  clients: [{ id: 'emergency' }, { id: 'industry' }],
  routes: [primary, backup, shared],
  failure_domains: [],
  key_providers: [{ id: 'qkd:gw-a', source: 'qkd_emulated' }, { id: 'QKD-gw-a', source: 'qkd_emulated' }],
}
const session = (stage, extra = {}) => ({ topology, run: { stage }, ...extra })
const verified = (phase, route, key_source = 'pqc') => ({
  test_name: `${phase}:${route.id}`, verdict: 'pass', evidence_ref: `evidence-${phase}-${route.id}`,
  observation: {
    route_id: route.id, receiver_outcome: 'ACCEPTED', payload_matches: true, plaintext_canary_seen: false,
    data_cipher: 'aes_256_gcm', key_source, observed_hops: [route.satellite_id, route.gateway_id, route.terminal_id],
  },
})
const findings = [{ route_id: 'primary', finding: 'plaintext', status: 'observed', severity: 'high', evidence_ref: 'clear' }]
const retest = verified('retest', primary, 'qkd_emulated')
const retests = [retest, verified('retest', shared)]
const allocation = (route, key_source = 'pqc') => ({ route_id: route.id, client_id: route.client_id, key_source, bandwidth_mbps: 10 })
const affected = { type: 'gateway_quarantined', target_id: 'gw-a' }
const replacement = { allocations: [allocation(backup)], rejected_routes: [{ route_id: 'shared', reason: 'GATEWAY_QUARANTINED' }] }

test('import does not prove security, and scanning distinguishes findings from assumed edge status', () => {
  const imported = buildGlobeEvidence(session('imported', { topology: {
    ...topology, routes: [{ ...primary, security_status: 'VERIFIED' }, backup, shared],
  } }))
  assert.equal(imported.routes.get('primary').state, 'unassessed')
  assert.equal(imported.routes.get('backup').state, 'unassessed')
  const premature = buildGlobeEvidence(session('imported', { findings, plan: replacement, incident: affected, results: retests }))
  assert.equal(premature.routes.get('primary').state, 'unassessed')
  assert.equal(premature.routes.get('backup').state, 'unassessed')
  assert.equal(premature.devices.get('gateway:gw-a').status, 'available')
  const assessing = buildGlobeEvidence(session('imported'), { pendingStep: 'scan' })
  assert.equal(assessing.routes.get('primary').state, 'assessing')
  assert.equal(assessing.routes.get('backup').state, 'unassessed')

  const assessed = buildGlobeEvidence(session('detected', { findings }))
  const link = assessed.segments.get(segmentKey('satellite:sat-a', 'gateway:gw-a'))
  assert.equal(link.state, 'vulnerable')
  assert.equal(link.severity, 'high')
  assert.equal(assessed.routes.get('primary').evidenceRef, 'clear')
  assert.equal(assessed.routes.get('backup').state, 'unassessed')
  assert.equal(buildGlobeEvidence(session('detected', { findings }), { pendingStep: 'protect' }).routes.get('primary').state, 'remediating')
  assert.equal(buildGlobeEvidence(session('protected', { findings })).routes.get('primary').state, 'scanned')
  assert.equal(buildGlobeEvidence(session('protected')).routes.get('primary').state, 'unassessed')
})

test('a selected shared segment expands only the chosen route and exposes alternatives', () => {
  const selectedSegment = segmentKey('terminal:receiver', 'client:emergency')
  const selected = buildGlobeEvidence(session('retested', { findings, results: retests }), { selectedSegment })
  const segment = selected.segments.get(selectedSegment)
  assert.equal(segment.state, 'warning')
  assert.deepEqual(segment.routeIds, ['primary', 'backup'])
  assert.deepEqual(segment.activeRouteIds, ['primary'])
  assert.equal(selected.routes.get('primary').state, 'secured')
  assert.equal(selected.routes.get('backup').state, 'unassessed')
  assert.equal(selected.selection.route.id, 'primary')
  assert.deepEqual(selected.selection.nodeIds, ['satellite:sat-a', 'gateway:gw-a', 'terminal:receiver', 'client:emergency'])
  assert.equal(selected.selection.segmentKeys.length, 3)
  assert.deepEqual(selected.devices.get('terminal:receiver').routeIds, ['primary', 'backup', 'shared'])
  assert.equal(selected.devices.get('terminal:receiver').segmentKeys.length, 4)
  const backupView = buildGlobeEvidence(session('retested', { results: retests }), { selectedSegment, preferredRouteId: 'backup' })
  assert.equal(backupView.selection.route.id, 'backup')
  const invalidView = buildGlobeEvidence(session('retested', { results: retests }), { selectedSegment, preferredRouteId: 'shared' })
  assert.equal(invalidView.selection.route.id, 'primary')
})

test('valid endpoint identifiers containing separators stay individually selectable', () => {
  const left = route('left', 'sat', 'a|gateway:b', 'emergency', 'unknown')
  const right = route('right', 'sat|gateway:a', 'b', 'emergency', 'unknown')
  const network = {
    ...topology, routes: [left, right],
    satellites: [available(left.satellite_id), available(right.satellite_id)],
    gateways: [available(left.gateway_id), available(right.gateway_id)],
  }
  const leftKey = segmentKey('satellite:sat', 'gateway:a|gateway:b')
  const rightKey = segmentKey('satellite:sat|gateway:a', 'gateway:b')
  assert.notEqual(leftKey, rightKey)
  assert.notEqual(rightKey, segmentKey('satellite:sat%7Cgateway:a', 'gateway:b'))
  const view = buildGlobeEvidence(session('imported', { topology: network }), { selectedSegment: rightKey })
  assert.deepEqual(view.segments.get(leftKey).routeIds, ['left'])
  assert.deepEqual(view.segments.get(rightKey).routeIds, ['right'])
  assert.equal(view.selection.route.id, 'right')
})

test('scanning follows P6 baseline eligibility, while protection can choose an unscanned route', () => {
  const network = {
    ...topology, routes: [{ ...primary, status: 'unknown' }, { ...backup, encryption: 'plaintext' }],
  }
  const scanning = (topology) => buildGlobeEvidence(session('imported', { topology }), { pendingStep: 'scan' })
  assert.equal(scanning(network).routes.get('primary').state, 'unassessed')
  assert.equal(scanning(network).routes.get('backup').state, 'assessing')
  const blank = { ...network, routes: network.routes.map((route) => ({ ...route, encryption: 'unknown' })) }
  for (const route of scanning(blank).routes.values()) assert.equal(route.state, 'unassessed')
  const protecting = buildGlobeEvidence(session('detected', { topology: blank }), { pendingStep: 'protect' })
  assert.equal(protecting.routes.get('primary').state, 'unassessed')
  assert.equal(protecting.routes.get('backup').state, 'remediating')
  assert.match(protecting.routes.get('backup').detail, /candidate/)
  const protectedStep = buildGlobeEvidence(session('protected', { topology: blank }))
  assert.equal(protectedStep.routes.get('backup').state, 'unassessed')
})

test('incident, plan, execution and evidence are separate states', () => {
  const common = { findings, incident: affected, results: retests, plan: replacement }
  const planned = buildGlobeEvidence(session('planned', common))
  assert.equal(planned.routes.get('primary').state, 'unavailable')
  assert.equal(planned.routes.get('backup').state, 'planned')
  assert.equal(planned.routes.get('backup').cipher, null)
  assert.equal(planned.devices.get('gateway:gw-a').status, 'quarantined')
  assert.equal(planned.devices.get('terminal:receiver').status, 'available')
  assert.equal(planned.devices.get('client:emergency').status, 'interrupted')
  assert.equal(planned.routes.get('shared').reasons[0].reason, 'GATEWAY_QUARANTINED')
  const direct = planned.segments.get(segmentKey('gateway:gw-a', 'terminal:receiver'))
  assert.equal(direct.state, 'unavailable')
  assert.equal(direct.detail, 'Gateway A is quarantined.')

  const executed = buildGlobeEvidence(session('recovered', common))
  assert.equal(executed.routes.get('backup').state, 'encrypted')
  assert.equal(executed.routes.get('backup').evidenceRef, null)
  assert.equal(executed.devices.get('client:emergency').status, 'served')
  assert.equal(buildGlobeEvidence(session('recovered', { ...common, run: { stage: 'recovered', status: 'running', active_step: 'validated' } })
    ).routes.get('backup').state, 'validating')

  const proof = verified('recovery', backup)
  const validated = buildGlobeEvidence(session('validated', { ...common, results: [...retests, proof] }))
  assert.equal(validated.routes.get('backup').state, 'secured')
  assert.equal(validated.routes.get('backup').evidenceRef, proof.evidence_ref)
  assert.equal(validated.routes.get('primary').state, 'unavailable')
  assert.equal(validated.segments.get(segmentKey('terminal:receiver', 'client:emergency')).state, 'warning')
})

test('planner distinguishes an unused alternate from a key-policy constraint', () => {
  const standby = (reason) => buildGlobeEvidence(session('planned', {
    results: retests, incident: { type: 'satellite_loss', target_id: 'sat-a' },
    plan: { allocations: [], rejected_routes: [{ route_id: 'backup', reason }] },
  })).routes.get('backup')
  const unused = standby('ALTERNATE_NOT_SELECTED')
  assert.equal(unused.state, 'unassessed')
  assert.match(unused.reasonDetails[0], /another route/)
  const blocked = standby('KEY_SOURCE_UNAVAILABLE')
  assert.equal(blocked.state, 'warning')
  assert.match(blocked.reasonDetails[0], /client’s policy/)
})

test('a nominal pass or an unrelated check never establishes protected route delivery', () => {
  const prime = (result) => buildGlobeEvidence(session('retested', { results: [result] })).routes.get('primary').state
  assert.equal(prime({ ...retest, observation: null }), 'warning')
  assert.equal(prime({ ...retest, evidence_ref: null }), 'warning')
  assert.equal(prime({ ...retest, observation: { ...retest.observation, payload_matches: false } }), 'warning')
  assert.equal(prime({ ...retest, observation: { ...retest.observation, observed_hops: ['sat-a', 'receiver', 'gw-a'] } }), 'warning')
  assert.equal(prime({ ...retest, observation: { ...retest.observation, observed_hops: ['satellite:sat-a', 'gw-a', 'receiver'] } }), 'warning')
  assert.equal(prime({ ...retest, observation: { ...retest.observation, plaintext_canary_seen: true } }), 'vulnerable')
  assert.equal(prime({ ...retest, test_name: 'replay_rejected' }), 'unassessed')
  const mismatch = buildGlobeEvidence(session('validated', {
    plan: replacement, results: [verified('recovery', backup, 'qkd_emulated')],
  }))
  assert.equal(mismatch.routes.get('backup').state, 'warning')
})

test('QKD provider scope degrades an observed QKD session only, and permits validation after PQC switch', () => {
  const outage = (target_id) => ({ type: 'qkd_unavailable', target_id })
  const unrelated = buildGlobeEvidence(session('incident', { incident: outage('QKD-gw-a'), results: retests }))
  assert.equal(unrelated.routes.get('primary').state, 'secured')
  const incident = outage('qkd:gw-a')
  const lost = buildGlobeEvidence(session('incident', { incident, results: retests }))
  assert.equal(lost.routes.get('primary').state, 'degraded')
  assert.equal(lost.routes.get('shared').state, 'secured')
  assert.equal(lost.devices.get('gateway:gw-a').status, 'available')
  const updated = buildGlobeEvidence(session('validated', {
    incident, plan: { allocations: [allocation(primary), allocation(shared)] },
    results: [...retests, verified('recovery', primary), verified('recovery', shared)],
  }))
  assert.equal(updated.routes.get('primary').state, 'secured')
  assert.equal(updated.routes.get('primary').keySource, 'pqc')
})

test('registered failure domains and actual role namespaces constrain the projection', () => {
  const primaryOnly = {
    ...topology, satellites: [available('gw-a')], routes: [{ ...primary, satellite_id: 'gw-a' }],
  }
  const renamed = primaryOnly.routes[0]
  const success = verified('retest', renamed)
  const namespaced = { ...success, observation: { ...success.observation,
    observed_hops: ['satellite:gw-a', 'gateway:gw-a', 'terminal:receiver'],
  } }
  const view = (results, network = primaryOnly) => buildGlobeEvidence(session('retested', { topology: network, results }))
  assert.equal(view([success]).routes.get('primary').state, 'warning')
  assert.equal(view([namespaced]).routes.get('primary').state, 'secured')
  const domain = { ...primaryOnly, failure_domains: [{ id: 'site', status: 'unavailable' }],
    terminals: [{ ...available('receiver'), failure_domains: ['site'] }] }
  assert.equal(view([namespaced], domain).devices.get('terminal:receiver').status, 'unavailable')
  assert.equal(view([namespaced], domain).routes.get('primary').state, 'unavailable')
})
