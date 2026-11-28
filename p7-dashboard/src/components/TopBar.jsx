import { ArrowUpRight, OrbitMark, RotateIcon, AlertIcon, SignalIcon } from './Icons'

export function TopBar({ busy, failure, onSend, onFailure, onRekey }) {
  return (
    <header className="relative z-20 flex flex-col gap-4 border-b border-white/[0.09] px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-8 lg:px-10">
      <div className="flex items-center gap-3">
        <div className="text-space-cyan"><OrbitMark /></div>
        <div>
          <div className="font-display text-[13px] font-medium tracking-[0.04em] text-space-text">OrbitalShield</div>
          <div className="mt-0.5 text-[11px] text-space-muted">Secure message path</div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2.5 sm:justify-end">
        <div className="mr-1 hidden items-center gap-2 text-[11px] text-space-muted md:flex">
          <span className={`h-1.5 w-1.5 rounded-full ${failure ? 'bg-space-amber' : 'bg-space-green'}`} />
          {failure ? 'Containment active' : 'Network listening'}
        </div>
        <button className="control-button control-button--primary" type="button" onClick={onSend} disabled={busy}>
          <span>{busy ? 'Sending…' : 'Send test message'}</span>
          <ArrowUpRight size={15} />
        </button>
        <button className={`control-button ${failure ? 'control-button--warning' : ''}`} type="button" onClick={onFailure}>
          <AlertIcon size={15} />
          <span>{failure ? 'Restore route' : 'Simulate outage'}</span>
        </button>
        <button className="control-button" type="button" onClick={onRekey}>
          <RotateIcon size={15} />
          <span>Rotate session key</span>
        </button>
      </div>
    </header>
  )
}

export function SessionNote({ failure }) {
  return (
    <div className="flex items-center gap-2 text-[11px] text-space-dim">
      <SignalIcon size={14} />
      <span>{failure ? 'One relay is isolated from new traffic' : 'Drag to explore the network'}</span>
    </div>
  )
}
