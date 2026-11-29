import { useMemo } from 'react'
import { QkdPanel } from '../components/QkdPanel'
import { keyLabel } from '../console/mission'
import { cipherLabel, connectionStatus, routeVerifiedSecurity, policyForClient } from './status'
import { Badge, EmptyState, KeyValue, Section, SummaryStrip } from './ui'

const fmtTime = (value) => (value ? new Date(value).toLocaleString() : '—')

export function EncryptionPage({ platform, navigate, selectRoute }) {
  const { session, providers, qkd, securityReport, activeJob } = platform

  const verifiedSessions = useMemo(() => {
    if (!session) return []
    return session.topology.routes.map((route) => ({ route, verified: routeVerifiedSecurity(session, route) }))
      .filter((item) => item.verified)
  }, [session])
  const currentlySecured = session
    ? verifiedSessions.filter(({ route }) => connectionStatus(session, route, activeJob).code === 'secured').length
    : 0

  if (!session) {
    return (
      <EmptyState
        title="No cryptographic sessions"
        body="Import infrastructure and protect an assessed connection. Sessions are reported from retest and recovery evidence, never from a promise."
        action={<button type="button" className="btn btn--primary" onClick={() => navigate('import')}>Import Infrastructure</button>}
      />
    )
  }

  const crypto = securityReport?.cryptographic_configuration
  const qkdLinks = qkd.status?.links || []
  const qkdMetrics = new Map((qkd.metrics?.links || []).map((link) => [link.link_id, link]))
  const qkdProviders = (providers || session.topology.key_providers || []).filter((provider) => provider.source === 'qkd_emulated')
  const pqcProviders = (providers || session.topology.key_providers || []).filter((provider) => provider.source === 'pqc')

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight text-space-text">Sessions and key providers</h1>
          <p className="mt-1 text-[13px] text-space-muted">Observed cryptographic state for run {session.run.run_id}. Declared keys are configuration; only verified sessions are listed as active.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" onClick={() => platform.refreshProviders()}>Refresh providers</button>
          <button type="button" className="btn" onClick={() => navigate('topology')}>Open topology</button>
        </div>
      </header>

      <SummaryStrip items={[
        { label: 'Verified sessions', value: verifiedSessions.length, detail: `${currentlySecured} currently secured · availability is tracked separately` },
        { label: 'PQC providers', value: pqcProviders.length, detail: pqcProviders.map((provider) => provider.status).join(', ') || 'No provider registered' },
        { label: 'QKD providers', value: qkdProviders.length, detail: `${qkdLinks.filter((link) => link.online).length} online link(s)` },
        { label: 'Audit chain', value: qkd.status ? (qkd.status.audit_valid ? 'Verified' : 'Invalid') : '—', tone: qkd.status?.audit_valid ? 'text-space-teal' : 'text-space-text', detail: qkd.status?.qkd_emulated ? 'QKD is emulated in software' : 'QKD mode unknown' },
      ]} />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_420px]">
        <div className="space-y-4">
          <Section title="Observed sessions" hint="No private keys, raw QKD key material or shared secrets are exposed. Only algorithm names and evidence identifiers are shown.">
            {verifiedSessions.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-space-line text-[10px] uppercase tracking-[0.08em] text-space-dim">
                      <th scope="col" className="py-2 pr-3 font-medium">Connection</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Key source</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Payload cipher</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Verified</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Validation</th>
                      <th scope="col" className="py-2 pr-3 font-medium">Current state</th>
                      <th scope="col" className="py-2 font-medium">Evidence</th>
                    </tr>
                  </thead>
                  <tbody className="text-space-muted">
                    {verifiedSessions.map(({ route, verified }) => (
                      <tr key={route.id} className="border-b border-space-line/60">
                        <td className="py-2.5 pr-3">
                          <button type="button" className="font-mono text-[11px] text-space-sky hover:underline" onClick={() => selectRoute(route.id)}>{route.id}</button>
                          <span className="mt-0.5 block text-[10px] text-space-dim">{policyForClient(session.topology, route.client_id)?.id || 'no policy'}</span>
                        </td>
                        <td className="py-2.5 pr-3">{verified.keySource ? keyLabel(verified.keySource) : 'Not reported'}</td>
                        <td className="py-2.5 pr-3">{cipherLabel(verified.cipher)}</td>
                        <td className="py-2.5 pr-3">{fmtTime(verified.verifiedAt)}</td>
                        <td className="py-2.5 pr-3">{verified.integrity ? 'Integrity verified' : 'Not verified'}{verified.outcome ? ` · ${verified.outcome}` : ''}</td>
                        <td className="py-2.5 pr-3"><Badge status={connectionStatus(session, route, platform.activeJob)} /></td>
                        <td className="py-2.5">{verified.test === 'retest' ? 'Retest' : 'Recovery validation'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-[13px] leading-relaxed text-space-muted">
                No session has been verified in this run. A cryptographic session appears only after protected delivery
                is observed and the receiver confirms the payload.
              </p>
            )}
          </Section>

          <Section title="QKD provider detail" hint="Emulated BB84 key distribution. This is a software lab, not physical quantum hardware.">
            <QkdPanel refreshKey={session.run.stage} />
          </Section>
        </div>

        <div className="space-y-4">
          <Section title="Key providers" hint="Declared in the topology; availability comes from the live provider status when reachable.">
            <ul className="space-y-2">
              {[...(providers || session.topology.key_providers || [])].map((provider) => (
                <li key={provider.id} className="rounded-lg border border-space-line bg-space-panel px-3 py-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[11px] text-space-text">{provider.id}</span>
                    <span className={`text-[10px] uppercase tracking-[0.08em] ${provider.status === 'available' ? 'text-space-teal' : provider.status === 'unknown' ? 'text-space-dim' : 'text-space-coral'}`}>{provider.status || 'unknown'}</span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-space-dim">{provider.source === 'qkd_emulated' ? 'Quantum key distribution · emulated' : 'Post-quantum key establishment'}</p>
                </li>
              ))}
            </ul>
            {!providers && <p className="mt-3 text-[11px] text-space-gold">Live provider status is unavailable; the declared topology values are shown.</p>}
          </Section>

          <Section title="Cryptographic configuration" hint="Evidence from the security validation runner, when available.">
            {crypto ? (
              <KeyValue rows={[
                ['Key establishment', `${crypto.key_establishment?.algorithm || '—'} · ${crypto.key_establishment?.used ? 'used' : 'not used'}`],
                ['Authentication', `${crypto.authentication?.algorithm || '—'} · ${crypto.authentication?.used ? 'used' : 'not used'}`],
                ['Payload encryption', `${crypto.payload_encryption?.algorithm || '—'} · ${crypto.payload_encryption?.used ? 'used' : 'not used'}`],
                ['Key derivation', `${crypto.key_derivation?.algorithm || '—'} · ${crypto.key_derivation?.used ? 'used' : 'not used'}`],
                ['QKD mode', crypto.qkd_emulated ? 'Emulated QKD' : 'Not emulated'],
              ]} />
            ) : <p className="text-[13px] text-space-dim">No security validation report is available for this run yet.</p>}
          </Section>

          <Section title="QKD links" hint="Pool and error rate telemetry from the emulated provider.">
            {qkdLinks.length ? (
              <ul className="space-y-2">
                {qkdLinks.map((link) => {
                  const metrics = qkdMetrics.get(link.link_id)
                  return (
                    <li key={link.link_id} className="rounded-lg border border-space-line bg-space-panel px-3 py-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-mono text-[11px] text-space-text">{link.link_id}</span>
                        <span className={`text-[10px] uppercase tracking-[0.08em] ${link.online ? 'text-space-teal' : 'text-space-coral'}`}>{link.online ? 'online' : 'offline'}</span>
                      </div>
                      <p className="mt-1 text-[11px] text-space-dim">Key pool {link.pool?.available ?? '—'}/{link.pool?.capacity ?? '—'} · QBER {metrics?.mean_qber_ok != null ? `${(metrics.mean_qber_ok * 100).toFixed(2)}%` : '—'} · fallbacks {metrics?.fallbacks ?? 0}</p>
                    </li>
                  )
                })}
              </ul>
            ) : <p className="text-[13px] text-space-dim">No QKD link status has loaded.</p>}
            {qkd.status && <p className="mt-3 text-[11px] text-space-dim">Audit head {qkd.status.audit_head?.slice(0, 16)}… · chain {qkd.status.audit_valid ? 'verified' : 'invalid'} · PQC configured {qkd.status.pqc_configured ? 'yes' : 'no'}</p>}
          </Section>

          {securityReport && (
            <Section title="Validation report" hint="Full cryptographic evidence, exports and limitations.">
              <p className="text-[12px] leading-relaxed text-space-muted">Report {securityReport.metadata?.report_id || '—'} · overall {securityReport.overall_status} · generated {fmtTime(securityReport.metadata?.generated_at)}</p>
              <button type="button" className="btn mt-3" onClick={() => navigate('reports')}>Open reports</button>
            </Section>
          )}
        </div>
      </div>

      <details className="panel p-4 text-[11px] leading-relaxed text-space-dim">
        <summary className="cursor-pointer text-space-muted">How this session list is derived</summary>
        <p className="mt-2">
          There is no standalone server-side session list in the current backend. The sessions above are derived from
          the real retest and recovery observations; declared <code className="text-space-muted">encryption</code> and
          <code className="ml-1 text-space-muted">key_source</code> values in the topology are shown as declared only.
          Status badges on individual connections still apply.
        </p>
      </details>
    </div>
  )
}
