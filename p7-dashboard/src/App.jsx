import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { DeviceInspector } from './components/DeviceInspector'
import { LabResults } from './components/LabResults'
import { SessionNote, TopBar } from './components/TopBar'
import { SpaceMap } from './components/SpaceMap'
import { TransmissionTimeline } from './components/TransmissionTimeline'
import { links, nodes } from './data/topology'
import { demoScene, requestLabDemo } from './lib/lab'

const preview = { nodes, links, path: [], affected: null, log: [] }

function App() {
  const [selectedId, setSelectedId] = useState('orbit-01')
  const [packet, setPacket] = useState(null)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [scenario, setScenario] = useState('gateway_quarantined')
  const requestRef = useRef(null)
  const animationRef = useRef(null)

  const scene = useMemo(() => result ? demoScene(result) : preview, [result])
  const sourceId = scene.path[0] || scene.nodes.find((node) => node.type === 'satellite')?.id
  const selectedNode = scene.nodes.find((node) => node.id === selectedId) || scene.nodes[0]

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
      setResult(response)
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
      if (event.key.toLowerCase() === 's' && !event.metaKey && !event.ctrlKey && !event.repeat) startRun()
      if (event.key === 'Escape') setSelectedId(sourceId)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [sourceId, startRun])

  return (
    <div className="relative min-h-screen text-space-text">
      <div className="app-bg" aria-hidden="true" />
      <TopBar
        busy={busy}
        run={result?.run}
        scenario={scenario}
        onScenarioChange={setScenario}
        onRun={startRun}
        onFocusIncident={scene.affected ? () => setSelectedId(scene.affected.id) : null}
        onReplay={scene.path.length > 1 ? () => replayDelivery(scene.path) : null}
      />

      {error && (
        <div className="relative mx-auto max-w-[1680px] px-5 pt-5 sm:px-8 lg:px-10" role="alert">
          <p className="rounded border border-space-coral/30 bg-space-void px-4 py-3 text-sm text-space-coral">{error}</p>
        </div>
      )}

      <main className="mx-auto grid max-w-[1680px] gap-5 px-5 py-6 sm:px-8 sm:py-8 lg:grid-cols-[minmax(0,1fr)_360px] lg:px-10 lg:py-9">
        <section className="min-w-0">
          <div className="mb-5 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div className="max-w-[640px]">
              <span className="kicker">{result ? 'Recorded lab topology' : 'Fictional topology preview'}</span>
              <h1 className="mt-3 font-display text-[clamp(1.9rem,3.4vw,3.3rem)] font-semibold leading-[1.04] tracking-[-0.02em] text-space-text">
                Satellite <span className="text-space-teal">recovery lab</span>
              </h1>
              <p className="mt-3 max-w-[560px] text-[13.5px] leading-6 text-space-muted">
                {result ? 'Inspect the incident and the delivery evidence recorded by the lab.'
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
              <p><span className="text-space-muted">ESC</span> FOCUS SOURCE · <span className="text-space-muted">S</span> RUN LAB</p>
            </div>
          </div>
        </section>

        {selectedNode && <DeviceInspector
          node={selectedNode} affected={scene.affected} log={scene.log}
          onSelectSource={sourceId ? () => setSelectedId(sourceId) : null}
        />}
      </main>

      {result && <LabResults run={result} />}
      <TransmissionTimeline busy={busy} result={result} />
    </div>
  )
}

export default App
