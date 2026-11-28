import { CursorIcon } from './Icons'

function DetailRow({ label, value, tone = 'default' }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-white/[0.07] py-3 last:border-b-0">
      <dt className="text-[11px] text-space-dim">{label}</dt>
      <dd className={`text-right font-mono text-[11px] ${tone === 'ok' ? 'text-space-green' : tone === 'warn' ? 'text-space-amber' : tone === 'bad' ? 'text-space-red' : 'text-space-text'}`}>{value}</dd>
    </div>
  )
}

export function DeviceInspector({ node, failure, keyRotation, log, onSelectSource }) {
  const isolated = failure && node.id === 'west'
  const trust = isolated ? 'Isolated' : keyRotation ? 'Rotating' : 'Verified'
  const trustTone = isolated ? 'bad' : keyRotation ? 'warn' : 'ok'

  return (
    <aside className="inspector-panel relative z-10 flex min-h-[410px] flex-col p-5 sm:p-6" aria-live="polite">
      <div className="flex items-center justify-between">
        <p className="eyebrow">Selected device</p>
        <span className="text-[11px] text-space-dim">{node.kind}</span>
      </div>

      <div className="mt-8 flex items-start gap-3">
        <span className="mt-1 h-3 w-3 rounded-full" style={{ backgroundColor: isolated ? '#e68283' : node.color, boxShadow: `0 0 18px ${isolated ? '#e68283' : node.color}` }} />
        <div>
          <h2 className="font-display text-[24px] font-medium tracking-[-0.03em] text-space-text">{node.name}</h2>
          <p className="mt-1 text-[12px] text-space-muted">{node.role}</p>
          <p className="mt-1 text-[11px] text-space-dim">{node.detail}</p>
        </div>
      </div>

      <dl className="mt-8">
        <DetailRow label="Address" value={node.address} />
        <DetailRow label="Trust state" value={trust} tone={trustTone} />
        <DetailRow label="Link state" value={isolated ? 'Quarantined' : 'Listening'} tone={isolated ? 'bad' : 'ok'} />
        <DetailRow label="Last event" value={log[log.length - 1]?.time || '14:32:08'} />
      </dl>

      <div className="mt-auto border-t border-white/[0.08] pt-5">
        <p className="eyebrow">Event stream</p>
        <div className="mt-3 max-h-28 space-y-2 overflow-auto pr-1">
          {log.slice(-4).map((event, index) => (
            <div key={`${event.time}-${event.tag}-${index}`} className="flex gap-2 font-mono text-[10px] leading-4 text-space-muted">
              <span className="shrink-0 text-space-dim">{event.time}</span>
              <span className={event.tone === 'red' ? 'text-space-red' : event.tone === 'amber' ? 'text-space-amber' : event.tone === 'cyan' ? 'text-space-cyan' : 'text-space-dim'}>{event.tag}</span>
              <span>{event.text}</span>
            </div>
          ))}
        </div>
        <button type="button" onClick={onSelectSource} className="mt-5 inline-flex items-center gap-2 text-[11px] text-space-muted transition-colors hover:text-space-text focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-space-cyan">
          <CursorIcon /> Focus source node
        </button>
      </div>
    </aside>
  )
}
