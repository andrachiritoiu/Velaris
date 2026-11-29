import { useMemo } from 'react'
import { EuSpaceData } from './EuSpaceData'
import { connectionStatus, routeRisks } from './status'
import { Badge, EmptyState, EventFeed, JobPanel, Section, StatusLegend, SummaryStrip } from './ui'

function CheckGlyph() {
  return (
    <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
      <path d="M2 5.2 4.2 7.4 8 3" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

const LIFECYCLE = ['Import', 'Discover', 'Select', 'Assess', 'Remediate', 'Validate', 'Monitor', 'Recover', 'Report']

function lifecycleIndex(run) {
  if (!run) return -1
  return {
    imported: 1, detected: 3, protected: 4, retested: 6, incident: 7, planned: 7, recovered: 7, validated: 6, reported: LIFECYCLE.length,
  }[run.stage] ?? 0
}

export function OverviewPage({ platform, navigate, selectRoute, euSpace }) {
  const { session, activeJob, jobs, events, assessments, operationError } = platform
  const summary = useMemo(() => {
    if (!session) return null
    const routes = session.topology.routes
    const statuses = routes.map((route) => ({ route, status: connectionStatus(session, route, activeJob) }))
    const statusByRoute = new Map(statuses.map((item) => [item.route.id, item.status.code]))
    const count = (codes) => statuses.filter((item) => codes.includes(item.status.code)).length
    const plaintextFindings = (session.findings || []).filter((finding) => finding.observed_encryption === 'plaintext' || finding.finding === 'plaintext')
    const critical = plaintextFindings.filter((finding) => statusByRoute.get(finding.route_id) === 'vulnerable').length
    const resolvedCritical = plaintextFindings.length - critical
    const warnings = (session.risks || []).length + (session.findings || []).filter((finding) => finding.observed_encryption !== 'plaintext').length
    return {
      routes,
      devices: session.topology.satellites.length + session.topology.gateways.length + session.topology.terminals.length + session.topology.clients.length,
      assessed: count(['assessed', 'vulnerable', 'warning', 'secured', 'degraded', 'validation_pending']),
      vulnerable: count(['vulnerable']),
      secured: count(['secured']),
      unassessed: count(['not_assessed']),
      unavailable: count(['unavailable']),
      critical,
      resolvedCritical,
      warnings,
      statuses,
    }
  }, [session, activeJob])

  if (!session) {
    return (
      <div className="space-y-5">
        <section className="panel p-6 sm:p-8">
          <h1 className="max-w-2xl text-[32px] font-semibold leading-tight text-space-text">No infrastructure is connected.</h1>
          <p className="mt-3 max-w-2xl text-[14px] leading-relaxed text-space-muted">
            Import a satellite network to discover its devices and communication links, assess them for readable
            traffic, apply quantum-safe protection and keep the evidence of what was verified.
          </p>
          <div className="mt-6 flex flex-wrap gap-2.5">
            <button type="button" className="btn btn--primary" onClick={() => navigate('import')}>Import Infrastructure</button>
            <button type="button" className="btn" onClick={async () => { const imported = await platform.loadDemo(); if (imported) navigate('topology') }}>
              Load Demo Infrastructure
            </button>
          </div>
          <p className="mt-3 text-[11px] text-space-dim">The demo is a fictional CASSINI lab network. Nothing is assessed until you run a security assessment.</p>
        </section>

        <div className="grid gap-5 lg:grid-cols-3">
          <Section title="What you can import" hint="The platform uses the existing P1 topology contract.">
            <ul className="space-y-2 text-[13px] leading-relaxed text-space-muted">
              <li>Satellites, ground gateways and terminals</li>
              <li>Clients with priority, bandwidth, RTO and a security policy</li>
              <li>Communication routes, failure domains and key providers</li>
              <li>Declared encryption, key sources and availability</li>
            </ul>
            <button type="button" className="btn mt-4" onClick={() => navigate('import')}>Open the importer</button>
          </Section>
          <Section title="What happens next" hint="One shared run keeps every page consistent.">
            <ol className="space-y-2 text-[13px] leading-relaxed text-space-muted">
              <li><b className="text-space-text">1. Discover</b> the imported devices and routes on the network topology.</li>
              <li><b className="text-space-text">2. Select</b> a connection and inspect its declared configuration.</li>
              <li><b className="text-space-text">3. Assess</b> it for readable traffic and resilience warnings.</li>
              <li><b className="text-space-text">4. Protect</b> it with the policy-approved key source, then verify the result.</li>
            </ol>
          </Section>
          <Section title="Evidence, not decoration" hint="Every status comes from a backend observation.">
            <p className="text-[13px] leading-relaxed text-space-muted">
              A connection is never marked secured because a job completed. It is secured only when a retest or
              recovery validation observes protected delivery and confirms the payload at the receiver.
            </p>
            <button type="button" className="btn mt-4" onClick={() => navigate('benchmarks')}>See measured benchmarks</button>
          </Section>
        </div>

        <EuSpaceData euSpace={euSpace} compact />
      </div>
    )
  }

  const current = lifecycleIndex(session.run)
  const lastJobs = jobs.slice(0, 3)
  const vulnerableRoutes = new Set(summary.statuses.filter((item) => item.status.code === 'vulnerable').map((item) => item.route.id))
  const topFindings = [...(session.findings || [])].filter((finding) =>
    (finding.observed_encryption === 'plaintext' || finding.finding === 'plaintext') && vulnerableRoutes.has(finding.route_id)).slice(0, 4)

  return (
    <div className="space-y-5">
      <section className="panel p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            {platform.isDemo && (
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full border border-space-gold/50 px-2 py-0.5 text-[10px] uppercase tracking-[0.12em] text-space-gold">Demo network</span>
              </div>
            )}
            <h1 className={`${platform.isDemo ? 'mt-2' : ''} text-[28px] font-semibold leading-tight text-space-text`}>{platform.isDemo ? 'Demo satellite network' : 'Imported satellite network'}</h1>
            <p className="mt-1 font-mono text-[11px] text-space-dim">{session.topology.topology_version} · run {session.run.run_id} · stage {session.run.stage}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn" onClick={() => navigate('topology')}>Open network topology</button>
            <button type="button" className="btn" onClick={() => navigate('import')}>Import / replace</button>
          </div>
        </div>

        <ol className="mt-5 flex flex-wrap gap-x-2 gap-y-2 text-[11px]" aria-label="Operational lifecycle">
          {LIFECYCLE.map((label, index) => (
            <li key={label} className="flex items-center gap-2">
              <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 ${index === current ? 'border-space-sky bg-space-sky/15 text-space-sky' : index < current ? 'border-space-teal/50 text-space-teal' : 'border-space-line text-space-dim'}`}>
                {index < current && <CheckGlyph />}{label}
              </span>
              {index < LIFECYCLE.length - 1 && <span aria-hidden="true" className="text-space-edge">—</span>}
            </li>
          ))}
        </ol>
      </section>

      <SummaryStrip items={[
        { label: 'Devices', value: summary.devices, detail: `${session.topology.satellites.length} satellites · ${session.topology.gateways.length} gateways · ${session.topology.terminals.length} terminals · ${session.topology.clients.length} clients` },
        { label: 'Connections', value: summary.routes.length, detail: `${summary.assessed} assessed · ${summary.unassessed} not assessed${summary.unavailable ? ` · ${summary.unavailable} unavailable` : ''}` },
        { label: 'Vulnerable', value: summary.vulnerable, tone: summary.vulnerable ? 'text-space-coral' : 'text-space-text', detail: `${summary.critical} active critical · ${summary.resolvedCritical} resolved` },
        { label: 'Verified secure', value: summary.secured, tone: summary.secured ? 'text-space-teal' : 'text-space-text', detail: 'Only after a passing retest or recovery validation' },
      ]} />

      <EuSpaceData euSpace={euSpace} />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-5">
          <Section title="Active state" hint="Availability, jobs and incidents are separate dimensions." actions={<StatusLegend />}>
            <SummaryStrip columns={3} items={[
              { label: 'Active jobs', value: activeJob ? 1 : 0, detail: activeJob ? activeJob.label : 'No operation running' },
              { label: 'Incident', value: session.incident ? session.incident.type.replaceAll('_', ' ') : 'None', tone: session.incident ? 'text-space-gold' : 'text-space-text', detail: session.incident ? session.incident.target_id : 'No incident declared in this run' },
              { label: 'Provider readiness', value: platform.providers ? platform.providers.filter((provider) => provider.status === 'available').length : '—', detail: 'Providers reporting available' },
            ]} />
            {activeJob && <JobPanel job={activeJob} className="mt-4" />}
            {operationError && <p className="mt-3 rounded-lg border border-space-coral/60 bg-space-coral/10 px-3 py-2 text-[12px] text-space-coral" role="alert">{operationError}</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="button" className="btn" onClick={() => navigate('assessments')}>Assessments</button>
              <button type="button" className="btn" onClick={() => navigate('jobs')}>Jobs</button>
              <button type="button" className="btn" onClick={() => navigate('monitoring')}>Monitoring &amp; events</button>
            </div>
          </Section>

          <Section title="Critical findings" hint="Findings are the run's real scan results, not illustrative rows." actions={<button type="button" className="btn" onClick={() => navigate('assessments')}>All assessments</button>}>
            {topFindings.length ? (
              <ul className="space-y-2">
                {topFindings.map((finding) => {
                  const route = summary.routes.find((item) => item.id === finding.route_id)
                  return (
                    <li key={`${finding.route_id}-${finding.finding}`}>
                      <button type="button" className="flex w-full flex-wrap items-center justify-between gap-2 rounded-xl border border-space-coral/40 bg-space-coral/5 px-3.5 py-2.5 text-left transition-colors hover:bg-space-coral/10"
                        onClick={() => selectRoute(finding.route_id)}>
                        <span className="min-w-0">
                          <span className="block truncate text-[13px] text-space-text">Readable traffic · {finding.route_id}</span>
                          <span className="mt-0.5 block text-[11px] text-space-dim">{route ? routeRisks(session, route).map((risk) => risk.finding).join(' · ') || 'Plaintext test traffic observed' : 'Plaintext test traffic observed'}</span>
                        </span>
                        <Badge status={{ label: 'Critical', tone: 'critical' }} />
                      </button>
                    </li>
                  )
                })}
              </ul>
            ) : (
              <p className="text-[13px] leading-relaxed text-space-muted">
                {session.run.stage === 'imported'
                  ? 'No assessment has run yet. Open the network topology, select a connection and run a security assessment.'
                  : summary.resolvedCritical > 0 && summary.vulnerable === 0
                    ? `${summary.resolvedCritical} historical finding${summary.resolvedCritical === 1 ? '' : 's'} ${summary.resolvedCritical === 1 ? 'was' : 'were'} resolved by a verified retest. Open the assessments page for the evidence.`
                    : 'The current assessment did not observe readable traffic on any route. Resilience warnings are listed on the assessments page.'}
              </p>
            )}
          </Section>
        </div>

        <div className="space-y-5">
          <Section title="Recent jobs" actions={<button type="button" className="btn" onClick={() => navigate('jobs')}>All jobs</button>}>
            {lastJobs.length ? (
              <ul className="space-y-2">
                {lastJobs.map((job) => (
                  <li key={job.id} className="rounded-xl border border-space-line bg-space-panel px-3.5 py-2.5">
                    <p className="text-[13px] text-space-text">{job.label}</p>
                    <p className="mt-0.5 text-[11px] text-space-dim">{job.status} · {new Date(job.startedAt).toLocaleString()}</p>
                  </li>
                ))}
              </ul>
            ) : <p className="text-[13px] text-space-dim">No operations yet.</p>}
          </Section>
          <Section title="Operational events" actions={<button type="button" className="btn" onClick={() => navigate('monitoring')}>Timeline</button>}>
            <EventFeed events={events} limit={6} empty="No backend events recorded for this run." />
          </Section>
          <Section title="Assessment history" actions={<button type="button" className="btn" onClick={() => navigate('assessments')}>Open</button>}>
            {assessments.length ? (
              <ul className="space-y-2 text-[12px] text-space-muted">
                {assessments.slice(0, 3).map((entry) => (
                  <li key={entry.id} className="flex items-center justify-between gap-2 border-b border-space-line/60 pb-2 last:border-0 last:pb-0">
                    <span className="truncate">{entry.topologyVersion}</span>
                    <span className="shrink-0 text-space-dim">{new Date(entry.timestamp).toLocaleDateString()}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-[13px] text-space-dim">No completed assessments in this browser.</p>}
          </Section>
        </div>
      </div>
    </div>
  )
}
