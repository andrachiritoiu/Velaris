import { useEffect, useMemo, useState } from 'react'
import { LabResults } from './components/LabResults'
import { ResponseBrief } from './components/ResponseBrief'
import { TransmissionTimeline } from './components/TransmissionTimeline'
import { TopologyBuilder } from './components/TopologyBuilder'
import { QkdPanel } from './components/QkdPanel'
import { SecurityReport } from './components/SecurityReport'
import { CryptoBenchmark } from './components/CryptoBenchmark'
import { useStagedLab } from './lib/stagedLab'
import { brokenNode, breakImpact, lastResultId, missionState, routeStates } from './console/mission'
import { DiagramLegend, edges, NetworkDiagram, STROKE, topologyNode } from './console/NetworkDiagram'
import { SpaceMap } from './components/SpaceMap'
import { buildScene } from './lib/topologyLayout'
import { StageCard } from './console/StageCard'
import { Stepper } from './console/Stepper'

// Evidence tabs unlock as the mission reaches the stage that produces their data.
const EVIDENCE = [
  { id: 'findings', label: 'Findings', from: 1 },
  { id: 'report', label: 'Security report', from: 1 },
  { id: 'qkd', label: 'Quantum keys', from: 2 },
  { id: 'brief', label: 'SOC brief', from: 3 },
  { id: 'timeline', label: 'Timeline', from: 0 },
  { id: 'crypto', label: 'Crypto benchmark', from: 0 },
]

function Mark() {
  return (
    <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
      <circle cx="13" cy="13" r="11" fill="none" stroke="#FFC85C" strokeWidth="1.6" />
      <circle cx="13" cy="13" r="4" fill="#FF653F" />
    </svg>
  )
}

function App() {
  const workflow = useStagedLab(true)
  const { session } = workflow
  const [builderOpen, setBuilderOpen] = useState(false)
  const [target, setTarget] = useState(null)
  const [hovered, setHovered] = useState(null)
  const [highlight, setHighlight] = useState(null)
  const [device, setDevice] = useState(null)
  const [tab, setTab] = useState('findings')
  const [view, setView] = useState(() => (window.localStorage.getItem('orbitalshield.view') === 'globe' ? 'globe' : 'graph'))
  const chooseView = (next) => {
    setView(next)
    try { window.localStorage.setItem('orbitalshield.view', next) } catch { /* view choice is optional */ }
  }

  const mission = missionState(session?.run)
  const stageId = mission.stage?.id
  const states = useMemo(() => routeStates(session), [session])
  const broken = brokenNode(session?.incident)
  const resultId = lastResultId(session?.run)

  const lostClients = useMemo(() => {
    if (!session || !broken) return null
    const lost = new Set(breakImpact(session, broken)?.clients)
    for (const a of session.plan?.allocations || []) if (session.run.stage !== 'incident' && session.run.stage !== 'planned') lost.delete(a.client_id)
    return lost
  }, [session, broken])
  const unservedClients = useMemo(() => {
    if (!session?.plan) return null
    const served = new Set(session.plan.allocations.map((a) => a.client_id))
    return new Set(session.topology.clients.filter((c) => !served.has(c.id)).map((c) => c.id))
  }, [session])

  // The globe draws the same run: same node ids, and each link takes the graph view's colour.
  const globe = useMemo(() => {
    if (!session || view !== 'globe') return null
    const scene = buildScene(session.topology, session.incident)
    const brokenId = broken ? `${broken.kind}:${broken.id}` : null
    const linkTones = new Map(edges(session.topology, states, brokenId).map((edge) => {
      const style = STROKE[edge.state] || STROKE.idle
      return [`${edge.from}|${edge.to}`, { color: edge.state === 'idle' ? '#A59CFF' : style.stroke, opacity: edge.state === 'idle' ? 0.35 : edge.state === 'down' ? 0.25 : 0.95 }]
    }))
    return { ...scene, linkTones }
  }, [session, view, states, broken])

  // Hovering a breakable device during Break previews which routes it would take down.
  const previewRoutes = stageId === 'break' && !target && hovered && ['satellite', 'gateway'].includes(hovered.kind)
    ? new Set(breakImpact(session, { kind: hovered.kind, id: hovered.ref })?.routes) : null
  const targetRoutes = stageId === 'break' && target ? new Set(breakImpact(session, target)?.routes) : null
  const lit = highlight ? new Set(highlight) : previewRoutes || targetRoutes

  useEffect(() => { setTarget(null); setDevice(null) }, [session?.run.run_id, session?.run.stage])
  useEffect(() => {
    const onKey = (event) => { if (event.key === 'Escape') { setDevice(null); setTarget(null) } }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const selectNode = (node) => {
    if (stageId === 'break' && (node.kind === 'satellite' || node.kind === 'gateway')) {
      setTarget((current) => current?.id === node.ref ? null : { kind: node.kind, id: node.ref })
      return
    }
    setDevice((current) => current?.id === node.id ? null : node)
  }

  const advance = () => {
    const incident = target ? { id: target.id, type: target.kind === 'gateway' ? 'gateway_quarantined' : 'satellite_loss' } : null
    workflow.advance(incident, mission.steps)
  }

  const startBuild = () => setBuilderOpen(true)
  const importCustom = async (topology) => {
    const ok = await workflow.customRun(topology)
    if (ok) setBuilderOpen(false)
    return ok
  }

  const unlocked = (entry) => entry.from <= Math.max(0, mission.index) || (session?.run.stage === 'reported')
  const activeTab = EVIDENCE.find((entry) => entry.id === tab && unlocked(entry)) ? tab : 'timeline'

  return (
    <div className="relative min-h-screen text-space-text">
      <div className="app-bg" aria-hidden="true" />
      <header className="border-b border-space-line">
        <div className="mx-auto flex max-w-[1480px] flex-wrap items-center gap-x-8 gap-y-3 px-5 py-3.5 sm:px-8">
          <a href="/" className="flex items-center gap-2.5 text-[16px] font-semibold text-space-text">
            <Mark />OrbitalShield<span className="font-normal text-space-dim">Lab</span>
          </a>
          <Stepper index={session ? mission.index : -1} />
          <span className="ml-auto flex items-center gap-2 text-[13px] text-space-muted">
            <span className="status-dot" style={{ color: workflow.connection === 'offline' ? '#FF653F' : workflow.busy ? '#FF9C6E' : '#FFC85C' }} />
            {workflow.connection === 'offline' ? 'Offline' : workflow.busy ? 'Working' : 'Connected'}
          </span>
        </div>
      </header>

      {workflow.error && (
        <div className="mx-auto max-w-[1480px] px-5 pt-5 sm:px-8" role="alert">
          <p className="rounded-xl border border-space-coral/60 bg-space-void px-4 py-3 text-[14px] text-space-text">
            <b className="font-semibold text-space-coral">That step failed.</b> {workflow.error}
          </p>
        </div>
      )}

      {builderOpen && (
        <div className="mx-auto max-w-[1480px] px-5 pt-6 sm:px-8">
          <TopologyBuilder busy={workflow.busy} hidden={false} onImport={importCustom} onClose={() => setBuilderOpen(false)} />
        </div>
      )}

      <main className="mx-auto grid max-w-[1480px] gap-5 px-5 py-6 sm:px-8 lg:grid-cols-[minmax(0,1fr)_380px]">
        <section className="stage min-w-0 p-4 sm:p-6 lg:self-start" aria-label="Network">
          {session && (
            <div className="mb-3 flex items-center justify-between gap-3">
              <div className="inline-flex rounded-full border border-space-edge p-0.5" role="group" aria-label="Network view">
                {[['graph', 'Graph'], ['globe', 'Globe']].map(([id, text]) => (
                  <button key={id} type="button" aria-pressed={view === id} onClick={() => chooseView(id)}
                    className={`rounded-full px-3.5 py-1 text-[13px] transition-colors duration-150 ${view === id ? 'bg-space-teal text-space-abyss' : 'text-space-muted hover:text-space-text'}`}>
                    {text}
                  </button>
                ))}
              </div>
              {view === 'globe' && <p className="text-[12px] text-space-dim">Drag to turn the globe. Locations are illustrative.</p>}
            </div>
          )}
          {session && view === 'globe' && globe ? (
            <>
              <div className="relative h-[520px] overflow-hidden rounded-xl">
                <SpaceMap nodes={globe.nodes} links={globe.links} path={session.path} linkTones={globe.linkTones}
                  selectedId={target ? `${target.kind}:${target.id}` : device?.id} affectedId={globe.affected?.id}
                  onSelect={(id) => { const node = topologyNode(session.topology, id); if (node) selectNode(node) }} />
              </div>
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-space-line pt-4">
                <DiagramLegend states={states} />
                <p className="text-[12px] text-space-dim">{stageId === 'break' ? 'Click a satellite or gateway to target it' : 'Click any device for details'}</p>
              </div>
            </>
          ) : session ? (
            <>
              <NetworkDiagram topology={session.topology} states={states} broken={broken}
                lostClients={lostClients} unservedClients={unservedClients} highlight={lit}
                selectedId={target ? `${target.kind}:${target.id}` : device?.id}
                targets={stageId === 'break'} onSelect={selectNode} onHover={setHovered} />
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-space-line pt-4">
                <DiagramLegend states={states} />
                <p className="text-[12px] text-space-dim">{stageId === 'break' ? 'Click a satellite or gateway to target it' : 'Click any device for details'}</p>
              </div>
            </>
          ) : (
            <div className="grid min-h-[420px] place-items-center text-center">
              <div className="max-w-sm">
                <p className="text-[18px] text-space-text">The network appears here.</p>
                <p className="mt-2 text-[14px] leading-relaxed text-space-muted">Satellites at the top, ground gateways and terminals in the middle, the clients who depend on them at the bottom.</p>
              </div>
            </div>
          )}
        </section>

        <aside className="panel p-5 sm:p-6 lg:sticky lg:top-6 lg:self-start" aria-label="Current step">
          <StageCard workflow={workflow} mission={mission} target={target} hovered={hovered}
            selectedDevice={device} onCloseDevice={() => setDevice(null)} onHighlight={setHighlight}
            onBuild={startBuild} onAdvance={advance} resultId={resultId} />
        </aside>
      </main>

      <section className="mx-auto max-w-[1480px] px-5 pb-16 sm:px-8" aria-label="Evidence">
        <h2 className="text-[20px] font-semibold">Evidence</h2>
        <div className="mt-3 flex flex-wrap gap-1.5 border-b border-space-line pb-3" role="tablist" aria-label="Evidence">
          {EVIDENCE.map((entry) => {
            const open = unlocked(entry)
            return (
              <button key={entry.id} type="button" role="tab" aria-selected={activeTab === entry.id} disabled={!open}
                className={`qkd-tab ${activeTab === entry.id ? 'qkd-tab--active' : ''}`} onClick={() => setTab(entry.id)}>
                {entry.label}
              </button>
            )
          })}
        </div>
        <div role="tabpanel" className="evidence-panel">
          {activeTab === 'findings' && session && <LabResults run={session} />}
          {activeTab === 'report' && session && <SecurityReport runId={session.run.run_id} refreshKey={session.run.stage} />}
          {activeTab === 'qkd' && <QkdPanel refreshKey={session?.run.stage} />}
          {activeTab === 'brief' && session && <ResponseBrief key={`${session.run.run_id}:${session.run.stage}`} runId={session.run.run_id} />}
          {activeTab === 'timeline' && <TransmissionTimeline busy={workflow.busy} result={session} />}
          {activeTab === 'crypto' && <CryptoBenchmark />}
        </div>
      </section>
    </div>
  )
}

export default App
