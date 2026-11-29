import { useEffect, useState } from 'react'
import { api } from '../lib/api'

const STATUS_TONE = {
  PASS: 'text-space-teal',
  FAIL: 'text-space-coral',
  BLOCKED: 'text-space-gold',
  PENDING: 'text-space-gold',
  NOT_IMPLEMENTED: 'text-space-dim',
  NOT_TESTED: 'text-space-dim',
  NOT_APPLICABLE: 'text-space-dim',
}

const ALGORITHM_FIELDS = [
  ['key_establishment', 'Key establishment'],
  ['authentication', 'Authentication'],
  ['payload_encryption', 'Payload encryption'],
  ['key_derivation', 'Key derivation'],
]

const METRIC_FIELDS = [
  ['handshake_ms', 'Handshake'],
  ['key_generation_ms', 'Key generation'],
  ['key_encapsulation_ms', 'Key encapsulation'],
  ['key_decapsulation_ms', 'Key decapsulation'],
  ['signature_generation_ms', 'Signature generation'],
  ['signature_verification_ms', 'Signature verification'],
  ['key_derivation_ms', 'Key derivation'],
  ['payload_encryption_ms', 'Payload encryption'],
  ['payload_decryption_ms', 'Payload decryption'],
  ['qkd_to_pqc_recovery_ms', 'QKD-to-PQC recovery'],
  ['total_validation_ms', 'Total validation'],
]

function duration(value) {
  return value == null ? '—' : `${value.toFixed(3)} ms`
}

function StatusChip({ status }) {
  return <span className={`font-mono text-[10px] uppercase tracking-[0.08em] ${STATUS_TONE[status] || 'text-space-muted'}`}>{status}</span>
}

function AlgorithmRow({ label, value }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-space-line/50 py-2 text-xs">
      <span className="text-space-muted">{label}</span>
      <span className="text-right text-space-text">
        {value.algorithm}
        <span className="ml-2 font-mono text-[10px] text-space-dim">{value.used ? 'USED' : 'NOT OBSERVED'}</span>
        <span className="block text-[10px] text-space-dim">{value.provider}</span>
      </span>
    </div>
  )
}

export function SecurityReport({ runId, refreshKey }) {
  const [report, setReport] = useState(null)
  const [state, setState] = useState(runId ? 'loading' : 'empty')
  const [error, setError] = useState('')

  useEffect(() => {
    if (!runId) {
      setReport(null)
      setState('empty')
      return undefined
    }
    const controller = new AbortController()
    setState('loading')
    setError('')
    api.securityReport(runId)
      .then((value) => {
        if (controller.signal.aborted) return
        setReport(value)
        setState('ready')
      })
      .catch((problem) => {
        if (controller.signal.aborted) return
        setError(problem.message)
        setState('error')
      })
    return () => controller.abort()
  }, [runId, refreshKey])

  if (state === 'empty') return null
  if (state === 'loading') {
    return (
      <section className="mx-auto max-w-[1680px] px-5 pb-8 sm:px-8 lg:px-10" aria-label="Security validation report">
        <div className="panel panel--notch p-5 text-sm text-space-muted sm:p-6">Loading security validation evidence…</div>
      </section>
    )
  }
  if (state === 'error') {
    return (
      <section className="mx-auto max-w-[1680px] px-5 pb-8 sm:px-8 lg:px-10" aria-label="Security validation report">
        <div className="panel panel--notch p-5 text-sm text-space-coral sm:p-6" role="alert">
          Security report unavailable: {error}
        </div>
      </section>
    )
  }
  if (!report) return null

  const metadata = report.metadata
  const crypto = report.cryptographic_configuration
  const exportBase = `/api/security/reports/${encodeURIComponent(metadata.report_id)}/export`

  return (
    <section className="mx-auto max-w-[1680px] px-5 pb-8 sm:px-8 lg:px-10" aria-label="Security validation report">
      <div className="panel panel--notch p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="mt-2 font-display text-[22px] font-semibold text-space-text">Security validation report</h2>
            <p className="mt-1 text-xs text-space-muted">
              Evidence collected from the local execution; QKD is emulated and this is not production certification.
            </p>
          </div>
          <div className="text-right">
            <StatusChip status={report.overall_status} />
            <p className="mt-1 font-mono text-[10px] text-space-dim">Schema v{report.schema_version}</p>
          </div>
        </div>

        <div className="mt-5 grid gap-x-6 gap-y-2 border-y border-space-line/60 py-4 text-xs sm:grid-cols-2 xl:grid-cols-4">
          <div><span className="text-space-dim">Report</span><p className="break-all font-mono text-space-text">{metadata.report_id}</p></div>
          <div><span className="text-space-dim">Simulation</span><p className="break-all font-mono text-space-text">{metadata.simulation_id}</p></div>
          <div><span className="text-space-dim">Generated UTC</span><p className="font-mono text-space-text">{metadata.generated_at}</p></div>
          <div><span className="text-space-dim">Mode</span><p className="font-mono text-space-text">{metadata.simulation_mode} · {metadata.scenario_identifier || '—'}</p></div>
        </div>

        <div className="mt-5 grid gap-5 lg:grid-cols-2">
          <section aria-label="Cryptographic configuration">
            <h3 className="font-display text-sm text-space-text">Cryptographic configuration</h3>
            <div className="mt-2">
              {ALGORITHM_FIELDS.map(([key, label]) => <AlgorithmRow key={key} label={label} value={crypto[key]} />)}
              <div className="flex justify-between py-2 text-xs"><span className="text-space-muted">QKD</span><span className="text-space-text">{crypto.qkd_emulated ? 'EMULATED' : 'NOT EMULATED'}</span></div>
            </div>
          </section>

          <section aria-label="Performance measurements">
            <h3 className="font-display text-sm text-space-text">Performance measurements</h3>
            <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
              {METRIC_FIELDS.map(([key, label]) => (
                <div key={key} className="flex justify-between gap-2 border-b border-space-line/40 py-1">
                  <dt className="text-space-muted">{label}</dt><dd className="text-right font-mono text-space-text">{duration(report.performance[key])}</dd>
                </div>
              ))}
            </dl>
          </section>
        </div>

        <section className="mt-6" aria-label="Security validation checks">
          <h3 className="font-display text-sm text-space-text">Security validation</h3>
          <ul className="mt-2 space-y-2">
            {report.validation_checks.map((check) => (
              <li key={check.check_id} className="rounded border border-space-line/60">
                <details>
                  <summary className="flex cursor-pointer flex-wrap items-baseline justify-between gap-2 px-3 py-2.5 text-xs">
                    <span className="text-space-text">{check.title}</span>
                    <span className="flex items-center gap-3"><span className="font-mono text-[10px] text-space-dim">{duration(check.duration_ms)}</span><StatusChip status={check.status} /></span>
                  </summary>
                  <div className="border-t border-space-line/50 px-3 py-3 text-xs leading-5 text-space-muted">
                    <p><span className="text-space-dim">Expected:</span> {check.expected}</p>
                    <p className="mt-1"><span className="text-space-dim">Observed:</span> {check.observed}</p>
                    <p className="mt-1"><span className="text-space-dim">Evidence:</span> {check.evidence_source}</p>
                    {check.error && <p className="mt-1 text-space-coral">Error: {check.error}</p>}
                    <pre className="mt-2 overflow-auto rounded bg-space-void/60 p-2 font-mono text-[10px] text-space-dim">{JSON.stringify(check.details, null, 2)}</pre>
                  </div>
                </details>
              </li>
            ))}
          </ul>
        </section>

        {Array.isArray(report.simulation_context?.data_provenance) && report.simulation_context.data_provenance.length > 0 && (
          <section className="mt-6" aria-label="EU space data provenance">
            <h3 className="font-display text-sm text-space-text">Data provenance</h3>
            <p className="mt-1 text-xs text-space-muted">Each source is classified by how it was used. Only sources marked USED can influence a finding.</p>
            <ul className="mt-2 space-y-2">
              {report.simulation_context.data_provenance.map((item) => (
                <li key={item.source} className="border-b border-space-line/60 pb-2 text-xs last:border-0">
                  <div className="flex flex-wrap justify-between gap-2">
                    <span className="text-space-text">{item.source}</span>
                    <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-space-muted">{item.classification} · {item.used_in_assessment ? 'USED' : 'NOT USED'}</span>
                  </div>
                  {item.dataset && <p className="mt-0.5 text-space-muted">{item.dataset}</p>}
                  {item.derivation && <p className="mt-0.5 text-space-muted">{item.derivation}</p>}
                  <p className="mt-0.5 text-[10px] text-space-dim">Simulated: {item.simulated ? 'yes' : 'no'}</p>
                  {item.sha256 && <p className="mt-0.5 break-all font-mono text-[10px] text-space-dim">SHA-256: {item.sha256}</p>}
                  {item.impact && <p className="mt-0.5 text-space-muted">{item.impact}</p>}
                  {item.reason && <p className="mt-0.5 text-space-gold">{item.reason}</p>}
                </li>
              ))}
            </ul>
          </section>
        )}

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-space-line/60 pt-4">
          <div className="text-xs leading-5 text-space-muted">
            <p><span className="text-space-dim">SHA-256 digest:</span> <code className="break-all font-mono text-[10px]">{report.digest || '—'}</code></p>
            <p className="mt-1 text-space-dim">Integrity digest only; not a digital signature or proof of authenticity.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <a className="btn" href={`${exportBase}/json`} target="_blank" rel="noreferrer">Export JSON</a>
            <a className="btn" href={`${exportBase}/pdf`} target="_blank" rel="noreferrer">Export PDF</a>
          </div>
        </div>

        <div className="mt-4 text-[11px] leading-5 text-space-dim">
          {report.limitations.map((item) => <p key={item}>· {item}</p>)}
        </div>
      </div>
    </section>
  )
}
