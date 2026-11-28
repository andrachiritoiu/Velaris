import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { label } from '../lib/lab'

const analysisLabels = {
  local_model_assisted: 'Prioritized by the local model',
  model_unavailable: 'Playbook brief · local model unavailable',
  playbook: 'Playbook brief',
}

function serviceSummary(service) {
  const met = service.sla_met == null ? '' : service.sla_met ? ' · RTO met' : ' · RTO missed'
  const duration = service.observed_restore_seconds == null ? '' : ` · ${service.observed_restore_seconds.toFixed(3)} s restored`
  const reasons = service.reasons.length && service.status !== 'restored' ? ` · ${service.reasons.map(label).join(', ')}` : ''
  const route = service.route_id ? ` · ${service.route_id}` : ''
  const method = service.key_source ? ` · ${label(service.key_source)}` : ''
  return `Priority ${service.priority} · ${label(service.status)}${route}${method} · RTO ${service.rto_seconds} s${duration}${met}${reasons}`
}

function saveBrief(brief) {
  const safeLine = (value) => value.replace(/[\r\n\t]+/g, ' ')
  const source = (item) => item.evidence_ref ? ` [evidence ${item.evidence_ref}]` : ''
  const lines = [
    'OrbitalShield SOC and incident response brief',
    `Run ${brief.run_id} | revision ${brief.source_revision} | ${brief.generated_at}`,
    analysisLabels[brief.analysis], brief.summary, '',
    'FINDINGS', ...brief.facts.map((item) => `${item.observed_at || 'Time not recorded'} — ${item.description}${source(item)}`), '',
    'SERVICE STATUS', ...brief.services.map((item) => `${item.client_id} — ${serviceSummary(item)}${source(item)}`), '',
    'RESPONSE ACTIONS FOR OPERATOR REVIEW',
    ...brief.actions.flatMap((item) => [`${item.phase} / ${item.owner} — ${item.action}`, `Completion check — ${item.completion_check}`]), '',
    'OPEN QUESTIONS AND LIMITATIONS', ...brief.gaps,
  ]
  const url = URL.createObjectURL(new Blob([lines.map(safeLine).join('\n')], { type: 'text/plain;charset=utf-8' }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `orbitalshield-soc-brief-${brief.run_id}.txt`
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function ResponseBrief({ runId }) {
  const [brief, setBrief] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const active = useRef(null)
  useEffect(() => () => active.current?.abort(), [])

  async function generate() {
    if (active.current) return
    const request = new AbortController()
    active.current = request
    setBusy(true)
    setError('')
    try {
      setBrief(await api.responseBrief(runId, request.signal))
    } catch (problem) {
      if (!request.signal.aborted) setError(problem.message)
    } finally {
      active.current = null
      if (!request.signal.aborted) setBusy(false)
    }
  }

  const evidenceLink = (item) => item.evidence_ref && (
    <a href={`/api/runs/${encodeURIComponent(runId)}/evidence/${encodeURIComponent(item.evidence_ref)}`}
      className="ml-2 text-space-teal hover:underline" target="_blank" rel="noreferrer">Evidence</a>
  )

  return (
    <section className="relative mx-auto max-w-[1680px] px-5 pb-8 sm:px-8 lg:px-10" aria-label="Incident response brief">
      <div className="panel panel--notch space-y-4 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-lg text-space-text">SOC and incident response</h2>
          <div className="flex flex-wrap gap-2">
            <button className="btn btn--teal" type="button" onClick={generate} disabled={busy}>{busy ? 'Generating…' : 'Generate SOC brief'}</button>
            {brief && <button className="btn" type="button" onClick={() => saveBrief(brief)}>Download brief</button>}
          </div>
        </div>
        {error && <p role="alert" className="text-sm text-space-coral">{error}</p>}
        {brief && <>
          <p className="text-sm text-space-text">{brief.summary}</p>
          <p className="text-xs text-space-muted">{analysisLabels[brief.analysis]} · Run revision {brief.source_revision} · Operator review required</p>
          <div className="grid gap-5 text-xs leading-5 text-space-muted md:grid-cols-2">
            <div>
              <h3 className="font-display text-sm text-space-text">Findings and evidence</h3>
              <ul className="mt-2 space-y-1.5">
                {brief.facts.map((fact, index) => <li key={index}>
                  {fact.observed_at && <time dateTime={fact.observed_at}>{new Date(fact.observed_at).toISOString()} · </time>}
                  {fact.description}{evidenceLink(fact)}
                </li>)}
              </ul>
              <h3 className="mt-4 font-display text-sm text-space-text">Service status</h3>
              <ul className="mt-2 space-y-1.5">
                {brief.services.map((service) => <li key={service.client_id}>
                  <strong className="mr-2 text-space-text">{service.client_id}</strong>{serviceSummary(service)}{evidenceLink(service)}
                </li>)}
              </ul>
            </div>
            <div>
              <h3 className="font-display text-sm text-space-text">Response actions</h3>
              <ol className="mt-2 list-decimal space-y-2.5 pl-5">
                {brief.actions.map((item) => <li key={item.id}>
                  <strong className="text-space-text">{item.phase} · {item.owner}</strong>
                  <span className="block">{item.action}</span>
                  <span className="block text-space-dim">Completion check · {item.completion_check}</span>
                </li>)}
              </ol>
            </div>
          </div>
          {brief.gaps.length > 0 && <div className="text-xs leading-5 text-space-muted">
            <h3 className="font-display text-sm text-space-text">Open questions and limitations</h3>
            <ul className="mt-2 list-disc space-y-1 pl-5">{brief.gaps.map((gap, index) => <li key={index}>{gap}</li>)}</ul>
          </div>}
        </>}
      </div>
    </section>
  )
}
