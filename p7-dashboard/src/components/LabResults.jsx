import { label } from '../lib/lab'

function duration(seconds) {
  if (seconds == null) return '—'
  return seconds < 0.01 ? `${(seconds * 1000).toFixed(1)} ms` : `${seconds.toFixed(2)} s`
}

function EvidenceLink({ basePath, reference, children }) {
  return (
    <a className="ml-2 font-mono text-space-teal hover:underline" href={basePath + encodeURIComponent(reference)} target="_blank" rel="noreferrer" title={reference}>
      {children}
    </a>
  )
}

export function LabResults({ run }) {
  const { run: runState, incident, findings = [], plan, results = [], report, events = [], risks = [] } = run
  const evidencePath = `/api/runs/${encodeURIComponent(runState.run_id)}/evidence/`
  const crypto = run.crypto_map
  const keyProviders = run.key_providers || []
  const cost = report?.estimated_cost
  const customScan = runState.topology_version?.startsWith('custom-') && runState.stage !== 'imported'
  if (!customScan && !incident && !findings.length && !results.length && !plan && !report && !keyProviders.length && !risks.length) return null
  const scanned = new Set(findings.map((finding) => finding.route_id))
  const unchecked = customScan ? run.topology.routes.filter((route) => !scanned.has(route.id)) : []
  const retests = new Map(results.filter((result) => result.test_name.startsWith('retest:') && result.observation)
    .map((result) => [result.observation.route_id, result]))
  const previews = [
    ['Plaintext before protection', 'PLAINTEXT_CANARY'], ['Encrypted frame after protection', 'ACCEPTED'],
  ].flatMap(([title, outcome]) => {
    const event = events.find((item) => item.type === 'receiver_verdict' && item.outcome === outcome && item.wire_preview)
    return event ? [{ title, ...event.wire_preview }] : []
  })
  return (
    <section className="relative mx-auto grid max-w-[1680px] gap-5 px-5 pb-8 sm:px-8 lg:grid-cols-2 lg:px-10" aria-label="Lab results">
      <div className="panel panel--notch min-w-0 p-5 sm:p-6">
        <h2 className="font-display text-lg text-space-text">{customScan ? 'Traffic scan' : 'Findings and incident'}</h2>
        {customScan && <p className="mt-1 text-xs text-space-muted">Synthetic lab probes for this topology</p>}
        {risks.length > 0 && <>
          <h3 className="mt-4 font-display text-sm text-space-text">Topology risks · P2 graph</h3>
          <ul className="mt-2 space-y-2 text-xs leading-5 text-space-muted" aria-label="Topology risks">
            {risks.map((risk) => (
              <li key={`${risk.client_id}-${risk.finding}`}>
                <span className={`mr-2 font-mono ${risk.severity === 'high' ? 'text-space-coral' : 'text-space-gold'}`}>{label(risk.finding)}</span>
                {risk.message}
              </li>
            ))}
          </ul>
        </>}
        {incident && <p className="mt-2 text-sm text-space-gold">{label(incident.type)} · {incident.target_id}</p>}
        <ul className="mt-4 space-y-2 text-xs leading-5 text-space-muted">
          {findings.map((finding, index) => {
            const reference = run.scan_evidence?.[finding.route_id] || finding.evidence_ref
            const plaintext = finding.observed_encryption === 'plaintext'
            const encrypted = finding.observed_encryption === 'aes_256_gcm'
            const retest = retests.get(finding.route_id)
            return (
            <li key={`${finding.route_id}-${index}`}>
              <span className="mr-2 font-mono text-space-text">{finding.route_id}</span>
              <strong className={plaintext ? 'text-space-coral' : encrypted ? 'text-space-teal' : 'text-space-gold'}>
                {plaintext ? 'Plaintext observed' : encrypted ? 'AES-256-GCM verified' : 'Encryption inconclusive'}
              </strong>
              {encrypted && finding.observation?.key_source && <> · {label(finding.observation.key_source)}</>}
              {!plaintext && !encrypted && <> · {label(finding.finding)}</>}
              {reference?.startsWith('p6-') && (
                <EvidenceLink basePath={evidencePath} reference={reference}>Scan evidence</EvidenceLink>
              )}
              {plaintext && finding.recommended_encryption === 'aes_256_gcm' && (
                <span className="block">Apply AES-256-GCM. {finding.recommended_key_source
                  ? `Available policy-approved key source on this route: ${label(finding.recommended_key_source)}.`
                  : 'Configure an eligible key provider or add a policy-approved backup route.'}</span>
              )}
              {retest?.verdict === 'pass' && retest.observation.data_cipher === 'aes_256_gcm' && (
                <span className="block text-space-teal">Retest verified AES-256-GCM · {label(retest.observation.key_source)}</span>
              )}
            </li>
            )
          })}
          {unchecked.map((route) => <li key={route.id}><code className="mr-2 text-space-text">{route.id}</code>Standby · no baseline traffic probe</li>)}
        </ul>
        {previews.length > 0 && (
          <dl className="mt-4 space-y-2 text-xs text-space-muted">
            {previews.map((preview) => (
              <div key={preview.title}>
                <dt className="text-space-text">{preview.title} · {preview.encoding}</dt>
                <dd className="break-all font-mono">{preview.value}</dd>
              </div>
            ))}
          </dl>
        )}
        {results.length > 0 && <>
          <h3 className="mt-5 font-display text-sm text-space-text">Receiver evidence</h3>
          <ul className="mt-2 max-h-52 space-y-2 overflow-auto text-xs text-space-muted">
          {results.map((result, index) => (
            <li key={result.evidence_ref || `${result.test_name}-${index}`} className="break-words">
              <span className={result.verdict === 'pass' ? 'mr-2 text-space-teal' : 'mr-2 text-space-gold'}>{label(result.verdict)}</span>
              {result.test_name}
              {result.evidence_ref?.startsWith('p6-') && (
                <EvidenceLink basePath={evidencePath} reference={result.evidence_ref}>Evidence</EvidenceLink>
              )}
              {result.observed != null && <span className="block text-space-dim">Observed {String(result.observed)}</span>}
              {result.observation && <span className="block text-space-dim">{label(result.observation.receiver_outcome)} · {result.observation.observed_hops.join(' → ')}</span>}
            </li>
          ))}
          </ul>
        </>}
      </div>

      {(plan || report || crypto || keyProviders.length > 0) && (
      <div className="panel panel--notch min-w-0 p-5 sm:p-6">
        <h2 className="font-display text-lg text-space-text">{report ? 'Recovery outcomes' : plan ? 'Recovery plan' : 'Cryptography'}</h2>
        {report && <div className="mt-3 overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs text-space-muted">
            <thead className="border-b border-space-line/80 text-space-text">
              <tr><th className="py-2 pr-3">Client</th><th className="pr-3">Key source</th><th className="pr-3">Observed</th><th className="pr-3">RTO</th><th>SLA</th></tr>
            </thead>
            <tbody>
              {report.restorations.map((row) => {
                const allocation = plan?.allocations.find((item) => item.client_id === row.client_id)
                return (
                  <tr key={row.client_id} className="border-b border-space-line/50">
                    <td className="py-2 pr-3 font-mono text-space-text">{row.client_id}</td>
                    <td className="pr-3">{allocation ? label(allocation.key_source) : '—'}</td>
                    <td className="pr-3">{duration(row.observed_restore_seconds)}</td>
                    <td className="pr-3">{duration(row.rto_seconds)}</td>
                    <td>{row.sla_met == null ? '—' : row.sla_met ? 'Met' : 'Missed'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>}
        {cost && <p className="mt-3 text-xs text-space-muted">Estimated cost {cost.amount} {cost.currency}</p>}
        {!report && plan && (
          <ul className="mt-3 space-y-1 text-xs leading-5 text-space-muted" aria-label="Planned allocations">
            {plan.allocations.map((allocation) => (
              <li key={allocation.client_id}><code className="mr-2 text-space-text">{allocation.client_id}</code>{allocation.route_id} · {label(allocation.key_source)}</li>
            ))}
          </ul>
        )}
        {plan?.rejected_routes.length > 0 && (
          <ul className="mt-4 max-h-28 space-y-1 overflow-auto text-xs leading-5 text-space-muted" aria-label="Rejected routes">
            {plan.rejected_routes.map((route, index) => (
              <li key={`${route.route_id}-${index}`}><code className="mr-2 text-space-gold">{route.route_id}</code>{route.reason}</li>
            ))}
          </ul>
        )}
        {(crypto || keyProviders.length > 0) && (
          <section className="mt-5 border-t border-space-line/70 pt-4 text-xs leading-5 text-space-muted">
            <h3 className="font-display text-sm text-space-text">Key availability</h3>
            {crypto && <p className="mt-1">Emulated QKD inventory · {crypto.qkd_keys_available} keys</p>}
            <ul className="mt-1">
              {keyProviders.map((provider) => (
                <li key={provider.id}><code className="mr-2 text-space-text">{provider.id}</code>{label(provider.source)} · {label(provider.status)}</li>
              ))}
            </ul>
          </section>
        )}
        {report?.limitations.length > 0 && <p className="mt-4 text-xs leading-5 text-space-muted">{report.limitations.join(' ')}</p>}
      </div>
      )}
    </section>
  )
}
