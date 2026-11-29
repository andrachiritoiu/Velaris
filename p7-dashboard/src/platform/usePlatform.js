import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../lib/api'
import { useStagedLab } from '../lib/stagedLab'
import { assessmentSummary, buildEvents } from './status'
import demoTopology from '../../../fixtures/topology_p1_demo.json'

const JOBS_KEY = 'orbitalshield.platform.jobs'
const HISTORY_KEY = 'orbitalshield.platform.assessments'
const SELECTION_KEY = 'orbitalshield.platform.selection'
export const DEMO_VERSION = demoTopology.topology_version

const uid = () => (globalThis.crypto?.randomUUID?.() || `job-${Date.now()}-${Math.random().toString(36).slice(2)}`)
const read = (key, fallback) => {
  try {
    const raw = window.localStorage.getItem(key)
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}
const write = (key, value) => {
  try { window.localStorage.setItem(key, JSON.stringify(value)) } catch { /* storage is optional */ }
}

const EXPECTED = {
  scan: 'detected',
  protect: 'protected',
  retest: 'retested',
  incident: 'incident',
  optimize: 'planned',
  execute: 'recovered',
  validate: 'validated',
  report: 'reported',
}

export function usePlatform() {
  const workflow = useStagedLab(true)
  const { session } = workflow
  const runId = session?.run?.run_id || null

  const [jobsByRun, setJobsByRun] = useState(() => read(JOBS_KEY, {}))
  const [assessments, setAssessments] = useState(() => read(HISTORY_KEY, []))
  const [selection, setSelectionState] = useState(() => read(SELECTION_KEY, null))
  const [providers, setProviders] = useState(null)
  const [qkd, setQkd] = useState({ status: null, metrics: null, audit: null })
  const [securityReport, setSecurityReport] = useState(null)
  const [operationError, setOperationError] = useState('')

  // Visible pacing between real job subtasks so the operator can follow each
  // phase transition instead of it flashing past. This is UI cadence only — it
  // never fabricates progress, percentages or durations; the phases and their
  // outcomes still come from the real backend steps.
  const STEP_DWELL_MS = 700
  const mounted = useRef(true)
  const paceTimers = useRef(new Set())
  useEffect(() => {
    mounted.current = true
    // Clear any outstanding pacing timers on unmount (or StrictMode re-run) so
    // nothing leaks or fires after the component is gone.
    return () => {
      mounted.current = false
      for (const id of paceTimers.current) window.clearTimeout(id)
      paceTimers.current.clear()
    }
  }, [])
  const pace = useCallback((ms = STEP_DWELL_MS) => new Promise((resolve) => {
    if (!mounted.current) { resolve(); return }
    const id = window.setTimeout(() => {
      paceTimers.current.delete(id)
      resolve()
    }, ms)
    paceTimers.current.add(id)
  }), [])

  const jobs = useMemo(() => jobsByRun[runId] || [], [jobsByRun, runId])
  const allJobs = useMemo(() => Object.entries(jobsByRun)
    .flatMap(([id, list]) => (list || []).map((job) => ({ ...job, runId: id })))
    .sort((a, b) => new Date(b.startedAt).getTime() - new Date(a.startedAt).getTime()), [jobsByRun])
  const activeJob = useMemo(() => jobs.find((job) => job.status === 'running') || null, [jobs])

  useEffect(() => { write(JOBS_KEY, jobsByRun) }, [jobsByRun])
  useEffect(() => { write(HISTORY_KEY, assessments) }, [assessments])
  useEffect(() => { write(SELECTION_KEY, selection) }, [selection])

  // A synchronous request cannot survive a page reload. Any job persisted as
  // running from a previous session is marked interrupted rather than shown as
  // active forever.
  useEffect(() => {
    setJobsByRun((current) => {
      let changed = false
      const next = {}
      for (const [id, list] of Object.entries(current)) {
        next[id] = (list || []).map((job) => {
          if (job.status !== 'running') return job
          changed = true
          return {
            ...job,
            status: 'failed',
            error: 'Interrupted by a page reload. Re-run the operation.',
            completedAt: new Date().toISOString(),
            phases: (job.phases || []).map((phase) => ({
              ...phase,
              status: phase.status === 'running' ? 'failed' : phase.status === 'pending' ? 'skipped' : phase.status,
            })),
          }
        })
      }
      return changed ? next : current
    })
  }, [])

  const setSelection = useCallback((value) => setSelectionState(value), [])
  const clearSelection = useCallback(() => setSelectionState(null), [])

  const patchJobs = useCallback((updater) => {
    if (!runId) return
    setJobsByRun((current) => ({ ...current, [runId]: updater(current[runId] || []) }))
  }, [runId])

  const refreshProviders = useCallback(async (id = runId) => {
    if (!id) {
      setProviders(null)
      setQkd({ status: null, metrics: null, audit: null })
      setSecurityReport(null)
      return
    }
    const [keys, status, metrics, audit, report] = await Promise.all([
      api.keyStatus(id).catch(() => null),
      api.qkdStatus().catch(() => null),
      api.qkdMetrics().catch(() => null),
      api.qkdAudit().catch(() => null),
      api.securityReport(id).catch(() => null),
    ])
    setProviders(keys?.providers || null)
    setQkd({ status, metrics, audit })
    setSecurityReport(report)
  }, [runId])

  useEffect(() => { refreshProviders(runId) }, [runId, refreshProviders])

  const recordAssessment = useCallback((final) => {
    if (!final?.run) return
    const summary = assessmentSummary(final)
    const entry = {
      id: `assess-${final.run.run_id}`,
      runId: final.run.run_id,
      topologyVersion: final.run.topology_version,
      timestamp: new Date().toISOString(),
      status: 'completed',
      routes: final.topology?.routes?.length || 0,
      findings: summary?.findings || 0,
      critical: summary?.critical || 0,
      warnings: summary?.warnings || 0,
      passed: summary?.passed || 0,
      failed: summary?.failed || 0,
    }
    setAssessments((current) => [entry, ...current.filter((item) => item.id !== entry.id)].slice(0, 50))
  }, [])

  const runOperation = useCallback(async ({ type, label, connectionId, steps, target, expect }) => {
    if (!runId) {
      setOperationError('Import infrastructure before running an operation.')
      return null
    }
    if (workflow.busy || activeJob) {
      setOperationError('Another operation is already running. Wait for it to finish.')
      return null
    }
    if (!steps?.length) return null
    setOperationError('')
    const job = {
      id: uid(), type, label, connectionId: connectionId || null,
      phases: steps.map((id, index) => ({ id, status: index === 0 ? 'running' : 'pending' })),
      status: 'running', startedAt: new Date().toISOString(), completedAt: null, error: null,
    }
    let activeStep = steps[0]
    patchJobs((list) => [job, ...list].slice(0, 60))

    const markStep = async (stepId) => {
      // Hold the just-finished subtask in its visible "running" state for a beat
      // before advancing, so each step is perceptible even when the backend
      // responds instantly.
      await pace()
      patchJobs((list) => list.map((item) => {
        if (item.id !== job.id) return item
        const index = item.phases.findIndex((phase) => phase.id === stepId)
        if (index < 0) return item
        activeStep = steps[index + 1] || stepId
        return {
          ...item,
          phases: item.phases.map((phase, i) => ({
            ...phase,
            status: i <= index ? 'completed' : i === index + 1 ? 'running' : 'pending',
          })),
        }
      }))
    }
    const finish = (patch) => {
      patchJobs((list) => list.map((item) => (item.id === job.id ? { ...item, completedAt: new Date().toISOString(), ...patch } : item)))
      refreshProviders(runId)
    }
    const fail = (message) => {
      const failedAt = steps.indexOf(activeStep)
      finish({
        status: 'failed',
        error: message,
        phases: job.phases.map((phase, index) => ({
          ...phase,
          status: index < failedAt ? 'completed' : index === failedAt ? 'failed' : 'skipped',
        })),
      })
      setOperationError(message)
    }

    let final
    try {
      final = await workflow.advance(target || null, steps.length, markStep)
    } catch (problem) {
      fail(problem?.message || 'The backend rejected the operation.')
      return null
    }
    if (!final?.run) {
      fail('The backend rejected the operation. Check the error banner for the exact reason.')
      return null
    }
    if (expect && final.run.stage !== expect) {
      fail(`The operation stopped before the run reached "${expect}" (current stage: ${final.run.stage}).`)
      return null
    }
    finish({ status: 'completed', phases: steps.map((id) => ({ id, status: 'completed' })) })
    if (type === 'assessment') recordAssessment(final)
    return final
  }, [runId, workflow, activeJob, patchJobs, refreshProviders, recordAssessment, pace])

  const loadDemo = useCallback(async () => {
    setOperationError('')
    const imported = await workflow.newRun()
    if (!imported) setOperationError('The demo network could not be imported. Check the backend connection.')
    return imported || null
  }, [workflow])

  const importTopology = useCallback(async (topology) => {
    setOperationError('')
    const imported = await workflow.importOnly(topology)
    if (!imported) setOperationError('The infrastructure could not be imported. Check the file and the backend connection.')
    return imported || null
  }, [workflow])

  // A re-assessment is a new run: import the same topology and scan it in one
  // backend sequence, then record the new assessment in local history.
  const reassessWith = useCallback(async (topology) => {
    setOperationError('')
    const scanned = await workflow.customRun(topology)
    if (!scanned?.run) {
      setOperationError('The new assessment run could not be started.')
      return null
    }
    recordAssessment(scanned)
    refreshProviders(scanned.run.run_id)
    return scanned
  }, [workflow, recordAssessment, refreshProviders])

  const assess = useCallback((route) => runOperation({
    type: 'assessment',
    label: route ? `Security assessment · ${route.id}` : 'Security assessment',
    connectionId: route?.id,
    steps: ['scan'],
    expect: EXPECTED.scan,
  }), [runOperation])

  const protect = useCallback((route) => {
    const steps = session?.run?.stage === 'protected' ? ['retest'] : ['protect', 'retest']
    return runOperation({
      type: 'protection',
      label: route ? `Quantum-safe protection · ${route.id}` : 'Quantum-safe protection',
      connectionId: route?.id,
      steps,
      expect: EXPECTED.retest,
    })
  }, [runOperation, session?.run?.stage])

  const injectIncident = useCallback((target) => runOperation({
    type: 'incident',
    label: `Incident · ${target.type.replaceAll('_', ' ')} · ${target.id}`,
    steps: ['incident'],
    target,
    expect: EXPECTED.incident,
  }), [runOperation])

  const planRecovery = useCallback(() => runOperation({
    type: 'recovery', label: 'Plan recovery', steps: ['optimize'], expect: EXPECTED.optimize,
  }), [runOperation])

  const executeRecovery = useCallback(() => runOperation({
    type: 'recovery', label: 'Execute recovery plan', steps: ['execute'], expect: EXPECTED.execute,
  }), [runOperation])

  const validateRecovery = useCallback(() => runOperation({
    type: 'validation', label: 'Validate recovered delivery', steps: ['validate'], expect: EXPECTED.validate,
  }), [runOperation])

  const generateReport = useCallback(() => runOperation({
    type: 'report', label: 'Generate operational report', steps: ['report'], expect: EXPECTED.report,
  }), [runOperation])

  const events = useMemo(() => buildEvents(session, jobs), [session, jobs])
  const isDemo = Boolean(session?.topology && session.topology.topology_version === DEMO_VERSION)

  return {
    ...workflow,
    runId,
    jobs,
    allJobs,
    activeJob,
    assessments,
    selection,
    setSelection,
    clearSelection,
    providers,
    qkd,
    securityReport,
    events,
    operationError,
    isDemo,
    loadDemo,
    importTopology,
    reassessWith,
    assess,
    protect,
    injectIncident,
    planRecovery,
    executeRecovery,
    validateRecovery,
    generateReport,
    refreshProviders,
    clearOperationError: () => setOperationError(''),
  }
}
