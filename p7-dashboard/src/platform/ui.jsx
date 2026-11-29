import { Component, useEffect, useState } from 'react'
import { routeEndpoints, STATUS_LEGEND, TONE, TONE_DOT, evidenceUrl } from './status'

export class ErrorBoundary extends Component {
  state = { failed: false, message: '' }

  static getDerivedStateFromError(error) {
    return { failed: true, message: error?.message || 'Unknown rendering error' }
  }

  componentDidCatch(error, info) {
    console.error('Platform section failed to render', error, info)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="panel p-6" role="alert">
        <h2 className="text-[18px] font-semibold text-space-text">This section could not be rendered</h2>
        <p className="mt-2 max-w-xl text-[13px] leading-relaxed text-space-muted">
          The backend and the run data are unaffected. Reload the page, or return to the overview and open another
          workspace.
        </p>
        <details className="mt-3 text-[12px] text-space-dim">
          <summary className="cursor-pointer text-space-muted">Technical detail</summary>
          <p className="mt-1 break-words font-mono text-[11px]">{this.state.message}</p>
        </details>
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" className="btn btn--primary" onClick={() => window.location.reload()}>Reload the page</button>
          <a className="btn" href="#overview">Return to overview</a>
        </div>
      </div>
    )
  }
}

export function Badge({ status, className = '' }) {
  if (!status) return null
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium leading-5 ${TONE[status.tone] || TONE.neutral} ${className}`}>
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full" style={{ background: TONE_DOT[status.tone] || TONE_DOT.neutral }} />
      {status.label}
    </span>
  )
}

export function StatusDot({ tone = 'neutral', label }) {
  return (
    <span className="inline-flex items-center gap-2 text-[12px] text-space-muted">
      <span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ background: TONE_DOT[tone] || TONE_DOT.neutral }} />
      {label}
    </span>
  )
}

export function StatusLegend() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-[11px] text-space-dim" aria-label="Security status legend">
      {STATUS_LEGEND.map(([tone, label]) => (
        <li key={tone} className="inline-flex items-center gap-1.5">
          <span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ background: TONE_DOT[tone] }} />
          {label}
        </li>
      ))}
    </ul>
  )
}

// A rule-separated summary band: one surface, no per-metric cards and no
// oversized hero numerals. The design system allows separators, not card grids.
export function SummaryStrip({ items, className = '', columns = 4 }) {
  const columnsClass = { 2: 'sm:grid-cols-2', 3: 'sm:grid-cols-3', 4: 'sm:grid-cols-4' }[columns] || 'sm:grid-cols-4'
  return (
    <dl className={`grid grid-cols-2 border-y border-space-line bg-space-panel/40 ${columnsClass} ${className}`}>
      {items.map((item, index) => (
        <div key={item.label}
          className={`px-4 py-3 ${index % 2 === 1 ? 'border-l border-space-line' : ''} ${index >= 2 ? 'border-t border-space-line' : ''} sm:border-t-0 ${index > 0 ? 'sm:border-l sm:border-space-line' : ''}`}>
          <dt className="text-[10px] uppercase tracking-[0.12em] text-space-dim">{item.label}</dt>
          <dd className={`mt-1 text-[16px] font-medium leading-tight ${item.tone || 'text-space-text'}`}>{item.value}</dd>
          {item.detail && <dd className="mt-1 text-[11px] leading-snug text-space-dim">{item.detail}</dd>}
        </div>
      ))}
    </dl>
  )
}

export function Section({ title, hint, actions, children, className = '' }) {
  return (
    <section className={`panel min-w-0 p-5 sm:p-6 ${className}`}>
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-[17px] font-semibold leading-tight text-space-text">{title}</h2>}
            {hint && <p className="mt-1 text-[12px] leading-relaxed text-space-dim">{hint}</p>}
          </div>
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  )
}

export function EmptyState({ title, body, action, secondary, className = '' }) {
  return (
    <div className={`rounded-xl border border-dashed border-space-edge bg-space-panel/60 px-5 py-8 text-center ${className}`}>
      <p className="text-[16px] font-medium text-space-text">{title}</p>
      {body && <p className="mx-auto mt-2 max-w-lg text-[13px] leading-relaxed text-space-muted">{body}</p>}
      {(action || secondary) && (
        <div className="mt-5 flex flex-wrap justify-center gap-2.5">
          {action}
          {secondary}
        </div>
      )}
    </div>
  )
}

export function KeyValue({ rows }) {
  return (
    <dl>
      {rows.filter(Boolean).map(([key, value]) => (
        <div key={key} className="readout-row">
          <dt>{key}</dt>
          <dd className="text-right">{value ?? '—'}</dd>
        </div>
      ))}
    </dl>
  )
}

export function EndpointChain({ topology, route, compact = false }) {
  const endpoints = routeEndpoints(topology, route)
  return (
    <ol className={`flex flex-wrap items-center gap-1.5 ${compact ? 'text-[11px]' : 'text-[12px]'}`} aria-label="Connection endpoints">
      {endpoints.map((endpoint, index) => (
        <li key={endpoint.kind} className="inline-flex items-center gap-1.5">
          {index > 0 && <span aria-hidden="true" className="text-space-dim">→</span>}
          <span className="rounded-md border border-space-line bg-space-panel px-1.5 py-0.5 text-space-muted" title={endpoint.kind}>
            {endpoint.label}
          </span>
        </li>
      ))}
    </ol>
  )
}

export function EvidenceLink({ runId, reference, children = 'Evidence' }) {
  if (!reference) return null
  return (
    <a className="text-[11px] text-space-sky underline decoration-space-sky/40 underline-offset-2 hover:text-space-teal"
      href={evidenceUrl(runId, reference)} target="_blank" rel="noreferrer" title={reference}>
      {children}
    </a>
  )
}

export function useElapsed(startedAt, active = true) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!active) return undefined
    const timer = window.setInterval(() => setNow(Date.now()), 500)
    return () => window.clearInterval(timer)
  }, [active])
  if (!startedAt) return null
  const seconds = Math.max(0, (now - new Date(startedAt).getTime()) / 1000)
  if (seconds < 60) return `${seconds.toFixed(seconds < 10 ? 1 : 0)}s`
  return `${Math.floor(seconds / 60)}m ${String(Math.floor(seconds % 60)).padStart(2, '0')}s`
}

const PHASE_LABELS = {
  scan: 'Scan live routes', protect: 'Apply protection', retest: 'Re-test protected traffic',
  incident: 'Declare incident', optimize: 'Plan recovery', execute: 'Execute recovery',
  validate: 'Validate delivery', report: 'Generate report',
}

export function JobPanel({ job, className = '' }) {
  const elapsed = useElapsed(job?.startedAt, job?.status === 'running')
  if (!job) return null
  const phases = job.phases || []
  const runningIndex = phases.findIndex((phase) => phase.status === 'running')
  const completedCount = phases.filter((phase) => phase.status === 'completed').length
  const currentPhase = runningIndex >= 0 ? phases[runningIndex] : null
  return (
    <div className={`rounded-xl border border-space-line bg-space-panel px-4 py-4 ${className}`} aria-live="polite">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[11px] uppercase tracking-[0.12em] text-space-dim">{job.status === 'running' ? 'Running operation' : job.status === 'failed' ? 'Operation failed' : 'Operation complete'}</p>
          <p className="mt-1 break-words text-[14px] font-medium text-space-text">{job.label}</p>
        </div>
        <span className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[11px] ${job.status === 'failed' ? TONE.critical : job.status === 'running' ? TONE.info : TONE.success}`}>
          {job.status}
        </span>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-[11px] text-space-dim">
        <div><dt className="inline">Job </dt><dd className="inline font-mono text-space-muted">{job.id.slice(0, 18)}</dd></div>
        <div><dt className="inline">Elapsed </dt><dd className="inline text-space-muted">{elapsed || '—'}</dd></div>
        {job.connectionId && <div className="col-span-2"><dt className="inline">Connection </dt><dd className="inline font-mono text-space-muted">{job.connectionId}</dd></div>}
      </dl>
      {job.status === 'running' && (
        <>
          {currentPhase && phases.length > 0 && (
            <p className="mt-3 text-[12px] text-space-muted">
              <span className="text-space-dim">Current step </span>
              <span className="text-space-text">{PHASE_LABELS[currentPhase.id] || currentPhase.id}</span>
              <span className="text-space-dim"> · {completedCount} of {phases.length} done</span>
            </p>
          )}
          <div className="mt-2 h-1 overflow-hidden rounded-full bg-space-line" role="progressbar" aria-label="Operation in progress" aria-valuetext="indeterminate">
            <div className="h-full w-1/3 animate-pulse rounded-full bg-space-sky motion-reduce:animate-none" />
          </div>
        </>
      )}
      {job.phases?.length > 0 && (
        <ol className="mt-3 space-y-1.5" aria-label="Operation phases">
          {job.phases.map((phase) => (
            <li key={phase.id} className="flex items-center justify-between gap-2 text-[12px]">
              <span className="inline-flex items-center gap-2 text-space-muted">
                <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full" style={{ background: phase.status === 'completed' ? TONE_DOT.success : phase.status === 'running' ? TONE_DOT.info : phase.status === 'failed' ? TONE_DOT.critical : TONE_DOT.neutral }} />
                {PHASE_LABELS[phase.id] || phase.id}
              </span>
              <span className="text-[11px] text-space-dim">{phase.status}</span>
            </li>
          ))}
        </ol>
      )}
      {job.error && <p className="mt-3 text-[12px] leading-relaxed text-space-coral">{job.error}</p>}
      {job.status === 'completed' && <p className="mt-3 text-[11px] text-space-dim">The backend confirmed this operation. Security success is shown by the connection status, not by job completion.</p>}
    </div>
  )
}

export function EventFeed({ events, limit = 12, empty = 'No events recorded yet.' }) {
  const list = events.slice(0, limit)
  if (!list.length) return <p className="text-[13px] text-space-dim">{empty}</p>
  return (
    <ol className="space-y-3" aria-label="Event timeline">
      {list.map((event) => (
        <li key={event.id} className="flex gap-3">
          <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 rounded-full" style={{ background: TONE_DOT[event.tone] || TONE_DOT.neutral }} />
          <div className="min-w-0">
            <p className="text-[13px] leading-snug text-space-text">{event.title}</p>
            <p className="mt-0.5 break-words text-[11px] text-space-dim">
              {event.time ? new Date(event.time).toLocaleString() : ''}{event.detail ? ` · ${event.detail}` : ''}
            </p>
          </div>
        </li>
      ))}
    </ol>
  )
}

export function SearchField({ value, onChange, placeholder = 'Search', label = 'Search' }) {
  return (
    <label className="block">
      <span className="sr-only">{label}</span>
      <input type="search" value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder}
        className="w-full rounded-lg border border-space-edge bg-space-void px-3 py-2 text-[13px] text-space-text placeholder:text-space-dim focus:border-space-sky focus:outline-none" />
    </label>
  )
}

export function SelectField({ value, onChange, options, label }) {
  return (
    <label className="block">
      <span className="sr-only">{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)}
        className="w-full rounded-lg border border-space-edge bg-space-void px-3 py-2 text-[13px] text-space-text focus:border-space-sky focus:outline-none">
        {options.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
      </select>
    </label>
  )
}

export function Spinner({ label = 'Loading' }) {
  return (
    <span className="inline-flex items-center gap-2 text-[12px] text-space-dim" role="status">
      <span aria-hidden="true" className="h-3 w-3 animate-spin rounded-full border border-space-sky border-t-transparent motion-reduce:animate-none" />
      {label}
    </span>
  )
}
