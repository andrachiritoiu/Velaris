import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {
  assessmentSummary, canEncrypt, connectionStatus, findingStatus,
} from '../src/platform/status.js'
import { validateTopology } from '../src/platform/topologyValidation.js'

const policy = { id: 'POL', encryption_required: true, authentication_required: true, allowed_key_sources: ['pqc'] }
const route = {
  id: 'R1', satellite_id: 'SAT-A', gateway_id: 'GW-1', terminal_id: 'T-1', client_id: 'CL-1',
  capacity_mbps: 10, status: 'available', security_status: 'UNVERIFIED', encryption: 'plaintext',
  key_source: null, failure_domains: [],
}
const topology = {
  topology_version: 'test-1',
  satellites: [{ id: 'SAT-A', name: 'SAT-A', status: 'available', capacity_mbps: 10, failure_domains: [] }],
  gateways: [{ id: 'GW-1', name: 'GW-1', status: 'available', capacity_mbps: 10, failure_domains: [] }],
  terminals: [{ id: 'T-1', name: 'T-1', status: 'available', failure_domains: [] }],
  clients: [{ id: 'CL-1', priority: 1, bandwidth_mbps: 10, rto_seconds: 60, security_policy: policy }],
  routes: [route],
  failure_domains: [],
  key_providers: [{ id: 'PQC', source: 'pqc', status: 'available' }],
  security_policies: [policy],
}
const finding = { route_id: 'R1', finding: 'plaintext', observed_encryption: 'plaintext', recommended_encryption: 'aes_256_gcm', recommended_key_source: 'pqc', severity: 'critical', status: 'open' }
const retest = {
  test_name: 'retest:R1', verdict: 'pass',
  observation: { route_id: 'R1', key_source: 'pqc', data_cipher: 'aes_256_gcm', payload_matches: true, receiver_outcome: 'ACCEPTED', plaintext_canary_seen: false },
  started_at: '2026-11-29T00:00:00Z', completed_at: '2026-11-29T00:00:02Z',
}
const makeSession = (overrides = {}) => ({
  run: { run_id: 'run-1', topology_version: 'test-1', stage: 'imported', status: 'pending' },
  topology, findings: [], results: [], risks: [], incident: null, plan: null, report: null,
  ...overrides,
})

test('an imported run exposes no security status before assessment', () => {
  const session = makeSession()
  assert.equal(connectionStatus(session, route).code, 'not_assessed')
  assert.equal(canEncrypt(session, route, null), false)
})

test('a plaintext finding makes the connection vulnerable and enables the contextual action', () => {
  const session = makeSession({ run: { ...makeSession().run, stage: 'detected' }, findings: [finding] })
  assert.equal(connectionStatus(session, route).code, 'vulnerable')
  assert.equal(canEncrypt(session, route, null), true)
})

test('the contextual action is blocked while another job runs', () => {
  const session = makeSession({ run: { ...makeSession().run, stage: 'detected' }, findings: [finding] })
  assert.equal(canEncrypt(session, route, { status: 'running', type: 'assessment' }), false)
})

test('the contextual action is blocked without a current finding or when the route is unavailable', () => {
  const detected = makeSession({ run: { ...makeSession().run, stage: 'detected' } })
  assert.equal(canEncrypt(detected, route, null), false)
  const unavailable = makeSession({ run: { ...makeSession().run, stage: 'detected' }, findings: [finding] })
  unavailable.topology = { ...topology, routes: [{ ...route, status: 'unavailable' }] }
  assert.equal(canEncrypt(unavailable, unavailable.topology.routes[0], null), false)
})

test('a passing retest verifies the connection and resolves the finding', () => {
  const session = makeSession({ run: { ...makeSession().run, stage: 'retested' }, findings: [finding], results: [retest] })
  assert.equal(connectionStatus(session, route).code, 'secured')
  assert.equal(findingStatus(session, finding), 'resolved')
  const summary = assessmentSummary(session)
  assert.equal(summary.findings, 1)
  assert.equal(summary.activeCritical, 0)
  assert.equal(summary.resolved, 1)
  assert.equal(summary.passed, 1)
  assert.equal(canEncrypt(session, route, null), false)
})

test('job completion alone does not secure a connection', () => {
  const session = makeSession({ run: { ...makeSession().run, stage: 'detected' }, findings: [finding] })
  assert.notEqual(connectionStatus(session, route).code, 'secured')
  const failed = { ...retest, verdict: 'fail', observation: { ...retest.observation, key_source: null, data_cipher: null } }
  const failedSession = makeSession({ run: { ...makeSession().run, stage: 'retested' }, findings: [], results: [failed] })
  assert.equal(connectionStatus(failedSession, route).code, 'degraded')
})

test('an incident makes an affected route unavailable until a validated allocation exists', () => {
  const incident = { id: 'i1', type: 'satellite_loss', target_id: 'SAT-A', timestamp: '2026-11-29T00:00:00Z' }
  const unavailable = makeSession({ run: { ...makeSession().run, stage: 'incident' }, incident })
  assert.equal(connectionStatus(unavailable, route).code, 'unavailable')

  const plan = { plan_id: 'p1', created_at: '2026-11-29T00:01:00Z', allocations: [{ route_id: 'R1', client_id: 'CL-1', key_source: 'pqc' }], rejected_routes: [] }
  const planned = makeSession({ run: { ...makeSession().run, stage: 'planned' }, incident, plan })
  assert.equal(connectionStatus(planned, route).code, 'degraded')

  const recovery = { test_name: 'recovery:R1', verdict: 'pass', observation: { route_id: 'R1', key_source: 'pqc', data_cipher: 'aes_256_gcm', payload_matches: true }, started_at: '2026-11-29T00:02:00Z', completed_at: '2026-11-29T00:02:01Z' }
  const validated = makeSession({ run: { ...makeSession().run, stage: 'validated' }, incident, plan, results: [recovery] })
  assert.equal(connectionStatus(validated, route).code, 'secured')
})

test('resilience warnings are shown without inventing encryption evidence', () => {
  const session = makeSession({
    run: { ...makeSession().run, stage: 'detected' },
    risks: [{ client_id: 'CL-1', finding: 'SPOF', severity: 'high', route_ids: ['R1'], message: 'Shared timing site' }],
  })
  assert.equal(connectionStatus(session, route).code, 'warning')
})

test('the importer accepts the demo contract and rejects a conflicting format', () => {
  const fixture = JSON.parse(fs.readFileSync(new URL('../../fixtures/topology_p1_demo.json', import.meta.url), 'utf8'))
  const valid = validateTopology(fixture)
  assert.equal(valid.ok, true)
  assert.equal(valid.preview.satellites, 3)
  assert.equal(valid.preview.routes, 10)

  const invalid = validateTopology({ nodes: [], connections: [] })
  assert.equal(invalid.ok, false)
  assert.ok(invalid.errors.some((error) => error.includes('satellites')))
})

test('the importer catches duplicate ids and unknown route references', () => {
  const fixture = JSON.parse(fs.readFileSync(new URL('../../fixtures/topology_p1_demo.json', import.meta.url), 'utf8'))
  const duplicate = structuredClone(fixture)
  duplicate.satellites.push({ ...duplicate.satellites[0] })
  const duplicateResult = validateTopology(duplicate)
  assert.equal(duplicateResult.ok, false)
  assert.ok(duplicateResult.errors.some((error) => error.includes('duplicate id')))

  const broken = structuredClone(fixture)
  broken.routes[0].gateway_id = 'GW-DOES-NOT-EXIST'
  const brokenResult = validateTopology(broken)
  assert.equal(brokenResult.ok, false)
  assert.ok(brokenResult.errors.some((error) => error.includes('unknown gateway_id')))
})
