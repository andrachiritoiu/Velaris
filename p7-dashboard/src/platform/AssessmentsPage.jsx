import { useMemo, useState } from 'react'
import { LabResults } from '../components/LabResults'
import { clientName, keyLabel } from '../console/mission'
import { assessmentSummary, connectionStatus, findingStatus, routeRisks } from './status'
import { Badge, EmptyState, EvidenceLink, JobPanel, SearchField, Section, SummaryStrip } from './ui'

const fmtTime = (value) => (value ? new Date(value).toLocaleString() : '—')

export function AssessmentsPage({ platform, navigate, selectRoute }) {
  const { session, assessments, activeJob } = platform
  const [query, setQuery] = useState('')
  const [selectedHistory, setSelectedHistory] = useState(null)
  const summary = assessmentSummary(session)
  const job = activeJob?.type === 'assessment' ? activeJob : null

  const findings = useMemo(() => {
    const list = session?.findings || []
    if (!query) return list
    return list.filter((finding) => `${finding.route_id} ${finding.finding} ${finding.severity}`.toLowerCase().includes(query.toLowerCase()))
  }, [session, query])

  const retests = useMemo(() => (session?.results || []).filter((result) => result.test_name.startsWith('retest:')), [session])
  const selectedEntry = selectedHistory ? assessments.find((entry) => entry.id === selectedHistory) : null
  const assessmentRecord = assessments.find((entry) => entry.runId === session?.run.run_id)

  if (!session) {
    return (
      <EmptyState
        title="No assessments"
        body="Import infrastructure first. Assessments are recorded against a run's real scan and retest observations."
        action={<button type="button" className="btn btn--primary" onClick={() => navigate('import')}>Import Infrastructure</button>}
      />
    )
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight text-space-text">Findings, retests and history</h1>
          <p className="mt-1 text-[13px] text-space-muted">Current run {session.run.run_id} · stage {session.run.stage} · assessed {fmtTime(assessmentRecord?.timestamp)}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" onClick={() => navigate('topology')}>Open topology</button>
          <button type="button" className="btn" onClick={() => navigate('monitoring')}>Operational events</button>
        </div>
      </header>

      {job && <JobPanel job={job} />}

      {session.run.stage === 'imported' ? (
        <Section title="Current run" hint="No security assessment has run. Declared encryption is not evidence.">
          <p className="text-[13px] leading-relaxed text-space-muted">
            Select a connection on the topology and run an assessment, or assess the whole live network here. The
            backend scans every live route once per run and records the findings against it.
          </p>
          <button type="button" className="btn btn--primary mt-4" disabled={platform.busy || Boolean(activeJob)} onClick={() => platform.assess()}>
            Run security assessment
          </button>
        </Section>
      ) : (
        <>
          <SummaryStrip items={[
            { label: 'Findings', value: summary?.findings ?? 0, detail: 'Route-level security findings' },
            { label: 'Active critical', value: summary?.activeCritical ?? 0, tone: summary?.activeCritical ? 'text-space-coral' : 'text-space-text', detail: 'Readable traffic still unresolved' },
            { label: 'Resolved', value: summary?.resolved ?? 0, tone: summary?.resolved ? 'text-space-teal' : 'text-space-text', detail: 'Findings closed by verified retest' },
            { label: 'Retests passed', value: `${summary?.passed ?? 0}/${summary?.retests ?? 0}`, detail: 'Protected delivery verified' },
          ]} />

          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_420px]">
            <Section title="Current findings" hint="Findings from the current run's scan. Historical findings do not enable remediation." actions={<SearchField value={query} onChange={setQuery} placeholder="Search route or finding" label="Search findings" />}>
              {findings.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] border-collapse text-left text-[12px]">
                    <thead>
                      <tr className="border-b border-space-line text-[10px] uppercase tracking-[0.08em] text-space-dim">
                        <th scope="col" className="py-2 pr-3 font-medium">Route</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Finding</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Observed</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Severity</th>
                        <th scope="col" className="py-2 pr-3 font-medium">Status</th>
                        <th scope="col" className="py-2 font-medium">Evidence</th>
                      </tr>
                    </thead>
                    <tbody className="text-space-muted">
                      {findings.map((finding) => {
                        const route = session.topology.routes.find((item) => item.id === finding.route_id)
                        const plaintext = finding.observed_encryption === 'plaintext'
                        const state = findingStatus(session, finding)
                        return (
                          <tr key={`${finding.route_id}-${finding.finding}`} className="border-b border-space-line/60">
                            <td className="py-2 pr-3">
                              <button type="button" className="font-mono text-[11px] text-space-sky hover:underline" onClick={() => selectRoute(finding.route_id)}>{finding.route_id}</button>
                              {route && <span className="mt-0.5 block text-[10px] text-space-dim">{clientName(route.client_id)}</span>}
                            </td>
                            <td className="py-2 pr-3">{finding.finding.replaceAll('_', ' ')}</td>
                            <td className="py-2 pr-3">{plaintext ? 'Plaintext' : finding.observed_encryption || 'Unknown'}</td>
                            <td className="py-2 pr-3"><span className={plaintext ? 'text-space-coral' : 'text-space-gold'}>{plaintext ? 'critical' : finding.severity || 'warning'}</span></td>
                            <td className="py-2 pr-3"><span className={state === 'resolved' ? 'text-space-teal' : state === 'active' ? 'text-space-coral' : 'text-space-dim'}>{state}</span></td>
                            <td className="py-2">{finding.evidence_ref ? <EvidenceLink runId={session.run.run_id} reference={finding.evidence_ref}>Open</EvidenceLink> : '—'}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              ) : <p className="text-[13px] text-space-dim">No findings match this search.</p>}

              {session.risks?.length > 0 && (
                <div className="mt-4 border-t border-space-line pt-3">
                  <h3 className="text-[13px] font-medium text-space-text">Resilience warnings</h3>
                  <ul className="mt-2 space-y-2 text-[12px] leading-relaxed text-space-muted">
                    {session.risks.map((risk) => (
                      <li key={`${risk.client_id}-${risk.finding}`}>
                        <span className="text-space-gold">{risk.finding.replaceAll('_', ' ')}</span> · {clientName(risk.client_id)} — {risk.message}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </Section>

            <div className="space-y-4">
              <Section title="Retest observations" hint="Protected delivery is verified by the receiver, not by job completion.">
                {retests.length ? (
                  <ul className="space-y-2">
                    {retests.map((result) => (
                      <li key={result.evidence_ref || `${result.test_name}-${result.started_at}`} className="rounded-lg border border-space-line bg-space-panel px-3 py-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-[11px] text-space-text">{result.test_name.replace('retest:', '')}</span>
                          <span className={result.verdict === 'pass' ? 'text-[11px] text-space-teal' : 'text-[11px] text-space-coral'}>{result.verdict}</span>
                        </div>
                        <p className="mt-1 text-[11px] text-space-dim">
                          {result.observation?.data_cipher || 'no cipher reported'} · {result.observation?.key_source ? keyLabel(result.observation.key_source) : 'no key source'} · {fmtTime(result.completed_at)}
                        </p>
                        {result.evidence_ref && <div className="mt-1"><EvidenceLink runId={session.run.run_id} reference={result.evidence_ref}>Delivery evidence</EvidenceLink></div>}
                      </li>
                    ))}
                  </ul>
                ) : <p className="text-[13px] text-space-dim">No retest has run yet. Encrypt a vulnerable connection to trigger automatic validation.</p>}
              </Section>
              <Section title="Connections" hint="Select a connection to see its contextual action.">
                <ul className="max-h-80 space-y-1.5 overflow-y-auto pr-1">
                  {session.topology.routes.map((route) => {
                    const status = connectionStatus(session, route, activeJob)
                    return (
                      <li key={route.id}>
                        <button type="button" className="w-full rounded-lg border border-space-line bg-space-panel px-3 py-2 text-left transition-colors hover:border-space-edge"
                          onClick={() => selectRoute(route.id)}>
                          <span className="flex items-center justify-between gap-2">
                            <span className="truncate font-mono text-[11px] text-space-text">{route.id}</span>
                            <Badge status={status} />
                          </span>
                          <span className="mt-0.5 block text-[10px] text-space-dim">{clientName(route.client_id)} · {routeRisks(session, route).length} warning(s)</span>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              </Section>
            </div>
          </div>

          <details className="panel p-5 sm:p-6">
            <summary className="cursor-pointer text-[15px] font-medium text-space-text">Raw lab results and observations</summary>
            <div className="mt-4"><LabResults run={session} /></div>
          </details>
        </>
      )}

      <Section title="Assessment history" hint="Completed assessments recorded in this browser. Archived runs are shown as summaries; the backend keeps the run evidence.">
        {assessments.length ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[660px] border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-space-line text-[10px] uppercase tracking-[0.08em] text-space-dim">
                  <th scope="col" className="py-2 pr-3 font-medium">Assessment</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Topology</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Recorded</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Findings</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Critical</th>
                  <th scope="col" className="py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="text-space-muted">
                {assessments.map((entry) => (
                  <tr key={entry.id} className={`cursor-pointer border-b border-space-line/60 hover:bg-space-raised/60 ${entry.runId === session.run.run_id ? 'bg-space-raised/30' : ''}`}
                    onClick={() => setSelectedHistory(entry.id)}>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-space-text">{entry.runId?.slice(0, 8)}</td>
                    <td className="py-2.5 pr-3">{entry.topologyVersion}</td>
                    <td className="py-2.5 pr-3">{fmtTime(entry.timestamp)}</td>
                    <td className="py-2.5 pr-3">{entry.findings}</td>
                    <td className={`py-2.5 pr-3 ${entry.critical ? 'text-space-coral' : ''}`}>{entry.critical}</td>
                    <td className="py-2.5">{entry.runId === session.run.run_id ? 'Current run' : 'Archived summary'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="text-[13px] text-space-dim">No completed assessments have been recorded here yet.</p>}
        {selectedEntry && (
          <div className="mt-4 rounded-xl border border-space-line bg-space-panel p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="text-[11px] uppercase tracking-[0.1em] text-space-dim">Assessment summary</p>
                <p className="mt-1 font-mono text-[12px] text-space-text">{selectedEntry.runId}</p>
              </div>
              <button type="button" className="btn" onClick={() => setSelectedHistory(null)}>Close</button>
            </div>
            <dl className="mt-3 grid grid-cols-2 gap-2 text-[12px] text-space-muted sm:grid-cols-4">
              <div><dt className="text-[10px] uppercase text-space-dim">Routes</dt><dd>{selectedEntry.routes}</dd></div>
              <div><dt className="text-[10px] uppercase text-space-dim">Findings</dt><dd>{selectedEntry.findings}</dd></div>
              <div><dt className="text-[10px] uppercase text-space-dim">Passed retests</dt><dd>{selectedEntry.passed}</dd></div>
              <div><dt className="text-[10px] uppercase text-space-dim">Failed</dt><dd>{selectedEntry.failed}</dd></div>
            </dl>
            {selectedEntry.runId === session.run.run_id
              ? <button type="button" className="btn mt-3" onClick={() => navigate('topology')}>Open the current run in topology</button>
              : <p className="mt-3 text-[11px] leading-relaxed text-space-dim">This run is not loaded in the current session. Its summary is retained in browser history; the backend still holds its evidence.</p>}
          </div>
        )}
      </Section>
    </div>
  )
}
