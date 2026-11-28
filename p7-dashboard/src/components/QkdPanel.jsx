import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { label } from '../lib/lab'

// BB84 abort threshold used by P5's emulator; rounds above it are discarded as possible eavesdropping.
const QBER_LIMIT = 0.11
const POLL_MS = 5000

const percent = (value) => (value == null ? '—' : `${(value * 100).toFixed(1)}%`)

function QberTrend({ history }) {
  if (!history || history.length < 2) return null
  const width = 120
  const height = 28
  const step = width / (history.length - 1)
  const y = (qber) => height - Math.min(qber / (QBER_LIMIT * 1.5), 1) * height
  const points = history.map((round, index) => `${(index * step).toFixed(1)},${y(round.qber).toFixed(1)}`).join(' ')
  return (
    <svg width={width} height={height} className="mt-2 block" role="img" aria-label="QBER per round">
      <line x1="0" x2={width} y1={y(QBER_LIMIT)} y2={y(QBER_LIMIT)} stroke="#ff7a6b" strokeDasharray="3 3" strokeWidth="1" opacity="0.6" />
      <polyline points={points} fill="none" stroke="#4fe3c7" strokeWidth="1.5" />
      {history.map((round, index) => (
        <circle key={round.round_id} cx={index * step} cy={y(round.qber)} r="2" fill={round.aborted ? '#ff7a6b' : '#4fe3c7'} />
      ))}
    </svg>
  )
}

function LinkCard({ link, metrics }) {
  const { pool } = link
  const fill = pool.capacity ? Math.min(pool.available / pool.capacity, 1) : 0
  const state = !link.online ? ['Offline', 'text-space-coral'] : link.eavesdropper_flag
    ? ['Eavesdropper suspected', 'text-space-coral'] : pool.available === 0 ? ['Pool empty', 'text-space-gold'] : ['Online', 'text-space-teal']
  return (
    <li className="rounded border border-space-line/70 bg-space-void/60 p-4">
      <div className="flex items-baseline justify-between gap-3">
        <code className="text-sm text-space-text">{link.link_id}</code>
        <span className={`font-mono text-[10px] uppercase tracking-[0.08em] ${state[1]}`}>{state[0]}</span>
      </div>
      <p className="mt-1 font-mono text-[10px] text-space-dim">{link.endpoint_a} ↔ {link.endpoint_b}</p>

      <div className="mt-3 text-xs text-space-muted">
        <div className="flex justify-between"><span>Key pool</span><span className="text-space-text">{pool.available} / {pool.capacity}</span></div>
        <div className="mt-1 h-1.5 overflow-hidden rounded bg-space-line/60">
          <div className="h-full bg-space-teal" style={{ width: `${Math.max(fill * 100, pool.available ? 2 : 0)}%` }} />
        </div>
      </div>

      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-space-muted">
        <dt>Last QBER</dt>
        <dd className={`text-right ${link.last_qber != null && link.last_qber > QBER_LIMIT ? 'text-space-coral' : 'text-space-text'}`}>{percent(link.last_qber)}</dd>
        <dt>Rounds aborted</dt><dd className="text-right text-space-text">{link.rounds_aborted} / {link.rounds_total}</dd>
        <dt>Keys generated</dt><dd className="text-right text-space-text">{link.keys_generated_total}</dd>
        <dt>PQC fallbacks</dt><dd className="text-right text-space-text">{link.fallback_count}</dd>
        <dt>Blocked downgrades</dt><dd className={`text-right ${link.blocked_count ? 'text-space-gold' : 'text-space-text'}`}>{link.blocked_count}</dd>
      </dl>
      {link.last_abort_reason && <p className="mt-2 text-[11px] text-space-coral">Last abort: {label(link.last_abort_reason)}</p>}
      <QberTrend history={metrics?.qber_history} />
    </li>
  )
}

export function QkdPanel({ refreshKey }) {
  const [data, setData] = useState(null)
  const [unavailable, setUnavailable] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const load = async () => {
      try {
        const [status, metrics, audit] = await Promise.all([
          api.qkdStatus(controller.signal), api.qkdMetrics(controller.signal), api.qkdAudit(controller.signal),
        ])
        setData({ status, metrics: new Map(metrics.links.map((link) => [link.link_id, link])), audit })
        setUnavailable(false)
      } catch {
        if (!controller.signal.aborted) setUnavailable(true)
      }
    }
    load()
    const timer = window.setInterval(load, POLL_MS)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [refreshKey])

  if (!data) return null
  const { status, metrics, audit } = data

  return (
    <section className="relative mx-auto max-w-[1680px] px-5 pb-8 sm:px-8 lg:px-10" aria-label="Quantum key distribution">
      <div className="panel panel--notch p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h2 className="font-display text-lg text-space-text">Quantum key distribution</h2>
            {status.qkd_emulated && <span className="hud-chip text-space-gold">EMULATED</span>}
            {unavailable && <span className="hud-chip text-space-coral">STALE</span>}
          </div>
          <div className="flex flex-wrap gap-x-5 gap-y-1 font-mono text-[10px] tracking-[0.06em] text-space-muted">
            <span>PQC fallback <b className={status.pqc_configured ? 'text-space-teal' : 'text-space-coral'}>{status.pqc_configured ? 'READY' : 'NOT CONFIGURED'}</b></span>
            <span>Rekey pending <b className="text-space-text">{status.rekey_pending}</b></span>
            <span title={status.audit_head}>
              Audit chain <b className={status.audit_valid ? 'text-space-teal' : 'text-space-coral'}>{status.audit_valid ? 'VERIFIED' : 'TAMPERED'}</b>
              <span className="ml-1 text-space-dim">{status.audit_head.slice(0, 10)}…</span>
            </span>
          </div>
        </div>

        <ul className="mt-5 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {status.links.map((link) => <LinkCard key={link.link_id} link={link} metrics={metrics.get(link.link_id)} />)}
        </ul>

        {audit.length > 0 && <>
          <h3 className="mt-6 font-display text-sm text-space-text">Audit log · latest events</h3>
          <ol className="mt-2 max-h-48 space-y-1 overflow-auto font-mono text-[10px] leading-5 text-space-muted">
            {audit.slice().reverse().map((event) => (
              <li key={event.seq} className="flex gap-3">
                <span className="w-8 shrink-0 text-space-dim">#{event.seq}</span>
                <span className="w-16 shrink-0 text-space-dim">{new Date(event.ts * 1000).toLocaleTimeString()}</span>
                <span className="w-36 shrink-0 text-space-text">{label(event.event)}</span>
                <span className="shrink-0">{event.link_id || '—'}</span>
                <span className="truncate text-space-dim" title={event.hash}>{event.hash.slice(0, 12)}</span>
              </li>
            ))}
          </ol>
        </>}
      </div>
    </section>
  )
}
