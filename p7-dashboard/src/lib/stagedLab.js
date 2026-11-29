import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError, NEXT_STEP } from './api.js'
import { routePath } from './topologyLayout.js'
import exampleTopology from '../../../fixtures/topology_p1_demo.json'

const RUN_KEY = 'orbitalshield.run'
const emptyRecords = { incident: null, plan: null, report: null, findings: [], results: [], key_providers: [], risks: [] }

const loadRisks = (version) => api.risks(version).then(({ findings }) => findings).catch(() => [])

function readSavedRun() {
  try { return JSON.parse(window.localStorage.getItem(RUN_KEY)) } catch { return null }
}

function saveRun({ run, findings, incident, plan }) {
  try {
    window.localStorage.setItem(RUN_KEY, JSON.stringify({
      run_id: run.run_id, topology_version: run.topology_version, findings, incident, plan,
    }))
  } catch {
    // The active run is still usable when browser storage is restricted.
  }
}

async function verifiedPath(session) {
  const { run, topology, results, plan } = session
  if (!['retested', 'validated', 'reported'].includes(run.stage)) return []
  const recovered = run.stage !== 'retested'
  for (const result of results.slice().reverse()) {
    if (result.verdict !== 'pass' || !result.evidence_ref) continue
    if (recovered && !result.test_name.startsWith('recovery:')) continue
    let observation = result.observation
    if (!observation && result.evidence_ref.startsWith('p6-')) {
      const proof = await api.evidence(run.run_id, result.evidence_ref).catch(() => null)
      const verdict = proof?.receiver_verdict
      if (proof?.passed && verdict) observation = {
        route_id: verdict.route_id, receiver_outcome: verdict.outcome,
        observed_hops: proof.hop_observations.map((hop) => hop.component_id),
        payload_matches: verdict.payload_digest === proof.expected.payload_digest,
      }
    }
    if (!observation?.payload_matches || observation.receiver_outcome !== 'ACCEPTED') continue
    const route = topology.routes.find((item) => item.id === observation.route_id)
    if (!route || (recovered && !plan?.allocations.some((item) => item.route_id === route.id))) continue
    const expectedHops = [route.satellite_id, route.gateway_id, route.terminal_id]
    const path = routePath(route)
    const hops = JSON.stringify(observation.observed_hops)
    if (hops === JSON.stringify(expectedHops) || hops === JSON.stringify(path.slice(0, -1))) return path
  }
  return []
}

async function advanceRun(session, step, target) {
  const { run, plan } = session
  switch (step) {
    case 'scan': return api.scan(run)
    case 'protect':
      await api.protect(run)
      return {}
    case 'retest':
      await api.retest(run)
      return api.results(run.run_id)
    case 'incident': return { incident: await api.incident(run, target.type, target.id) }
    case 'optimize': return { plan: await api.optimize(run) }
    case 'execute':
      if (!plan) throw new Error('The saved plan is missing. Import a topology to start a new run.')
      await api.execute(run, plan)
      return {}
    case 'validate':
      await api.validate(run)
      return api.results(run.run_id)
    case 'report': return { report: await api.report(run) }
    default: return {}
  }
}

export function useStagedLab(active) {
  const [connection, setConnection] = useState('idle')
  const [busy, setBusy] = useState(false)
  const [pendingStep, setPendingStep] = useState(null)
  const [session, setSession] = useState(null)
  const [error, setError] = useState('')
  const pending = useRef(false)

  const perform = useCallback(async (operation) => {
    if (pending.current) return
    pending.current = true
    setBusy(true)
    setError('')
    try {
      return await operation()
    } catch (problem) {
      if (problem instanceof ApiError && problem.code === 'offline') setConnection('offline')
      setError(problem.message)
    } finally {
      pending.current = false
      setPendingStep(null)
      setBusy(false)
    }
  }, [])

  const connect = useCallback(() => perform(async () => {
    await api.health()
    setConnection('online')
    const saved = readSavedRun()
    if (!saved?.run_id) return
    let run
    try {
      run = await api.run(saved.run_id)
    } catch (problem) {
      if (!(problem instanceof ApiError) || problem.status !== 404) throw problem
      setSession(null)
      return
    }
    const [topology, { results }, { reports }, risks] = await Promise.all([
      api.topology(run.topology_version), api.results(run.run_id), api.reports(run.run_id), loadRisks(run.topology_version),
    ])
    const restored = { ...emptyRecords, run, topology, results, risks, report: reports.at(-1) ?? null,
      findings: saved.findings || [], plan: saved.plan ?? null,
      incident: saved.incident ?? saved.incidents?.at(-1) ?? null }
    setSession({ ...restored, path: await verifiedPath(restored) })
  }), [perform])

  useEffect(() => {
    if (active && connection === 'idle') connect()
  }, [active, connection, connect])

  const next = NEXT_STEP[session?.run.stage]

  const importRun = (topology, scanTraffic = false) => perform(async () => {
    const run = await api.importTopology(topology)
    const imported = { ...emptyRecords, run, topology, risks: await loadRisks(run.topology_version), path: [] }
    setSession(imported)
    saveRun(imported)
    if (scanTraffic) {
      setPendingStep('scan')
      const { findings } = await api.scan(run)
      const scanned = { ...imported, findings, run: await api.run(run.run_id) }
      saveRun(scanned)
      setSession(scanned)
      return scanned
    }
    return imported
  })

  return {
    session, error, connection, busy, pendingStep, next, connect,
    newRun: () => importRun(exampleTopology),
    customRun: (topology) => importRun(topology, true),
    // Import without starting an assessment, so the platform can show the
    // connection as "Not assessed" before the operator runs the scan.
    importOnly: (topology) => importRun(topology, false),
    checkKeys: () => perform(async () => {
      if (!session) return
      const { providers } = await api.keyStatus(session.run.run_id)
      setSession((current) => ({ ...current, key_providers: providers }))
    }),
    // Runs up to `steps` backend steps in order, so one console stage can chain several
    // (Protect = protect + retest). Stops early when the next step needs a target it lacks.
    // Runs backend steps in order. `onStep(stepId, session)` fires after each
    // request so the platform can show real phase transitions in a job panel.
    advance: (target, steps = 1, onStep) => perform(async () => {
      let current = session
      for (let index = 0; index < steps; index += 1) {
        const step = NEXT_STEP[current?.run.stage]
        if (!step || (step.id === 'incident' && !target)) break
        setPendingStep(step.id)
        let changed
        try {
          changed = { ...current, ...await advanceRun(current, step.id, target) }
        } catch (problem) {
          const state = await api.run(current.run.run_id).catch(() => null)
          const results = await api.results(current.run.run_id).catch(() => null)
          if (state) setSession({ ...current, run: state, results: results?.results || current.results })
          throw problem
        }
        current = { ...changed, run: await api.run(current.run.run_id) }
        saveRun(current)
        // Awaited so the platform can pace the visible phase transition before
        // the next backend step is issued (lets the operator follow each subtask).
        await onStep?.(step.id, current)
        if (index + 1 < steps) setSession(current)
      }
      const final = { ...current, path: await verifiedPath(current) }
      setSession(final)
      return final
    }),
  }
}
