import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { DeviceInspector } from './components/DeviceInspector'
import { LabResults } from './components/LabResults'
import { ResponseBrief } from './components/ResponseBrief'
import { SessionNote, TopBar } from './components/TopBar'
import { SpaceMap } from './components/SpaceMap'
import { TransmissionTimeline } from './components/TransmissionTimeline'
import { TopologyBuilder } from './components/TopologyBuilder'
import { links, nodes } from './data/topology'
import { demoScene, label, requestLabDemo } from './lib/lab'
import { useStagedLab } from './lib/stagedLab'
import { buildScene } from './lib/topologyLayout'
import { api } from './lib/api'
import { QkdPanel } from './components/QkdPanel'
import { SecurityReport } from './components/SecurityReport'
import { CryptoBenchmark } from './components/CryptoBenchmark'

const preview = { nodes, links, path: [], affected: null, log: [] }

function StepActions({ workflow, target, onReplay, onBuild, builderOpen }) {
  const { busy, connection, session, next } = workflow
  if (connection !== 'online') {
    return <button className="btn" type="button" disabled={busy} onClick={workflow.connect}>{busy ? 'Connecting…' : 'Connect'}</button>
  }
  return (
    <>
      <button className={`btn ${session ? '' : 'btn--teal'}`} type="button" disabled={busy} onClick={workflow.newRun}>
        {session ? 'New example run' : 'Import example'}
      </button>
      <button className="btn" type="button" disabled={busy} aria-expanded={builderOpen} aria-controls="topology-builder"
        onClick={onBuild}>Build topology</button>
      {next && (
        <button className="btn btn--teal" type="button" onClick={() => workflow.advance(target)}
          disabled={busy || session?.run.status === 'running' || (next.id === 'incident' && !target)}>
          {busy ? 'Working…' : next.id === 'incident' && target ? `${next.label} · ${target.id}` : next.label}
        </button>
      )}
      {session && <button className="btn" type="button" disabled={busy} onClick={workflow.checkKeys}>Key status</button>}
      {onReplay && <button className="btn btn--violet" type="button" onClick={onReplay}>Replay delivery</button>}
    </>
  )
}

function App() {
  const [mode, setMode] = useState('demo')
  const [selectedId, setSelectedId] = useState('orbit-01')
  const [packet, setPacket] = useState(null)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [scenario, setScenario] = useState('gateway_quarantined')
  const [builderOpen, setBuilderOpen] = useState(false)
  const requestRef = useRef(null)
  const animationRef = useRef(null)

  const manual = mode === 'manual'
  const workflow = useStagedLab(manual)
  const session = workflow.session
  const recorded = manual ? session : result
  const custom = manual && Boolean(session?.run.topology_version.startsWith('custom-'))
  const scene = useMemo(() => {
    if (!manual) return result ? demoScene(result) : preview
    if (!session) return preview
    return {
      ...buildScene(session.topology, session.incident), path: session.path,
      log: session.results.slice(-4).map((item) => ({
        time: item.completed_at?.slice(11, 19) || '', tag: label(item.verdict), text: item.test_name,
        tone: item.verdict === 'pass' ? 'cyan' : 'amber',
      })),
    }
  }, [manual, result, session])
  const sourceId = scene.path[0] || scene.nodes.find((node) => node.type === 'satellite')?.id
  const selectedNode = scene.nodes.find((node) => node.id === selectedId) || scene.nodes[0]
  const incidentNode = ['satellite', 'gateway'].includes(selectedNode?.kind)
    ? selectedNode : scene.nodes.find((node) => node.kind === 'satellite')
  const target = incidentNode ? {
    id: incidentNode.address, type: incidentNode.kind === 'gateway' ? 'gateway_quarantined' : 'satellite_loss',
  } : null

  const replayDelivery = useCallback((path) => {
    window.cancelAnimationFrame(animationRef.current)
    if (path.length < 2 || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setPacket(null)
      return
    }
    const segments = path.length - 1
    const started = performance.now()
    const tick = (now) => {
      const progress = (now - started) / 650
      if (progress >= segments) {
        setPacket(null)
        animationRef.current = null
        return
      }
      const edge = Math.floor(progress)
      setPacket({ edge, progress: progress - edge })
      animationRef.current = window.requestAnimationFrame(tick)
    }
    animationRef.current = window.requestAnimationFrame(tick)
  }, [])

  const startRun = useCallback(async () => {
    if (requestRef.current) return
    const request = new AbortController()
    requestRef.current = request
    window.cancelAnimationFrame(animationRef.current)
    setBusy(true)
    setResult(null)
    setError('')
    setPacket(null)
    try {
      const response = await requestLabDemo(request.signal, scenario)
      if (request.signal.aborted) return
      const observed = demoScene(response)
      const risks = await api.risks().then(({ findings }) => findings).catch(() => [])
      if (request.signal.aborted) return
      setResult({ ...response, risks })
      setSelectedId(observed.path[0] || observed.nodes[0]?.id)
      replayDelivery(observed.path)
    } catch (problem) {
      if (!request.signal.aborted) setError(problem.message)
    } finally {
      if (requestRef.current === request) {
        requestRef.current = null
        setBusy(false)
      }
    }
  }, [replayDelivery, scenario])

  useEffect(() => () => {
    const request = requestRef.current
    requestRef.current = null
    request?.abort()
    window.cancelAnimationFrame(animationRef.current)
  }, [])

  useEffect(() => {
    const onKeyDown = (event) => {
      if (!manual && event.key.toLowerCase() === 's' && !event.metaKey && !event.ctrlKey && !event.repeat) startRun()
      if (event.key === 'Escape') setSelectedId(sourceId)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [manual, sourceId, startRun])

  const changeMode = (next) => {
    if (next === mode) return
    window.cancelAnimationFrame(animationRef.current)
    setPacket(null)
    setSelectedId(null)
    setBuilderOpen(false)
    setMode(next)
  }
  const onReplay = scene.path.length > 1 ? () => replayDelivery(scene.path) : null
  const combinedError = manual ? workflow.error : error
  const modeControls = (
    <div className="flex flex-wrap gap-1" role="group" aria-label="Lab mode">
      <button className={`btn ${!manual ? 'btn--active' : ''}`} type="button" aria-pressed={!manual} disabled={workflow.busy} onClick={() => changeMode('demo')}>Full demo</button>
      <button className={`btn ${manual ? 'btn--active' : ''}`} type="button" aria-pressed={manual} disabled={busy} onClick={() => changeMode('manual')}>Step by step</button>
    </div>
  )

  return (
    <div className="relative min-h-screen text-space-text">
      <div className="app-bg" aria-hidden="true" />
      <TopBar
        busy={manual ? workflow.busy : busy}
        run={recorded?.run}
        modeControls={modeControls}
        connection={manual ? workflow.connection : null}
        scenario={scenario}
        onScenarioChange={setScenario}
        onRun={startRun}
        onFocusIncident={scene.affected ? () => setSelectedId(scene.affected.id) : null}
        onReplay={onReplay}
      >
        {manual && <StepActions workflow={workflow} target={target} onReplay={onReplay}
          builderOpen={builderOpen} onBuild={() => setBuilderOpen((open) => !open)} />}
      </TopBar>

      {combinedError && (
        <div className="relative mx-auto max-w-[1680px] px-5 pt-5 sm:px-8 lg:px-10" role="alert">
          <p className="rounded border border-space-coral/30 bg-space-void px-4 py-3 text-sm text-space-coral">{combinedError}</p>
        </div>
      )}

      <TopologyBuilder busy={workflow.busy} hidden={!manual || !builderOpen} onImport={workflow.customRun}
        onClose={() => setBuilderOpen(false)} />

      {custom && !builderOpen && <LabResults run={recorded} />}

      <main className="mx-auto grid max-w-[1680px] gap-5 px-5 py-6 sm:px-8 sm:py-8 lg:grid-cols-[minmax(0,1fr)_360px] lg:px-10 lg:py-9">
        <section className="min-w-0">
          <div className="mb-5 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div className="max-w-[640px]">
              <span className="kicker">{recorded ? 'Recorded lab topology' : 'Fictional topology preview'}</span>
              <h1 className="mt-3 font-display text-[clamp(1.9rem,3.4vw,3.3rem)] font-semibold leading-[1.04] tracking-[-0.02em] text-space-text">
                Satellite <span className="text-space-teal">recovery lab</span>
              </h1>
              <p className="mt-3 max-w-[560px] text-[13.5px] leading-6 text-space-muted">
                {manual ? 'Import the example or build your own topology. Select a gateway or satellite to target a simulated incident.'
                  : recorded ? 'Inspect the incident and the delivery evidence recorded by the lab.'
                    : 'Run the simulation to trace a fictional satellite link from plaintext detection through encrypted recovery.'}
              </p>
            </div>
            <SessionNote affected={scene.affected} />
          </div>

          <div className="stage panel--notch relative min-h-[560px] shadow-panel sm:min-h-[640px]">
            <SpaceMap
              selectedId={selectedNode?.id} affectedId={scene.affected?.id} nodes={scene.nodes}
              links={scene.links} path={scene.path} packet={packet} onSelect={setSelectedId}
            />
            <span className="corner corner--tl" />
            <span className="corner corner--tr" />
            <span className="corner corner--bl" />
            <span className="corner corner--br" />
            <div className="scanline" aria-hidden="true" />

            <div className="pointer-events-none absolute left-6 top-6 z-[4] flex flex-wrap items-center gap-x-4 gap-y-1.5">
              <span className="hud-chip"><b>{scene.nodes.length}</b> DEVICES</span>
              <span className="hud-chip text-space-edge">/</span>
              <span className="hud-chip"><b>{scene.links.length}</b> LINKS</span>
            </div>
            <div className="pointer-events-none absolute bottom-6 left-6 z-[4] flex flex-wrap gap-x-4 gap-y-2 font-mono text-[9px] tracking-[0.08em] text-space-muted">
              <span className="inline-flex items-center gap-2"><i className="legend-dot" style={{ background: '#4fe3c7' }} /> SATELLITE</span>
              <span className="inline-flex items-center gap-2"><i className="legend-dot" style={{ background: '#6ea8ff' }} /> GROUND</span>
              <span className="inline-flex items-center gap-2"><i className="legend-dot" style={{ background: '#ffb15c' }} /> SERVICE</span>
              {scene.path.length > 1 && <span className="inline-flex items-center gap-2"><i className="legend-line" style={{ background: '#4fe3c7' }} /> VERIFIED DELIVERY</span>}
            </div>
            <div className="pointer-events-none absolute bottom-6 right-6 z-[4] hidden text-right font-mono text-[9px] leading-5 tracking-[0.08em] text-space-dim sm:block">
              <p>CLICK A DEVICE TO INSPECT</p>
              <p><span className="text-space-muted">ESC</span> FOCUS SOURCE{!manual && <> · <span className="text-space-muted">S</span> RUN LAB</>}</p>
            </div>
          </div>
        </section>

        {selectedNode && <DeviceInspector
          node={selectedNode} affected={scene.affected} log={scene.log}
          plan={manual ? session?.plan : null} risks={recorded?.risks}
          onSelectSource={sourceId ? () => setSelectedId(sourceId) : null}
        />}
      </main>

      {recorded && !custom && <LabResults run={recorded} />}
      {recorded?.run.run_id && !builderOpen && <SecurityReport runId={recorded.run.run_id} refreshKey={recorded.run.stage} />}
      {recorded?.run.stage && recorded.run.stage !== 'imported' && !builderOpen && (
        <ResponseBrief key={`${recorded.run.run_id}:${recorded.run.stage}:${recorded.run.status}`} runId={recorded.run.run_id} />
      )}
      {!builderOpen && <CryptoBenchmark />}
      {!custom && <QkdPanel refreshKey={recorded?.run?.stage} />}
      <TransmissionTimeline busy={manual ? workflow.busy : busy} result={recorded} />
    </div>
  )
}

export default App
