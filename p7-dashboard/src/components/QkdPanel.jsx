import { useEffect, useMemo, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../lib/api'

// P5's QKD detail, read-only (/api/keys/qkd/*). QKD is emulated. Every value is
// a real backend field; absent fields show "—". Polls while mounted and
// refetches when refreshKey (the run stage) changes.

const QBER_LIMIT = 0.11 // BB84 abort threshold (docs/qkd-emulator.md)
const POLL_MS = 5000
const TEAL = '#4fe3c7'
const GOLD = '#ffb15c'
const CORAL = '#ff7a6b'
const GRID = 'rgba(140, 160, 220, 0.12)'
const AXIS = '#565f80'
const DASH = '—'

const fmtBps = (v) => (v == null ? DASH : v >= 1e6 ? `${(v / 1e6).toFixed(2)} Mbps` : v >= 1e3 ? `${(v / 1e3).toFixed(1)} kbps` : `${Math.round(v)} bps`)
const fmtSecs = (v) => (v == null ? DASH : v < 1 ? `${v.toFixed(3)} s` : `${v.toFixed(1)} s`)
const fmtPct = (v) => (v == null ? DASH : `${(v * 100).toFixed(2)}%`)
const fmtInt = (v) => (v == null ? DASH : String(v))

function fmtTime(ts) {
  if (ts == null) return ''
  const d = new Date(ts > 1e12 ? ts : ts * 1000)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('en-GB', { hour12: false })
}

// Readable security-feed line from a raw audit event; null = routine/skip.
function notableEvent(event) {
  const d = event.details || {}
  const qber = typeof d.qber === 'number' ? ` (QBER ${(d.qber * 100).toFixed(1)}%)` : ''
  switch (event.event) {
    case 'eavesdropper_suspected':
      return d.attack === 'pns_suspected'
        ? { text: `PNS attack suspected — decoy-state estimate failed${qber}`, tone: 'bad' }
        : { text: `Eavesdropper suspected — intercept/resend${qber}`, tone: 'bad' }
    case 'key_blocked':
      return { text: `${d.requester_id || event.link_id || 'Client'} blocked: ${d.reason || 'policy'}`, tone: 'bad' }
    case 'session_source_changed':
      return d.downgrade ? { text: `Session downgraded ${d.from_source || 'QKD'} → ${d.to_source || 'PQC'}`, tone: 'warn' } : null
    case 'unverified_claim_ignored':
      return { text: `Fake ${String(d.claim || 'link-down').replace(/_/g, ' ')} claim ignored`, tone: 'ok' }
    case 'fault_injected':
      return { text: `Fault injected${d.fault ? `: ${String(d.fault).replace(/_/g, ' ')}` : ''}`, tone: 'warn' }
    case 'qkd_round':
      return d.aborted ? { text: `Round ${d.round_id ?? ''} aborted: ${String(d.abort_reason || 'unknown').replace(/_/g, ' ')}${qber}`, tone: 'warn' } : null
    default:
      return null
  }
}

const toneClass = { bad: 'text-space-coral', warn: 'text-space-gold', ok: 'text-space-teal', muted: 'text-space-muted' }

function Tile({ label, value, tone }) {
  return (
    <div className="qkd-tile">
      <div className="qkd-tile__label">{label}</div>
      <div className="qkd-tile__value" style={tone ? { color: tone } : undefined}>{value}</div>
    </div>
  )
}

function ChartTooltip({ active, payload }) {
  if (!active || !payload || !payload.length) return null
  const p = payload[0].payload
  return (
    <div className="border border-space-edge bg-space-void/95 px-2.5 py-1.5 font-mono text-[10px] text-space-text">
      <div className="text-space-dim">ROUND {p.round_id}</div>
      <div>QBER {p.pct == null ? DASH : `${p.pct.toFixed(2)}%`}</div>
      {p.aborted && <div className="text-space-coral">ROUND ABORTED</div>}
    </div>
  )
}

function AbortDot({ cx, cy, payload }) {
  if (cx == null || cy == null) return null
  return payload.aborted
    ? <circle cx={cx} cy={cy} r={4} fill={CORAL} stroke="#05060e" strokeWidth={1} />
    : <circle cx={cx} cy={cy} r={2} fill={TEAL} />
}

export function QkdPanel({ refreshKey }) {
  const [data, setData] = useState(null)
  const [stale, setStale] = useState(false)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    const load = async () => {
      try {
        const [status, metrics, audit] = await Promise.all([
          api.qkdStatus(controller.signal),
          api.qkdMetrics(controller.signal),
          api.qkdAudit(controller.signal),
        ])
        setData({ status, metricsByLink: new Map(metrics.links.map((l) => [l.link_id, l])), metrics, audit })
        setStale(false)
      } catch {
        if (!controller.signal.aborted) setStale(true)
      }
    }
    load()
    const timer = window.setInterval(load, POLL_MS)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [refreshKey])

  const links = data?.status.links || []
  useEffect(() => {
    if (!links.length) return
    if (!links.some((l) => l.link_id === selected)) setSelected(links[0].link_id)
  }, [links, selected])

  const sLink = links.find((l) => l.link_id === selected) || links[0] || null
  const mLink = sLink ? data?.metricsByLink.get(sLink.link_id) : null

  const chartData = useMemo(
    () => (mLink?.qber_history || []).map((h) => ({ round_id: h.round_id, pct: typeof h.qber === 'number' ? h.qber * 100 : null, aborted: Boolean(h.aborted) })),
    [mLink],
  )
  const yMax = Math.max(14, Math.ceil(chartData.reduce((m, p) => (p.pct != null && p.pct > m ? p.pct : m), 0) / 5) * 5)

  const feed = useMemo(() => (data?.audit || [])
    .filter((e) => !sLink || !e.link_id || e.link_id === sLink.link_id)
    .map((e) => ({ e, info: notableEvent(e) }))
    .filter((x) => x.info)
    .slice(-10)
    .reverse(), [data, sLink])

  if (!data) return null
  const { status } = data

  return (
    <section className="relative mx-auto max-w-[1680px] px-5 pb-8 sm:px-8 lg:px-10" aria-label="Quantum key distribution">
      <div className="panel panel--notch p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <h2 className="font-display text-lg text-space-text">Quantum key distribution</h2>
            <span className="chip">Reference links</span>
            <span className="chip chip--emulated" title="No quantum hardware — BB84 statistics are simulated in an isolated lab (docs/qkd-emulator.md).">Emulated</span>
            {stale && <span className="chip chip--bad">Stale</span>}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className={`chip ${status.audit_valid ? 'chip--ok' : 'chip--bad'}`} title={status.audit_head}>
              {status.audit_valid ? 'Audit chain verified ✓' : 'Audit chain tampered'}
            </span>
            <span className={`chip ${status.pqc_configured ? 'chip--ok' : 'chip--bad'}`}>PQC {status.pqc_configured ? 'ready' : 'off'}</span>
            {status.rekey_pending ? <span className="chip">Rekey pending · {status.rekey_pending}</span> : null}
          </div>
        </div>

        {links.length > 0 && (
          <div className="qkd-tabs mt-4" role="tablist" aria-label="QKD links">
            {links.map((l) => {
              const warn = !l.online || l.eavesdropper_flag
              return (
                <button
                  key={l.link_id}
                  type="button"
                  role="tab"
                  aria-selected={l.link_id === sLink?.link_id}
                  className={`qkd-tab ${l.link_id === sLink?.link_id ? 'qkd-tab--active' : ''}`}
                  onClick={() => setSelected(l.link_id)}
                >
                  {l.link_id}{warn ? ' ⚠' : ''}
                </button>
              )
            })}
          </div>
        )}

        {sLink && (
          <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
            <div className="min-w-0">
              <p className="font-mono text-[10px] tracking-[0.06em] text-space-dim">
                {sLink.endpoint_a} ↔ {sLink.endpoint_b} ·{' '}
                <span className={!sLink.online ? 'text-space-coral' : sLink.eavesdropper_flag ? 'text-space-coral' : 'text-space-teal'}>
                  {!sLink.online ? 'OFFLINE' : sLink.eavesdropper_flag ? 'EAVESDROPPER SUSPECTED' : 'ONLINE'}
                </span>
              </p>

              <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                <Tile label="Key rate" value={fmtBps(mLink?.key_rate_bps)} />
                <Tile label="Time to fallback" value={fmtSecs(mLink?.time_to_fallback_s)} />
                <Tile label="Mean QBER (ok)" value={fmtPct(mLink?.mean_qber_ok)} />
                <Tile label="Fallbacks / blocked" value={`${fmtInt(mLink?.fallbacks)} / ${fmtInt(mLink?.blocked)}`} tone={mLink?.blocked ? CORAL : undefined} />
                <Tile label="Eavesdropper alerts" value={fmtInt(mLink?.eavesdropper_alerts)} tone={mLink?.eavesdropper_alerts ? CORAL : undefined} />
                <Tile label="Key pool avail / cap" value={sLink.pool ? `${fmtInt(sLink.pool.available)} / ${fmtInt(sLink.pool.capacity)}` : DASH} />
              </div>

              <div className="mt-4">
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-mono text-[10px] tracking-[0.1em] text-space-dim">QBER PER ROUND · {sLink.link_id}</span>
                  <span className="font-mono text-[9px] tracking-[0.08em] text-space-gold">— ABORT THRESHOLD 11%</span>
                </div>
                {chartData.length ? (
                  <div className="h-[210px] w-full" aria-label={`QBER per round for ${sLink.link_id}`}>
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={chartData} margin={{ top: 6, right: 12, bottom: 2, left: -18 }}>
                        <CartesianGrid stroke={GRID} vertical={false} />
                        <XAxis dataKey="round_id" stroke={AXIS} tick={{ fill: AXIS, fontSize: 9, fontFamily: 'IBM Plex Mono' }} tickLine={false} axisLine={{ stroke: GRID }} />
                        <YAxis domain={[0, yMax]} stroke={AXIS} tick={{ fill: AXIS, fontSize: 9, fontFamily: 'IBM Plex Mono' }} tickLine={false} axisLine={{ stroke: GRID }} tickFormatter={(v) => `${v}%`} width={46} />
                        <Tooltip content={<ChartTooltip />} cursor={{ stroke: GRID }} />
                        <ReferenceLine y={QBER_LIMIT * 100} stroke={GOLD} strokeDasharray="4 4" />
                        <Line type="monotone" dataKey="pct" stroke={TEAL} strokeWidth={2} dot={<AbortDot />} activeDot={{ r: 5, fill: TEAL, stroke: '#05060e', strokeWidth: 1 }} isAnimationActive={false} connectNulls={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="font-mono text-[11px] text-space-dim">No QBER rounds recorded yet — run the lab to generate keys.</p>
                )}
                <p className="mt-2 font-mono text-[9px] tracking-[0.04em] text-space-dim">
                  {fmtInt(mLink?.rounds_total ?? sLink.rounds_total)} rounds · {fmtInt(mLink?.rounds_aborted ?? sLink.rounds_aborted)} aborted
                  {mLink?.abort_reasons && Object.keys(mLink.abort_reasons).length
                    ? ` (${Object.entries(mLink.abort_reasons).map(([k, v]) => `${k.replace(/_/g, ' ')} ${v}`).join(', ')})`
                    : ''}
                </p>
              </div>
            </div>

            <div className="min-w-0">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-space-dim">Security feed</span>
              <div className="mt-3 max-h-[260px] space-y-1.5 overflow-auto pr-1">
                {feed.length ? (
                  feed.map(({ e, info }) => (
                    <div key={e.seq ?? `${e.ts}-${e.event}`} className="flex gap-2 font-mono text-[10px] leading-4">
                      <span className="shrink-0 text-space-dim">{fmtTime(e.ts)}</span>
                      <span className={toneClass[info.tone] || 'text-space-muted'}>{info.text}</span>
                    </div>
                  ))
                ) : (
                  <p className="font-mono text-[11px] text-space-dim">No security events yet.</p>
                )}
              </div>
              {data.metrics?.audit_events != null && (
                <p className="mt-3 font-mono text-[9px] tracking-[0.08em] text-space-dim">{data.metrics.audit_events} events in HMAC-chained log</p>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
