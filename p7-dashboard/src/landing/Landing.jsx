import { useEffect, useMemo, useRef, useState } from 'react'
import Lenis from 'lenis'
import { IslandScene, webglAvailable } from './islandScene'
import './landing.css'

const CONSOLE = '/console'

// The live readout follows the scroll story. Route and client ids come from the lab's real
// recovery plan for "SAT-A lost" on the example topology.
const READOUT = [
  { from: -1, state: 'Secure', tone: 'gold', line: 'CL-GOV · R:GW-FRA:SAT-A:T-GOV-1', detail: 'AES-256-GCM · key source QKD (emulated)' },
  { from: 0.6, state: 'Incident', tone: 'ember', line: 'SAT-A lost · CL-GOV link down', detail: 'Receiver: no frames since loss' },
  { from: 1.55, state: 'Recovering', tone: 'ember', line: 'CP-SAT plan · 3 of 4 clients restorable', detail: 'Policy check: no QKD-only downgrade' },
  { from: 2.3, state: 'Restored', tone: 'gold', line: 'CL-GOV · R:GW-BTZ:SAT-B:T-GOV-2', detail: 'AES-256-GCM · key source QKD (emulated) · ACCEPTED' },
]

const STEPS = [
  { name: 'Detect', slogan: 'See what’s exposed before anyone else does.', text: 'Probes every route for plaintext and maps hidden shared failure points, like three “redundant” routes that all depend on one timing site.' },
  { name: 'Protect', slogan: 'Quantum-safe, before quantum arrives.', text: 'Opens AES-256-GCM sessions keyed by emulated quantum key distribution, or by ML-KEM-768 where a client’s policy allows it.' },
  { name: 'Recover', slogan: 'Reroute in seconds, not days.', text: 'When a satellite drops, a CP-SAT optimizer re-plans every client at once: highest priority first, capacity respected, key policy never broken.' },
  { name: 'Validate', slogan: 'Proof, not promises.', text: 'Sends real frames over the new routes and records what the receiver saw, hop by hop, as evidence you can open.' },
]

const RESULTS = [
  { name: 'Velaris optimizer', mbps: 75, clients: 3, violations: 0, lead: true },
  { name: 'Policy-blind failover', mbps: 50, clients: 2, violations: 1 },
  { name: 'Greedy, policy-aware', mbps: 30, clients: 1, violations: 0 },
]

function ShieldMark() {
  return (
    <svg viewBox="0 0 28 28" width="26" height="26" aria-hidden="true">
      <path d="M14 2.5 23.5 6v7.2c0 5.4-3.9 9.4-9.5 11.8C8.4 22.6 4.5 18.6 4.5 13.2V6L14 2.5Z" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <circle cx="14" cy="13" r="2.8" fill="currentColor" />
    </svg>
  )
}

function Arrow() {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      <path d="M3 8h9M8.5 4.5 12 8l-3.5 3.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function ConsoleButton({ children = 'Open the live console' }) {
  return <a className="ls-button" href={CONSOLE}>{children}<Arrow /></a>
}

function useStaticMode() {
  return useMemo(() => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    return reduced || window.innerWidth < 760 || !webglAvailable()
  }, [])
}

export default function Landing() {
  const staticMode = useStaticMode()
  const canvasRef = useRef(null)
  const sceneRef = useRef(null)
  const lenisRef = useRef(null)
  const [stage, setStage] = useState(0)
  const [scrolled, setScrolled] = useState(false)
  const [ready, setReady] = useState(false)
  const [atEnd, setAtEnd] = useState(false)
  // Dev-only review hook: `?capture=<section id>` jumps to a section and snaps the 3D story there.
  const captureId = useMemo(() => (import.meta.env.DEV ? new URLSearchParams(window.location.search).get('capture') : null), [])

  useEffect(() => {
    document.title = 'Velaris · Satellite links that stay secure when the sky fails'
    document.documentElement.classList.add('landing-root')
    return () => document.documentElement.classList.remove('landing-root')
  }, [])

  // One scroll value drives the 3D story, the readout and the active step.
  useEffect(() => {
    const sections = [...document.querySelectorAll('[data-stage]')]
    const measure = () => {
      const centre = window.innerHeight / 2
      let value = 0
      for (const [index, section] of sections.entries()) {
        const box = section.getBoundingClientRect()
        if (box.top <= centre) value = index + Math.min(Math.max((centre - box.top) / box.height, 0), 1) - 0.5
      }
      value = Math.min(Math.max(value, 0), sections.length - 1)
      setStage(value)
      setScrolled(window.scrollY > 24)
      setAtEnd(window.scrollY + window.innerHeight > document.documentElement.scrollHeight - 160)
      sceneRef.current?.setStage(value)
    }

    let lenis
    let frame
    if (!staticMode) {
      lenis = new Lenis({ lerp: 0.085, wheelMultiplier: 0.9 })
      lenisRef.current = lenis
      lenis.on('scroll', measure)
      const loop = (time) => {
        lenis.raf(time)
        frame = requestAnimationFrame(loop)
      }
      frame = requestAnimationFrame(loop)
    }
    window.addEventListener('scroll', measure, { passive: true })
    window.addEventListener('resize', measure)
    measure()
    return () => {
      cancelAnimationFrame(frame)
      lenis?.destroy()
      lenisRef.current = null
      window.removeEventListener('scroll', measure)
      window.removeEventListener('resize', measure)
    }
  }, [staticMode])

  useEffect(() => {
    if (staticMode || !canvasRef.current) return undefined
    const scene = new IslandScene(canvasRef.current, { onReady: () => setReady(true) })
    sceneRef.current = scene
    const onResize = () => scene.resize()
    window.addEventListener('resize', onResize)
    return () => {
      window.removeEventListener('resize', onResize)
      scene.dispose()
      sceneRef.current = null
    }
  }, [staticMode])

  useEffect(() => {
    if (!captureId || (!ready && !staticMode)) return undefined
    window.history.scrollRestoration = 'manual'
    const go = () => {
      const target = document.getElementById(captureId)
      const top = target ? target.getBoundingClientRect().top + window.scrollY : 0
      if (lenisRef.current) lenisRef.current.scrollTo(top, { immediate: true, force: true })
      else window.scrollTo({ top, behavior: 'instant' })
      window.dispatchEvent(new Event('scroll'))
      sceneRef.current?.snap()
    }
    go()
    const timer = setTimeout(go, 500)
    return () => clearTimeout(timer)
  }, [captureId, ready, staticMode])

  const jump = (event) => {
    const id = event.currentTarget.getAttribute('href')
    const target = document.querySelector(id)
    if (!target) return
    event.preventDefault()
    if (lenisRef.current) lenisRef.current.scrollTo(target, { offset: -24, duration: 1.4 })
    else target.scrollIntoView({ behavior: staticMode ? 'auto' : 'smooth' })
  }

  const readout = READOUT.findLast((item) => stage >= item.from)
  const activeStep = Math.min(Math.max(Math.floor((stage - 1.6) * 4.2), -1), STEPS.length - 1)

  // The readout rides the scroll story on desktop; it steps aside for the proof table and the close.
  // Without the live scene (phones, reduced motion) it sits in the hero under the still instead of covering it.
  const readoutPanel = (
    <aside className={`ls-readout tone-${readout.tone} ${!staticMode && (stage > 3.55 || atEnd) ? 'is-hidden' : ''}`} aria-live="polite" aria-label="Lab link status">
      <p className="ls-readout-state"><i aria-hidden="true" />{readout.state}<span>Lab simulation</span></p>
      <p className="ls-readout-line">{readout.line}</p>
      <p className="ls-readout-detail">{readout.detail}</p>
    </aside>
  )

  return (
    <div className={`landing ${staticMode ? 'is-static' : ''} ${ready ? 'is-ready' : ''} ${captureId ? 'is-capture' : ''}`}>
      {!staticMode && <canvas ref={canvasRef} className="ls-canvas" aria-hidden="true" />}

      <header className={`ls-nav ${scrolled ? 'is-scrolled' : ''}`}>
        <a className="ls-brand" href="/" aria-label="Velaris home"><ShieldMark /><span>Velaris</span></a>
        <nav aria-label="Sections">
          <a href="#how" onClick={jump}>How it works</a>
          <a href="#security" onClick={jump}>Security</a>
          <a href="#proof" onClick={jump}>Proof</a>
        </nav>
        <a className="ls-button ls-button--small" href={CONSOLE}><span className="ls-wide">Open the live console</span><span className="ls-narrow">Live console</span><Arrow /></a>
      </header>

      <main>
        <section className="ls-section ls-hero" data-stage="0" aria-labelledby="hero-title">
          <div className="ls-copy">
            <p className="ls-kicker">Turning signals into decisions</p>
            <h1 id="hero-title">Satellite links that stay secure when the sky fails.</h1>
            <p className="ls-lede">
              Velaris finds unprotected and falsely redundant links, keys them with quantum and post-quantum
              cryptography, and recovers service on its own when a satellite, gateway or key source goes down.
            </p>
            <div className="ls-actions">
              <ConsoleButton />
              <a className="ls-link" href="#how" onClick={jump}>See how it works</a>
            </div>
          </div>
          {staticMode && (
            <img className="ls-still" src="/landing/island-still.png" width="1400" height="1100"
              alt="A floating rock island with a ground station dish beaming a gold link to a satellite overhead, a second satellite on standby." />
          )}
          {staticMode && readoutPanel}
        </section>

        <section id="problem" className="ls-section ls-right" data-stage="1" aria-labelledby="problem-title">
          <div className="ls-copy">
            <h2 id="problem-title">The sky already fails. Usually on the worst day.</h2>
            <p className="ls-story">
              On 24 February 2022, a cyberattack on the KA-SAT network knocked satellite modems offline across
              Europe. About <strong>5,800 Enercon wind turbines</strong> in Germany lost remote monitoring and
              control, and Viasat shipped almost 30,000 replacement modems to bring customers back.
            </p>
            <ul className="ls-facts">
              <li>
                <strong>~123,000 flights</strong> over the Baltic were affected by satellite-navigation jamming in the
                first four months of 2025.
              </li>
              <li>
                <strong>Harvest now, decrypt later:</strong> encrypted traffic recorded today can be read once
                quantum computers are strong enough.
              </li>
            </ul>
            <p className="ls-sources">
              Sources: <a href="https://news.viasat.com/blog/corporate/ka-sat-network-cyber-attack-overview">Viasat</a>,{' '}
              <a href="https://www.datacenterdynamics.com/en/news/satellite-outage-impacts-more-than-5000-wind-turbines-across-europe/">DCD</a>,{' '}
              <a href="https://www.gpsworld.com/123000-flights-disrupted-by-gnss-jamming/">GPS World</a>,{' '}
              <a href="https://www.europol.europa.eu/cms/sites/default/files/documents/Harvest-now-decrypt-later.pdf">Europol</a>
            </p>
          </div>
        </section>

        <section id="how" className="ls-section ls-how" data-stage="2" aria-labelledby="how-title">
          <div className="ls-copy">
            <h2 id="how-title">One loop, from blind spot to proof.</h2>
            <ol className="ls-steps">
              {STEPS.map((step, index) => (
                <li key={step.name} className={index <= activeStep ? 'is-lit' : ''} aria-current={index === activeStep ? 'step' : undefined}>
                  <h3>{step.name}</h3>
                  <p className="ls-step-slogan">{step.slogan}</p>
                  <p>{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="security" className="ls-section ls-right" data-stage="3" aria-labelledby="security-title">
          <div className="ls-copy">
            <h2 id="security-title">Two independent locks on every link.</h2>
            <p>
              Quantum key distribution catches eavesdropping physically: when a link’s error rate passes 11%, the key
              round is thrown away. Post-quantum ML-KEM covers the links QKD can’t reach.
            </p>
            <p>
              A client marked QKD-only is never quietly moved to weaker keys. If no quantum key is available, it waits
              for one, and the plan says so.
            </p>
            <p className="ls-note">
              The EU’s post-quantum roadmap asks member states to start migrating by the end of 2026 and to move
              high-risk systems by 2030.{' '}
              <a href="https://digital-strategy.ec.europa.eu/en/library/coordinated-implementation-roadmap-transition-post-quantum-cryptography">Roadmap</a>
            </p>
            <p className="ls-note">QKD in this lab is emulated (BB84); the cryptography around it is real.</p>
          </div>
        </section>

        <section id="proof" className="ls-section ls-proof" data-stage="4" aria-labelledby="proof-title">
          <div className="ls-copy ls-copy--wide">
            <h2 id="proof-title">Same outage. Three recovery strategies.</h2>
            <p>Satellite SAT-A is lost and quantum keys are exhausted. Five clients need 110 Mbps between them.</p>
            <table className="ls-chart">
              <caption className="ls-visually-hidden">Restored bandwidth, clients and policy violations per strategy</caption>
              <thead>
                <tr><th scope="col">Strategy</th><th scope="col">Restored of 110 Mbps</th><th scope="col">Clients of 5</th><th scope="col">Policy violations</th></tr>
              </thead>
              <tbody>
                {RESULTS.map((row) => (
                  <tr key={row.name} className={row.lead ? 'is-lead' : ''}>
                    <th scope="row">{row.name}</th>
                    <td>
                      <span className="ls-bar" style={{ '--fill': `${(row.mbps / 110) * 100}%` }}><i /></span>
                      <span className="ls-num">{row.mbps} Mbps</span>
                    </td>
                    <td className="ls-num" data-unit={row.clients === 1 ? ' client' : ' clients'}>{row.clients}</td>
                    <td className={`ls-num ${row.violations ? 'is-bad' : ''}`} data-unit={row.violations === 1 ? ' violation' : ' violations'}>{row.violations}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="ls-note">
              The 35 Mbps the optimizer leaves dark belong to a QKD-only client it will not downgrade and a client whose
              only satellite is gone. Lab benchmark on a synthetic topology; reproduce it with{' '}
              <code>python -m optimizer.benchmark</code>.
            </p>
          </div>
        </section>

        <section id="start" className="ls-section ls-close" data-stage="5" aria-labelledby="close-title">
          <div className="ls-copy">
            <h2 id="close-title">Break a satellite yourself.</h2>
            <p>Import the example network, cut a satellite or a key source, and watch the plan, the keys and the evidence appear.</p>
            <div className="ls-actions"><ConsoleButton /></div>
          </div>
        </section>
      </main>

      {!staticMode && readoutPanel}

      <footer className="ls-footer">
        <p>Velaris · CASSINI hackathon project. QKD is emulated and the network is synthetic.</p>
        <a href={CONSOLE}>Console</a>
      </footer>
    </div>
  )
}
