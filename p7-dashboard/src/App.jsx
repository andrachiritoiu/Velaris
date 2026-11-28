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
    <div className="relative min-h-screen text-space-text">
      <div className="app-bg" aria-hidden="true" />
      <TopBar busy={busy} failure={failure} onSend={sendPayload} onFailure={toggleFailure} onRekey={rotateKey} />

      <main className="mx-auto grid max-w-[1680px] gap-5 px-5 py-6 sm:px-8 sm:py-8 lg:grid-cols-[minmax(0,1fr)_360px] lg:px-10 lg:py-9">
        <section className="min-w-0">
          <div className="mb-5 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div className="max-w-[640px]">
              <span className="kicker">A readable model of trust</span>
              <h1 className="mt-3 font-display text-[clamp(1.9rem,3.4vw,3.3rem)] font-semibold leading-[1.04] tracking-[-0.02em] text-space-text">
                A secure message, <span className="text-space-teal">traced home</span> through orbit.
              </h1>
              <p className="mt-3 max-w-[560px] text-[13.5px] leading-6 text-space-muted">
                Every star here is a real piece of hardware — satellites, ground relays and mission services. The lines are
                trust boundaries; the moving spark is a live packet. Orbit the scene, then make the system respond.
              </p>
            </div>
            <SessionNote failure={failure} />
          </div>

          <div className="stage panel--notch relative min-h-[560px] shadow-panel sm:min-h-[640px]">
            <SpaceMap selectedId={selectedId} failure={failure} packet={packet} onSelect={setSelectedId} />
            <span className="corner corner--tl" />
            <span className="corner corner--tr" />
            <span className="corner corner--bl" />
            <span className="corner corner--br" />
            <div className="scanline" aria-hidden="true" />

            <div className="pointer-events-none absolute left-6 top-6 z-[4] flex flex-wrap items-center gap-x-4 gap-y-1.5">
              <span className="hud-chip"><b>09</b> DEVICES</span>
              <span className="hud-chip text-space-edge">/</span>
              <span className="hud-chip"><b>11</b> LINKS</span>
              <span className="hud-chip text-space-edge">/</span>
              <span className="hud-chip"><b>01</b> ROUTE</span>
            </div>
            <div className="pointer-events-none absolute bottom-6 left-6 z-[4] flex flex-wrap gap-x-4 gap-y-2 font-mono text-[9px] tracking-[0.08em] text-space-muted">
              <span className="inline-flex items-center gap-2"><i className="legend-dot" style={{ background: '#4fe3c7' }} /> SATELLITE</span>
              <span className="inline-flex items-center gap-2"><i className="legend-dot" style={{ background: '#6ea8ff' }} /> GROUND</span>
              <span className="inline-flex items-center gap-2"><i className="legend-dot" style={{ background: '#ffb15c' }} /> SERVICE</span>
              <span className="inline-flex items-center gap-2"><i className="legend-line" style={{ background: '#4fe3c7' }} /> TRUSTED ROUTE</span>
            </div>
            <div className="pointer-events-none absolute bottom-6 right-6 z-[4] hidden text-right font-mono text-[9px] leading-5 tracking-[0.08em] text-space-dim sm:block">
              <p>CLICK A DEVICE TO INSPECT</p>
              <p><span className="text-space-muted">ESC</span> RESET VIEW · <span className="text-space-muted">S</span> SEND</p>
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
