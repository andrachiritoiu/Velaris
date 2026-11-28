import { CursorIcon } from './Icons'
import { DeviceHologram } from './DeviceHologram'

const toneColor = {
  ok: '#7fe0a6',
  warn: '#ffb15c',
  bad: '#ff7a6b',
  default: '#e8ecfb',
}

function ReadoutRow({ label, value, tone = 'default' }) {
  return (
    <div className="readout-row">
      <dt>{label}</dt>
      <dd style={{ color: toneColor[tone] }}>{value}</dd>
    </div>
  )
}

const typeLabel = {
  satellite: 'ORBITAL PLATFORM',
  ground: 'GROUND RELAY',
  service: 'MISSION SERVICE',
}

export function DeviceInspector({ node, failure, keyRotation, log, onSelectSource }) {
  const isolated = failure && node.id === 'west'
  const trust = isolated ? 'Isolated' : keyRotation ? 'Rotating' : 'Verified'
  const trustTone = isolated ? 'bad' : keyRotation ? 'warn' : 'ok'
  const accent = isolated ? '#ff7a6b' : node.color

  return (
    <aside className="panel panel--notch relative z-10 flex min-h-[480px] flex-col p-5 sm:p-6" aria-live="polite">
      <div className="flex items-center justify-between">
        <span className="kicker">Device readout</span>
        <span className="font-mono text-[10px] tracking-[0.12em] text-space-dim">{typeLabel[node.type] || node.kind}</span>
      </div>

      <div className="hologram-bay mt-4">
        <DeviceHologram type={node.type} accent={accent} />
        <div className="pointer-events-none absolute left-3 top-3 font-mono text-[9px] tracking-[0.14em] text-space-dim">
          LIVE MODEL
        </div>
        <div className="pointer-events-none absolute bottom-3 right-3 font-mono text-[9px] text-space-dim">
          {node.address}
        </div>
      </div>

      <div className="mt-5 flex items-start gap-3">
        <span
          className="mt-1.5 h-2.5 w-2.5 rounded-sm"
          style={{ backgroundColor: accent, boxShadow: `0 0 16px ${accent}` }}
        />
        <div className="min-w-0">
          <h2 className="font-display text-[23px] font-semibold leading-none tracking-[-0.01em] text-space-text">{node.name}</h2>
          <p className="mt-1.5 text-[12px] text-space-muted">{node.role}</p>
          <p className="mt-0.5 font-mono text-[10px] tracking-[0.06em] text-space-dim">{node.detail}</p>
        </div>
      </div>

      <dl className="mt-5">
        <ReadoutRow label="Address" value={node.address} />
        <ReadoutRow label="Trust" value={trust} tone={trustTone} />
        <ReadoutRow label="Link" value={isolated ? 'Quarantined' : 'Listening'} tone={isolated ? 'bad' : 'ok'} />
        <ReadoutRow label="Last event" value={log[log.length - 1]?.time || '00:00:00'} />
      </dl>

      <div className="mt-auto border-t border-space-line/70 pt-4">
        <span className="kicker">Event stream</span>
        <div className="mt-3 max-h-24 space-y-1.5 overflow-auto pr-1">
          {log.slice(-4).map((event, index) => (
            <div key={`${event.time}-${event.tag}-${index}`} className="flex gap-2 font-mono text-[10px] leading-4">
              <span className="shrink-0 text-space-dim">{event.time}</span>
              <span
                className={
                  event.tone === 'red'
                    ? 'text-space-coral'
                    : event.tone === 'amber'
                      ? 'text-space-gold'
                      : event.tone === 'cyan'
                        ? 'text-space-teal'
                        : 'text-space-muted'
                }
              >
                {event.tag}
              </span>
              <span className="text-space-muted">{event.text}</span>
            </div>
          ))}
        </div>
        <button
          type="button"
          onClick={onSelectSource}
          className="mt-4 inline-flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.1em] text-space-muted transition-colors hover:text-space-text"
        >
          <CursorIcon /> Focus source node
        </button>
      </div>
    </aside>
  )
}
