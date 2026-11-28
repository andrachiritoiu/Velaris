import { useEffect, useRef, useState } from 'react'
import { DeviceInspector } from './components/DeviceInspector'
import { SessionNote, TopBar } from './components/TopBar'
import { SpaceMap } from './components/SpaceMap'
import { TransmissionTimeline } from './components/TransmissionTimeline'
import { initialLog, nodes, phaseDefinitions } from './data/topology'

function clock() {
  return new Date().toLocaleTimeString('en-GB', { hour12: false })
}

function App() {
  const [selectedId, setSelectedId] = useState('orbit-01')
  const [failure, setFailure] = useState(false)
  const [keyRotation, setKeyRotation] = useState(false)
  const [phase, setPhase] = useState('plain')
  const [packet, setPacket] = useState(null)
  const [log, setLog] = useState(initialLog)
  const [notice, setNotice] = useState('')
  const animationRef = useRef(null)
  const loggedPhases = useRef(new Set())
  const noticeTimer = useRef(null)

  const selectedNode = nodes.find((node) => node.id === selectedId) || nodes[0]
  const busy = Boolean(packet)

  const showNotice = (message) => {
    setNotice(message)
    window.clearTimeout(noticeTimer.current)
    noticeTimer.current = window.setTimeout(() => setNotice(''), 2600)
  }

  const appendLog = (tag, text, tone = 'muted') => {
    setLog((current) => [...current, { time: clock(), tag, text, tone }].slice(-8))
  }

  const updatePhase = (nextPhase) => {
    setPhase(nextPhase)
    if (!loggedPhases.current.has(nextPhase)) {
      loggedPhases.current.add(nextPhase)
      const event = phaseDefinitions.find((item) => item.id === nextPhase)
      if (event && nextPhase !== 'plain') appendLog(event.shortLabel, event.label, nextPhase === 'encrypt' ? 'amber' : 'cyan')
    }
  }

  const sendPayload = () => {
    if (busy) return
    loggedPhases.current = new Set(['plain'])
    setPhase('plain')
    setPacket({ edge: 0, progress: 0, phase: 'plain' })
    appendLog('Message', 'HELLO / 24 bytes staged at ORBIT-01', 'muted')
    showNotice('Test message is moving through the trusted route')

    const started = performance.now()
    const tick = (now) => {
      const elapsed = now - started
      const total = 4200
      if (elapsed >= total) {
        updatePhase('ack')
        setPacket(null)
        appendLog('Delivery', 'CIV-EMS accepted · integrity confirmed', 'cyan')
        showNotice('Delivery confirmed by CIV-EMS')
        animationRef.current = null
        return
      }

      let nextPhase = 'plain'
      let edge = 0
      let progress = 0
      if (elapsed < 700) {
        nextPhase = 'plain'
        progress = elapsed / 700
      } else if (elapsed < 1250) {
        nextPhase = 'auth'
        progress = 0.95
      } else if (elapsed < 2350) {
        nextPhase = 'encrypt'
        edge = 0
        progress = 0.95
      } else if (elapsed < 3300) {
        nextPhase = 'relay'
        edge = 1
        progress = (elapsed - 2350) / 950
      } else {
        nextPhase = 'ack'
        edge = 1
        progress = 0.82 + ((elapsed - 3300) / 900) * 0.18
      }
      updatePhase(nextPhase)
      setPacket({ edge, progress: Math.min(1, progress), phase: nextPhase })
      animationRef.current = window.requestAnimationFrame(tick)
    }
    animationRef.current = window.requestAnimationFrame(tick)
  }

  const toggleFailure = () => {
    setFailure((current) => {
      const next = !current
      if (next) {
        setSelectedId('west')
        appendLog('Containment', 'WEST-G3 isolated from new traffic', 'red')
        showNotice('WEST-G3 isolated; existing route remains observable')
      } else {
        appendLog('Restore', 'WEST-G3 trust boundary reopened', 'cyan')
        showNotice('WEST-G3 returned to the trusted topology')
      }
      return next
    })
  }

  const rotateKey = () => {
    setKeyRotation(true)
    appendLog('Key', 'Session key rotated · previous nonce retired', 'amber')
    showNotice('Session key rotated for the next message')
    window.setTimeout(() => setKeyRotation(false), 1100)
  }

  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key.toLowerCase() === 's' && !event.metaKey && !event.ctrlKey) sendPayload()
      if (event.key === 'Escape') setSelectedId('orbit-01')
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('keydown', onKeyDown)
      if (animationRef.current) window.cancelAnimationFrame(animationRef.current)
      window.clearTimeout(noticeTimer.current)
    }
  })

  return (
    <div className="min-h-screen bg-space-ink text-space-text">
      <TopBar busy={busy} failure={failure} onSend={sendPayload} onFailure={toggleFailure} onRekey={rotateKey} />

      <main className="mx-auto grid max-w-[1680px] gap-5 px-5 py-6 sm:px-8 sm:py-8 lg:grid-cols-[minmax(0,1fr)_350px] lg:px-10 lg:py-10">
        <section className="min-w-0">
          <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div className="max-w-[620px]">
              <p className="eyebrow">A readable model of trust</p>
              <h1 className="mt-3 max-w-[680px] font-display text-[clamp(2rem,4vw,4.2rem)] font-medium leading-[1.02] tracking-[-0.055em] text-space-text">Watch a secure message find its way home.</h1>
              <p className="mt-4 max-w-[560px] text-[14px] leading-6 text-space-muted sm:text-[15px]">The stars are devices, the lines are trust boundaries and the moving point is a real message path. Explore the topology, then make the system respond.</p>
            </div>
            <SessionNote failure={failure} />
          </div>

          <div className="space-stage relative min-h-[570px] overflow-hidden rounded-[26px] border border-white/[0.1] shadow-panel sm:min-h-[650px]">
            <SpaceMap selectedId={selectedId} failure={failure} packet={packet} onSelect={setSelectedId} />
            <div className="pointer-events-none absolute left-5 top-5 flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px] text-space-dim sm:left-7 sm:top-7">
              <span><b className="font-mono text-space-cyan">09</b> devices</span>
              <span className="text-white/20">·</span>
              <span><b className="font-mono text-space-cyan">11</b> links</span>
              <span className="text-white/20">·</span>
              <span>Drag to rotate</span>
            </div>
            <div className="pointer-events-none absolute bottom-5 left-5 flex flex-wrap gap-x-4 gap-y-2 text-[10px] text-space-muted sm:bottom-7 sm:left-7">
              <span className="inline-flex items-center gap-2"><i className="legend-dot bg-space-cyan" /> source</span>
              <span className="inline-flex items-center gap-2"><i className="legend-dot bg-space-blue" /> relay</span>
              <span className="inline-flex items-center gap-2"><i className="legend-dot bg-space-amber" /> destination</span>
              <span className="inline-flex items-center gap-2"><i className="legend-line bg-space-cyan" /> trusted route</span>
            </div>
            <div className="pointer-events-none absolute bottom-5 right-5 hidden text-right text-[10px] leading-5 text-space-dim sm:bottom-7 sm:right-7 sm:block">
              <p>Click a device to inspect it</p>
              <p><span className="font-mono text-space-muted">Esc</span> reset view · <span className="font-mono text-space-muted">S</span> send</p>
            </div>
          </div>
        </section>

        <DeviceInspector node={selectedNode} failure={failure} keyRotation={keyRotation} log={log} onSelectSource={() => setSelectedId('orbit-01')} />
      </main>

      <TransmissionTimeline phase={phase} />

      <div className={`notice ${notice ? 'notice--visible' : ''}`} role="status" aria-live="polite">{notice}</div>
    </div>
  )
}

export default App
