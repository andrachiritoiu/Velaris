import { useMemo, useState } from 'react'
import { brokenNode, clientName, keyLabel, missionState } from '../console/mission'
import { connectionStatus, TONE_DOT } from './status'
import { Badge, EmptyState, EventFeed, JobPanel, Section, SelectField } from './ui'

const fmtTime = (value) => (value ? new Date(value).toLocaleString() : '—')

function auditEvents(qkd) {
  const list = qkd?.audit?.events || []
  return list.map((event) => ({
    id: `qkd-${event.seq}-${event.hash?.slice(0, 6)}`,
    time: event.ts ? new Date(event.ts * 1000).toISOString() : null,
    title: `QKD · ${String(event.event).replaceAll('_', ' ')}`,
    detail: `${event.link_id || 'global'} · seq ${event.seq}`,
    tone: /abort|block|fail|alert|downgrade/i.test(event.event) ? 'critical' : 'info',
  }))
}

export function MonitoringPage({ platform, navigate, selectRoute }) {
  const { session, activeJob, operationError } = platform
  const [satellite, setSatellite] = useState('')
  const [gateway, setGateway] = useState('')
  const [qkdTarget, setQkdTarget] = useState('')
  const [affectedOnly, setAffectedOnly] = useState(false)

  const events = useMemo(() => {
    const combined = [...platform.events, ...auditEvents(platform.qkd)]
    return combined.filter((event) => event.time).sort((a, b) => new Date(b.time).getTime() - new Date(a.time).getTime())
  }, [platform.events, platform.qkd])

  if (!session) {
    return (
      <EmptyState
        title="No operational events"
        body="Import infrastructure and run the lifecycle to see real assessment, protection, incident and recovery events."
        action={<button type="button" className="btn btn--primary" onClick={() => navigate('import')}>Import Infrastructure</button>}
      />
    )
  }

  const mission = missionState(session.run)
  const incident = session.incident
  const broken = brokenNode(incident)
  const canIncident = session.run.stage === 'retested'
  const qkdProviders = session.topology.key_providers.filter((provider) => provider.source === 'qkd_emulated')
  const satellites = session.topology.satellites
  const gateways = session.topology.gateways
  const routes = session.topology.routes.filter((route) => !affectedOnly || ['degraded', 'unavailable'].includes(connectionStatus(session, route, activeJob).code))

  const reset = async () => {
    if (platform.isDemo) await platform.loadDemo()
    else await platform.importTopology(session.topology)
    navigate('topology')
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          {platform.isDemo && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full border border-space-gold/50 px-2 py-0.5 text-[10px] uppercase tracking-[0.12em] text-space-gold">Simulation · demo network</span>
            </div>
          )}
          <h1 className="mt-2 text-[28px] font-semibold leading-tight text-space-text">Operational state and recovery</h1>
          <p className="mt-1 text-[13px] text-space-muted">Run {session.run.run_id} · {mission.stage ? mission.stage.label : 'complete'} · stage {session.run.stage}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" onClick={() => navigate('topology')}>Open topology</button>
          <button type="button" className="btn" onClick={() => navigate('jobs')}>Jobs</button>
        </div>
      </header>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_420px]">
        <div className="space-y-4">
          <Section title="Event timeline" hint="Events are derived from backend observations, the QKD audit chain and tracked operations. Nothing is simulated in this list.">
            <EventFeed events={events} limit={40} empty="No events recorded yet." />
          </Section>

          <Section title="Connection availability" hint="Availability is separate from the cryptographic security posture." actions={
            <label className="inline-flex items-center gap-2 text-[12px] text-space-muted">
              <input type="checkbox" checked={affectedOnly} onChange={(event) => setAffectedOnly(event.target.checked)} className="h-3.5 w-3.5 rounded border-space-edge bg-space-void" />
              Only degraded / unavailable
            </label>
          }>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-space-line text-[10px] uppercase tracking-[0.08em] text-space-dim">
                    <th scope="col" className="py-2 pr-3 font-medium">Connection</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Client</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Availability</th>
                    <th scope="col" className="py-2 font-medium">Security</th>
                  </tr>
                </thead>
                <tbody className="text-space-muted">
                  {routes.map((route) => {
                    const status = connectionStatus(session, route, activeJob)
                    return (
                      <tr key={route.id} className="border-b border-space-line/60">
                        <td className="py-2 pr-3"><button type="button" className="font-mono text-[11px] text-space-sky hover:underline" onClick={() => selectRoute(route.id)}>{route.id}</button></td>
                        <td className="py-2 pr-3">{clientName(route.client_id)}</td>
                        <td className="py-2 pr-3">{route.status}</td>
                        <td className="py-2"><Badge status={status} /></td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            {!routes.length && <p className="mt-2 text-[12px] text-space-dim">No connections match this filter.</p>}
          </Section>

          {incident && (
            <Section title="Incident and recovery" hint="Recovery is planned, executed and validated by the backend; it is not a UI toggle.">
              <div className="rounded-lg border border-space-coral/50 bg-space-coral/5 px-3.5 py-3">
                <p className="text-[13px] font-medium text-space-coral">{incident.type.replaceAll('_', ' ')} · {incident.target_id}</p>
                <p className="mt-1 text-[11px] text-space-dim">Declared {fmtTime(incident.timestamp)}. Run stage: {session.run.stage}.</p>
              </div>
              {session.plan && (
                <div className="mt-3 rounded-lg border border-space-line bg-space-panel px-3.5 py-3">
                  <p className="text-[12px] font-medium text-space-text">Recovery plan</p>
                  <p className="mt-1 text-[11px] text-space-dim">{session.plan.allocations.length} allocation(s) · {session.plan.rejected_routes.length} rejected route(s) · {fmtTime(session.plan.created_at)}</p>
                  <ul className="mt-2 space-y-1 text-[11px] text-space-muted">
                    {session.plan.allocations.map((allocation) => (
                      <li key={allocation.client_id}><span className="font-mono text-space-text">{allocation.client_id}</span> → {allocation.route_id} · {keyLabel(allocation.key_source)}</li>
                    ))}
                  </ul>
                </div>
              )}
              {session.report && (
                <div className="mt-3 rounded-lg border border-space-line bg-space-panel px-3.5 py-3">
                  <p className="text-[12px] font-medium text-space-text">Restoration outcome</p>
                  <ul className="mt-2 space-y-1 text-[11px] text-space-muted">
                    {session.report.restorations.map((row) => {
                      const allocation = session.plan?.allocations.find((item) => item.client_id === row.client_id)
                      return (
                        <li key={row.client_id}>
                          {clientName(row.client_id)} · {row.observed_restore_seconds != null ? `${row.observed_restore_seconds.toFixed(2)} s` : allocation ? 'restore time not recorded' : 'not restored'} · RTO {row.rto_seconds} s · {row.sla_met == null ? 'SLA not evaluated' : row.sla_met ? 'SLA met' : 'SLA missed'}
                        </li>
                      )
                    })}
                  </ul>
                </div>
              )}
              <div className="mt-3 flex flex-wrap gap-2">
                {session.run.stage === 'incident' && <button type="button" className="btn btn--primary" disabled={platform.busy || Boolean(activeJob)} onClick={() => platform.planRecovery()}>Plan recovery</button>}
                {session.run.stage === 'planned' && <button type="button" className="btn btn--primary" disabled={platform.busy || Boolean(activeJob)} onClick={() => platform.executeRecovery()}>Execute recovery</button>}
                {session.run.stage === 'recovered' && <button type="button" className="btn btn--primary" disabled={platform.busy || Boolean(activeJob)} onClick={() => platform.validateRecovery()}>Validate recovered delivery</button>}
                {session.run.stage === 'validated' && <button type="button" className="btn" onClick={() => navigate('reports')}>Generate / inspect report</button>}
              </div>
            </Section>
          )}
        </div>

        <div className="space-y-4">
          <Section title="Simulation controls" hint="Separate from real infrastructure management. The lab simulates incidents; it does not control a real satellite.">
            <div className="space-y-3">
              <div className="rounded-lg border border-space-line bg-space-panel px-3 py-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-[12px] text-space-text">Satellite failure</p>
                  <span className="text-[10px] uppercase tracking-[0.08em] text-space-dim">{canIncident ? 'ready' : session.incident ? 'incident declared' : 'requires retested stage'}</span>
                </div>
                <div className="mt-2 flex gap-2">
                  <div className="min-w-0 flex-1">
                    <SelectField label="Satellite target" value={satellite || satellites[0]?.id || ''} onChange={setSatellite}
                      options={satellites.map((item) => [item.id, `${item.name || item.id} (${item.id})`])} />
                  </div>
                  <button type="button" className="btn shrink-0" disabled={!canIncident || platform.busy || Boolean(activeJob) || !satellites.length}
                    onClick={() => platform.injectIncident({ type: 'satellite_loss', id: satellite || satellites[0]?.id })}>Declare</button>
                </div>
              </div>
              <div className="rounded-lg border border-space-line bg-space-panel px-3 py-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-[12px] text-space-text">Gateway failure</p>
                  <span className="text-[10px] uppercase tracking-[0.08em] text-space-dim">{canIncident ? 'ready' : session.incident ? 'incident declared' : 'requires retested stage'}</span>
                </div>
                <div className="mt-2 flex gap-2">
                  <div className="min-w-0 flex-1">
                    <SelectField label="Gateway target" value={gateway || gateways[0]?.id || ''} onChange={setGateway}
                      options={gateways.map((item) => [item.id, `${item.name || item.id} (${item.id})`])} />
                  </div>
                  <button type="button" className="btn shrink-0" disabled={!canIncident || platform.busy || Boolean(activeJob) || !gateways.length}
                    onClick={() => platform.injectIncident({ type: 'gateway_quarantined', id: gateway || gateways[0]?.id })}>Declare</button>
                </div>
              </div>
              <div className="rounded-lg border border-space-line bg-space-panel px-3 py-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-[12px] text-space-text">QKD exhaustion</p>
                  <span className="text-[10px] uppercase tracking-[0.08em] text-space-dim">{canIncident ? 'ready' : session.incident ? 'incident declared' : 'requires retested stage'}</span>
                </div>
                <div className="mt-2 flex gap-2">
                  <div className="min-w-0 flex-1">
                    <SelectField label="QKD provider target" value={qkdTarget || qkdProviders[0]?.id || ''} onChange={setQkdTarget}
                      options={qkdProviders.map((item) => [item.id, `${item.id} · emulated`])} />
                  </div>
                  <button type="button" className="btn shrink-0" disabled={!canIncident || platform.busy || Boolean(activeJob) || !qkdProviders.length}
                    onClick={() => platform.injectIncident({ type: 'qkd_unavailable', id: qkdTarget || qkdProviders[0]?.id })}>Declare</button>
                </div>
                {!qkdProviders.length && <p className="mt-1 text-[10px] text-space-dim">No emulated QKD provider is declared in this topology.</p>}
              </div>
              <p className="text-[11px] leading-relaxed text-space-dim">
                Incident declaration requires the run to be at the <code>retested</code> stage. Existing valid sessions are
                not automatically compromised by a provider outage; recovery re-establishes sessions only when the plan requires it.
              </p>
            </div>
          </Section>

          <Section title="Environment reset" hint="The backend exposes no restore endpoint. A new run is the supported reset.">
            <p className="text-[12px] leading-relaxed text-space-muted">
              {platform.isDemo
                ? 'Reset the demo by re-importing the demo topology as a new run. The current run and its evidence remain in the backend.'
                : 'Start a new run from the current topology. The current run and its evidence remain in the backend.'}
            </p>
            <button type="button" className="btn mt-3" disabled={platform.busy} onClick={reset}>{platform.isDemo ? 'Reset demo environment' : 'Start new run'}</button>
            <p className="mt-2 text-[10px] text-space-dim">QKD restore and satellite restore are not exposed by the current backend; a new run is the only supported reset.</p>
          </Section>

          {activeJob && <JobPanel job={activeJob} />}
          {operationError && <p className="rounded-lg border border-space-coral/60 bg-space-coral/10 px-3 py-2 text-[12px] text-space-coral" role="alert">{operationError}</p>}
          <Section title="Provider state" hint="Live provider registry for the current run.">
            <ul className="space-y-1.5 text-[12px] text-space-muted">
              {(platform.providers || session.topology.key_providers).map((provider) => (
                <li key={provider.id} className="flex items-center justify-between gap-2">
                  <span className="truncate font-mono text-[11px] text-space-text">{provider.id}</span>
                  <span className="inline-flex items-center gap-1.5 text-[10px] uppercase tracking-[0.08em] text-space-dim">
                    <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full" style={{ background: provider.status === 'available' ? TONE_DOT.success : provider.status === 'unknown' ? TONE_DOT.neutral : TONE_DOT.critical }} />
                    {provider.status || 'unknown'}
                  </span>
                </li>
              ))}
            </ul>
          </Section>
        </div>
      </div>
    </div>
  )
}
