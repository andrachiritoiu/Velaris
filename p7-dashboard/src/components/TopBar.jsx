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

export function TopBar({ busy, run, modeControls, connection, scenario, onScenarioChange, onRun, onFocusIncident, onReplay, children }) {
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
      </div>

      <div className="flex flex-wrap items-center gap-2.5 sm:justify-end">
        <MissionClock />
        <div className="mr-1 hidden items-center gap-2 lg:flex">
          <span
            className="status-dot"
            style={{ color: connection === 'offline' ? '#FF653F' : busy ? '#FF9C6E' : '#FFC85C' }}
          />
          <span className="font-mono text-[10px] tracking-[0.1em] text-space-muted">
            {busy ? 'RUNNING' : connection === 'offline' ? 'OFFLINE' : run?.stage === 'reported' ? 'RESULTS' : 'READY'}
          </span>
          <SignalIcon size={13} />
        </div>
        {modeControls}
        {children || <>
        <select className="btn bg-space-void" aria-label="Incident scenario" value={scenario} disabled={busy} onChange={(event) => onScenarioChange(event.target.value)}>
          <option value="gateway_quarantined">Gateway quarantine</option>
          <option value="satellite_loss">Satellite loss</option>
          <option value="qkd_unavailable">QKD unavailable</option>
        </select>
        <button className="btn btn--teal" type="button" onClick={onRun} disabled={busy}>
          <span>{busy ? 'Running lab' : 'Run lab demo'}</span>
          <ArrowUpRight size={14} />
        </button>
        {onFocusIncident && <button className="btn" type="button" onClick={onFocusIncident}>
          <AlertIcon size={14} />
          <span>Focus incident</span>
        </button>}
        {onReplay && <button className="btn btn--violet" type="button" onClick={onReplay}>
          <RotateIcon size={14} />
          <span>Replay delivery</span>
        </button>}
        </>}
      </div>
    </header>
  )
}

export function SessionNote({ affected }) {
  return (
    <div className="flex items-center gap-2 font-mono text-[10px] tracking-[0.08em] text-space-dim">
      <SignalIcon size={13} />
      <span>{affected ? `${affected.status.toUpperCase()} · ${affected.id.split(':').slice(1).join(':')}` : 'DRAG TO ORBIT · SCROLL TO ZOOM'}</span>
    </div>
  )
}
