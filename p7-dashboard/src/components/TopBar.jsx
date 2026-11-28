import { useEffect, useState } from 'react'
import { ArrowUpRight, OrbitMark, RotateIcon, AlertIcon, SignalIcon } from './Icons'

function MissionClock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(id)
  }, [])
  const utc = now.toISOString().slice(11, 19)
  return (
    <div className="hidden items-center gap-2 md:flex">
      <span className="font-mono text-[11px] tabular-nums text-space-text">{utc}</span>
      <span className="font-mono text-[9px] tracking-[0.18em] text-space-dim">UTC</span>
    </div>
  )
}

const CONNECTION = {
  online: { color: '#7fe0a6', label: 'BACKEND LIVE' },
  connecting: { color: '#ffb15c', label: 'CONNECTING' },
  offline: { color: '#ff7a6b', label: 'BACKEND OFFLINE' },
}

export function TopBar({ connection, run, nextStep, busyStep, incidentLabel, onNext, onIncident, onKeys, onNewRun, onReconnect }) {
  const conn = CONNECTION[connection] || CONNECTION.offline
  const online = connection === 'online'
  const busy = Boolean(busyStep)
  const incidentReady = online && run?.stage === 'retested'
  const done = online && run && !nextStep
  return (
    <header className="relative z-20 flex flex-col gap-4 border-b border-space-line/80 bg-space-void/60 px-5 py-4 backdrop-blur-sm sm:flex-row sm:items-center sm:justify-between sm:px-8 lg:px-10">
      <div className="flex items-center gap-4">
        <span className="text-space-teal">
          <OrbitMark />
        </span>
        <div>
          <div className="font-display text-[14px] font-semibold tracking-[0.02em] text-space-text">
            Orbital<span className="text-space-teal">Shield</span>
          </div>
          <div className="mt-0.5 font-mono text-[10px] tracking-[0.14em] text-space-dim">SECURE LINK CONSOLE</div>
        </div>
        <span className="divider-v mx-1 hidden h-9 sm:block" />
        <div className="hidden flex-col sm:flex">
          <span className="font-mono text-[10px] tracking-[0.14em] text-space-muted">STAGE · {(run?.stage || '—').toUpperCase()}</span>
          <span className="font-mono text-[10px] tracking-[0.1em] text-space-dim">STATUS · {(run?.status || '—').toUpperCase()}</span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2.5 sm:justify-end">
        <MissionClock />
        <div className="mr-1 flex items-center gap-2">
          <span className="status-dot" style={{ color: conn.color }} />
          <span className="font-mono text-[10px] tracking-[0.1em] text-space-muted">{conn.label}</span>
          <SignalIcon size={13} />
        </div>
        {connection === 'offline' ? (
          <button className="btn btn--teal" type="button" onClick={onReconnect}>
            <span>Reconnect</span>
            <RotateIcon size={14} />
          </button>
        ) : (
          <>
            <button
              className="btn btn--teal"
              type="button"
              onClick={nextStep && nextStep.id === 'incident' ? onIncident : onNext}
              disabled={!online || busy || !nextStep}
              title={nextStep ? `${nextStep.pillar}: ${nextStep.label}` : 'Workflow complete'}
            >
              <span>{busy ? 'Working…' : done ? 'Workflow complete' : nextStep ? `${nextStep.label}${nextStep.id === 'incident' && incidentLabel ? ` · ${incidentLabel}` : ''}` : 'Next step'}</span>
              <ArrowUpRight size={14} />
            </button>
            <button
              className={`btn ${incidentReady ? 'btn--active' : ''}`}
              type="button"
              onClick={onIncident}
              disabled={!incidentReady || busy}
              title={incidentReady ? 'Declare an incident on the selected satellite or gateway' : 'Incidents can be declared after the retest step'}
            >
              <AlertIcon size={14} />
              <span>Simulate outage{incidentLabel ? ` · ${incidentLabel}` : ''}</span>
            </button>
            <button className="btn btn--violet" type="button" onClick={onKeys} disabled={!online || busy}>
              <RotateIcon size={14} />
              <span>Key status</span>
            </button>
            <button className="btn" type="button" onClick={onNewRun} disabled={!online || busy}>
              <span>New run</span>
            </button>
          </>
        )}
      </div>
    </header>
  )
}

export function SessionNote({ isolated }) {
  return (
    <div className="flex items-center gap-2 font-mono text-[10px] tracking-[0.08em] text-space-dim">
      <SignalIcon size={13} />
      <span>{isolated ? `${isolated} DEVICE${isolated > 1 ? 'S' : ''} ISOLATED BY INCIDENT` : 'DRAG TO ORBIT · SCROLL TO ZOOM'}</span>
    </div>
  )
}
