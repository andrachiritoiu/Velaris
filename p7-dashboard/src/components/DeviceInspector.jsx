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

export function DeviceInspector({ node, log, plan }) {
  const isolated = Boolean(node.isolated)
  const trust = isolated ? 'Isolated' : node.status === 'available' ? 'Available' : node.status || 'Unknown'
  const trustTone = isolated ? 'bad' : node.status === 'available' ? 'ok' : 'warn'
  const accent = isolated ? '#ff7a6b' : node.color
  const allocation = plan?.allocations.find((a) => a.client_id === node.id)
  const routeText = node.type !== 'service' ? null : allocation ? `${allocation.route_id} · ${allocation.key_source || 'no key'}` : plan ? 'Not restored' : 'No plan yet'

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
        <ReadoutRow label="Status" value={trust} tone={trustTone} />
        {routeText && <ReadoutRow label="Recovery" value={routeText} tone={allocation ? 'ok' : plan ? 'bad' : 'default'} />}
        <ReadoutRow label="Last event" value={log[log.length - 1]?.time || '00:00:00'} />
      </dl>

      <div className="mt-auto border-t border-space-line/70 pt-4">
        <span className="kicker">Event stream</span>
        <div className="mt-3 max-h-24 space-y-1.5 overflow-auto pr-1">
          {log.slice(-6).map((event, index) => (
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
      </div>
    </aside>
  )
}
