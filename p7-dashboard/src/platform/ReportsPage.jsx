import { ResponseBrief } from '../components/ResponseBrief'
import { SecurityReport } from '../components/SecurityReport'
import { clientName, keyLabel } from '../console/mission'
import { EuSpaceData } from './EuSpaceData'
import { EmptyState, EvidenceLink, JobPanel, Section } from './ui'

const fmtTime = (value) => (value ? new Date(value).toLocaleString() : '—')

export function ReportsPage({ platform, navigate, euSpace }) {
  const { session, activeJob } = platform
  if (!session) {
    return (
      <EmptyState
        title="No reports"
        body="Reports are built from a run's real findings, protection, recovery and validation evidence. Import infrastructure and complete the lifecycle first."
        action={<button type="button" className="btn btn--primary" onClick={() => navigate('import')}>Import Infrastructure</button>}
      />
    )
  }

  const job = activeJob?.type === 'report' ? activeJob : null
  const report = session.report
  const canGenerate = ['validated', 'reported'].includes(session.run.stage)

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight text-space-text">Evidence and exports</h1>
          <p className="mt-1 text-[13px] text-space-muted">Run {session.run.run_id} · stage {session.run.stage} · QKD is emulated; this is not certification.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" onClick={() => navigate('assessments')}>Assessments</button>
          <button type="button" className="btn" onClick={() => navigate('monitoring')}>Operational events</button>
        </div>
      </header>

      {job && <JobPanel job={job} />}

      <Section title="Operational report" hint="Built from the recovery plan, receiver evidence and recorded restorations." actions={
        canGenerate && !report ? <button type="button" className="btn btn--primary" disabled={platform.busy || Boolean(activeJob)} onClick={() => platform.generateReport()}>Generate operational report</button> : null
      }>
        {report ? (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-space-line bg-space-panel px-3.5 py-3"><p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Generated</p><p className="mt-1 text-[13px] text-space-text">{fmtTime(report.generated_at)}</p></div>
              <div className="rounded-lg border border-space-line bg-space-panel px-3.5 py-3"><p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Evidence references</p><p className="mt-1 text-[13px] text-space-text">{report.evidence_refs?.length || 0}</p></div>
              <div className="rounded-lg border border-space-line bg-space-panel px-3.5 py-3"><p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Limitations</p><p className="mt-1 text-[13px] text-space-text">{report.limitations?.length || 0}</p></div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-space-line text-[10px] uppercase tracking-[0.08em] text-space-dim">
                    <th scope="col" className="py-2 pr-3 font-medium">Client</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Restored</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Observed restore</th>
                    <th scope="col" className="py-2 pr-3 font-medium">RTO</th>
                    <th scope="col" className="py-2 font-medium">SLA</th>
                  </tr>
                </thead>
                <tbody className="text-space-muted">
                  {report.restorations.map((row) => {
                    const allocation = session.plan?.allocations.find((item) => item.client_id === row.client_id)
                    return (
                      <tr key={row.client_id} className="border-b border-space-line/60">
                        <td className="py-2 pr-3">{clientName(row.client_id)}</td>
                        <td className="py-2 pr-3">{allocation ? `${allocation.route_id} · ${keyLabel(allocation.key_source)}` : 'No allocation'}</td>
                        <td className="py-2 pr-3">{row.observed_restore_seconds != null ? `${row.observed_restore_seconds.toFixed(2)} s` : allocation ? 'Restore time not recorded' : 'Not restored'}</td>
                        <td className="py-2 pr-3">{row.rto_seconds} s</td>
                        <td className="py-2">{row.sla_met == null ? 'Not evaluated' : row.sla_met ? 'Met' : 'Missed'}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            {report.evidence_refs?.length > 0 && (
              <div>
                <h3 className="text-[12px] font-medium text-space-text">Evidence references</h3>
                <ul className="mt-1.5 space-y-1">
                  {report.evidence_refs.map((reference) => (
                    <li key={reference} className="flex items-center gap-2 text-[11px] text-space-dim">
                      <span className="truncate font-mono text-space-muted">{reference}</span>
                      <EvidenceLink runId={session.run.run_id} reference={reference}>Open</EvidenceLink>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {report.limitations?.length > 0 && (
              <div>
                <h3 className="text-[12px] font-medium text-space-text">Limitations</h3>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[11px] leading-relaxed text-space-muted">
                  {report.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}
                </ul>
              </div>
            )}
            <p className="text-[11px] leading-relaxed text-space-dim">The operational report has no dedicated export endpoint in the current backend. The security validation report below provides JSON/PDF exports.</p>
          </div>
        ) : (
          <p className="text-[13px] leading-relaxed text-space-muted">
            {canGenerate
              ? 'The run reached a validated recovery. Generate the operational report to attach the receiver evidence and restoration outcomes.'
              : 'The operational report becomes available after recovery validation. The current run has not reached that stage; no report is fabricated.'}
          </p>
        )}
      </Section>

      <EuSpaceData euSpace={euSpace} compact />

      <Section title="Security validation report" hint="Generated by the P4-14 security evidence runner; includes exports and its own integrity digest.">
        <SecurityReport runId={session.run.run_id} refreshKey={session.run.stage} />
      </Section>

      <Section title="SOC and incident-response brief" hint="Operator-facing summary with evidence-linked facts, service status and open questions.">
        <ResponseBrief key={`${session.run.run_id}:${session.run.stage}`} runId={session.run.run_id} />
      </Section>
    </div>
  )
}
