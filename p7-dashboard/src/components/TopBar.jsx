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

export function TopBar({ busy, failure, onSend, onFailure, onRekey }) {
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
          <span className="font-mono text-[10px] tracking-[0.14em] text-space-muted">P7 · CASSINI</span>
          <span className="font-mono text-[10px] tracking-[0.1em] text-space-dim">SECTOR 04 / LINK-ALPHA</span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2.5 sm:justify-end">
        <MissionClock />
        <div className="mr-1 hidden items-center gap-2 lg:flex">
          <span
            className="status-dot"
            style={{ color: failure ? '#ffb15c' : '#7fe0a6' }}
          />
          <span className="font-mono text-[10px] tracking-[0.1em] text-space-muted">
            {failure ? 'CONTAINMENT' : 'NOMINAL'}
          </span>
          <SignalIcon size={13} />
        </div>
        <button className="btn btn--teal" type="button" onClick={onSend} disabled={busy}>
          <span>{busy ? 'Transmitting' : 'Send message'}</span>
          <ArrowUpRight size={14} />
        </button>
        <button className={`btn ${failure ? 'btn--active' : ''}`} type="button" onClick={onFailure}>
          <AlertIcon size={14} />
          <span>{failure ? 'Restore link' : 'Simulate outage'}</span>
        </button>
        <button className="btn btn--violet" type="button" onClick={onRekey}>
          <RotateIcon size={14} />
          <span>Rotate key</span>
        </button>
      </div>
    </header>
  )
}

export function SessionNote({ failure }) {
  return (
    <div className="flex items-center gap-2 font-mono text-[10px] tracking-[0.08em] text-space-dim">
      <SignalIcon size={13} />
      <span>{failure ? 'ONE RELAY ISOLATED FROM NEW TRAFFIC' : 'DRAG TO ORBIT · SCROLL TO ZOOM'}</span>
    </div>
  )
}
