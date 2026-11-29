import { useMemo, useState } from 'react'
import { clientName, keyLabel } from '../console/mission'
import {
  assessmentSummary, canEncrypt, connectionStatus, findingStatus, policyForClient, routeAllocation, routeDeclaredSecurity,
  routeEndpoints, routeFindings, routeRetest, routeRisks, routeVerifiedSecurity,
} from './status'
import { Badge, EndpointChain, EvidenceLink, JobPanel, KeyValue, Section } from './ui'

const CIPHER_LABEL = { aes_256_gcm: 'AES-256-GCM', plaintext: 'None (plaintext)', unknown: 'Unknown' }

const fmtTime = (value) => (value ? new Date(value).toLocaleString() : '—')
const fmtUtc = (value) => (value ? new Date(value).toLocaleString(undefined, { timeZone: 'UTC', dateStyle: 'medium', timeStyle: 'short' }) + ' UTC' : '—')
const fmtCipher = (value) => CIPHER_LABEL[value] || value || 'Not observed'

function FindingList({ session, route, runId }) {
  const findings = routeFindings(session, route.id)
  const risks = routeRisks(session, route)
  if (!findings.length && !risks.length) return null
  return (
    <div className="space-y-2">
      {findings.map((finding) => {
        const plaintext = finding.observed_encryption === 'plaintext'
        const state = findingStatus(session, finding)
        const resolved = state === 'resolved'
        return (
          <article key={finding.route_id + finding.finding} className={`rounded-xl border px-3.5 py-3 ${resolved ? 'border-space-teal/40 bg-space-teal/5' : plaintext ? 'border-space-coral/50 bg-space-coral/5' : 'border-space-gold/40 bg-space-gold/5'}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-[13px] font-medium text-space-text">{plaintext ? 'Unencrypted communication' : finding.finding.replaceAll('_', ' ')}</h4>
              <span className={`rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-[0.08em] ${resolved ? 'border-space-teal/60 text-space-teal' : plaintext ? 'border-space-coral/60 text-space-coral' : 'border-space-gold/60 text-space-gold'}`}>
                {resolved ? 'Resolved' : plaintext ? 'Critical' : (finding.severity || 'warning')}
              </span>
            </div>
            <p className="mt-1 text-[12px] leading-relaxed text-space-muted">
              {plaintext
                ? 'The assessed communication session did not provide verified encryption. A test message was observed in the clear.'
                : `Observed ${fmtCipher(finding.observed_encryption)}; recommended ${fmtCipher(finding.recommended_encryption)}.`}
            </p>
            <dl className="mt-2 grid gap-x-4 gap-y-1 text-[11px] text-space-dim sm:grid-cols-2">
              <div><dt className="inline">Observed encryption </dt><dd className="inline text-space-muted">{fmtCipher(finding.observed_encryption)}</dd></div>
              <div><dt className="inline">Recommended </dt><dd className="inline text-space-muted">{fmtCipher(finding.recommended_encryption)}</dd></div>
              <div><dt className="inline">Recommended key source </dt><dd className="inline text-space-muted">{finding.recommended_key_source ? keyLabel(finding.recommended_key_source) : 'None eligible'}</dd></div>
              <div><dt className="inline">Finding status </dt><dd className="inline text-space-muted">{finding.status || 'open'}</dd></div>
            </dl>
            {finding.evidence_ref && <div className="mt-2"><EvidenceLink runId={runId} reference={finding.evidence_ref}>Open scan evidence</EvidenceLink></div>}
            {resolved ? (
              <p className="mt-2 text-[12px] text-space-teal">Resolved by verified retest · {fmtTime(routeRetest(session, finding.route_id)?.completed_at)}</p>
            ) : plaintext ? (
              <p className="mt-2 text-[12px] text-space-muted">
                Recommended action: establish an encrypted session with a policy-approved key source.
              </p>
            ) : null}
          </article>
        )
      })}
      {risks.map((risk) => (
        <article key={`${risk.client_id}-${risk.finding}`} className="rounded-xl border border-space-gold/40 bg-space-gold/5 px-3.5 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-[13px] font-medium text-space-text">{risk.finding.replaceAll('_', ' ')} · {clientName(risk.client_id)}</h4>
            <span className="rounded-full border border-space-gold/60 px-2 py-0.5 text-[10px] uppercase tracking-[0.08em] text-space-gold">{risk.severity || 'warning'}</span>
          </div>
          <p className="mt-1 text-[12px] leading-relaxed text-space-muted">{risk.message}</p>
          <p className="mt-1 text-[11px] text-space-dim">Affected routes: {(risk.route_ids || []).join(', ') || 'client routes'}. Resilience remediation is a network-design change; the current backend does not apply it automatically.</p>
        </article>
      ))}
    </div>
  )
}

function DataSources({ session, route, euSpace, summary }) {
  const galileo = euSpace?.galileo
  const copernicus = euSpace?.copernicus
  const gateway = galileo?.gateways?.find((item) => item.id === route.gateway_id)
  const site = galileo?.sites?.find((item) => item.id === gateway?.timing_site_id)
  const scene = copernicus?.scene
  const policy = policyForClient(session.topology, route.client_id)
  return (
    <Section title="Assessment inputs & data sources" hint="Expand to see which inputs exist, what they influence and what they cannot determine.">
      <details>
        <summary className="cursor-pointer text-[12px] text-space-muted">
          Galileo {galileo?.status === 'connected' ? 'timing' : 'unavailable'} · Copernicus {scene ? 'metadata' : 'unavailable'} · network configuration · simulated traffic
        </summary>
        <div className="mt-3 space-y-3 text-[12px] leading-relaxed text-space-muted">
          <div className="border-b border-space-line/60 pb-3">
            <p className="font-medium text-space-text">Galileo timing input</p>
            {gateway ? (
              <p className="mt-1">
                Gateway <span className="font-mono text-space-text">{route.gateway_id}</span> maps to timing site <span className="font-mono text-space-text">{gateway.timing_site_id}</span>:
                {' '}{gateway.timing_status} · {site?.usable_svs ?? '—'} usable SVs in view · evaluation {fmtUtc(galileo.evaluation_epoch)}.
              </p>
            ) : galileo?.status === 'connected' ? (
              <p className="mt-1">No Galileo timing site is mapped to this route's gateway; no timing claim is made.</p>
            ) : (
              <p className="mt-1 text-space-gold">Galileo data is unavailable ({galileo?.error || euSpace?.errors?.galileo || 'no verified cache'}); no timing claim is made.</p>
            )}
            <p className="mt-1 text-[11px] text-space-dim">Influences gateway availability and route eligibility. It does not determine whether this channel is encrypted.</p>
          </div>
          <div className="border-b border-space-line/60 pb-3">
            <p className="font-medium text-space-text">Copernicus environmental context</p>
            {scene ? (
              <p className="mt-1">Scene <span className="font-mono text-space-text">{scene.id}</span> acquired {fmtUtc(scene.acquired_at)}; metadata-only context. It has no effect on this assessment.</p>
            ) : (
              <p className="mt-1">No Copernicus scene is loaded{copernicus?.error ? `: ${copernicus.error}` : ''}. No environmental value is used.</p>
            )}
          </div>
          <div className="border-b border-space-line/60 pb-3">
            <p className="font-medium text-space-text">Network and simulated traffic</p>
            <p className="mt-1">Route configuration and capacities come from the imported topology. The plaintext canary and test messages are simulated P6 traffic; {summary?.findings ?? 0} finding(s) and {summary?.retests ?? 0} retest(s) are recorded for this connection.</p>
          </div>
          <div>
            <p className="font-medium text-space-text">Cryptographic configuration and checks</p>
            <p className="mt-1">Declared {fmtCipher(route.encryption)} · policy {policy ? policy.allowedLabels.join(', ') : 'none'}. Readable-traffic, protection and receiver-verification results come from the scan and retest evidence above, not from Copernicus or Galileo.</p>
          </div>
          <p className="text-[11px] text-space-dim">Copernicus and Galileo do not determine encryption. Cryptographic findings are produced by the network/security assessment.</p>
        </div>
      </details>
    </Section>
  )
}

function AssessmentBlock({ platform, session, route, onAssess, disabled }) {
  const summary = assessmentSummary(session, route.id)
  const job = platform.activeJob
  const assessmentJob = job?.type === 'assessment' ? job : null
  const scanned = session.run.stage !== 'imported'
  return (
    <Section title="Security assessment" hint="The lab scans every live route in the run; this panel filters the observed results to this connection.">
      {assessmentJob && <JobPanel job={assessmentJob} className="mb-4" />}
      {!scanned && !assessmentJob && (
        <div className="space-y-3">
          <p className="text-[13px] leading-relaxed text-space-muted">
            No security assessment has been run for this infrastructure. Declared encryption is configuration, not evidence.
          </p>
          <button type="button" className="btn btn--primary" disabled={disabled} onClick={onAssess}>Run security assessment</button>
          <p className="text-[11px] text-space-dim">Assessment scope: all live routes in this run. The job and findings are recorded once per run.</p>
        </div>
      )}
      {scanned && summary && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="rounded-lg border border-space-line bg-space-panel px-3 py-2"><p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Findings</p><p className="mt-0.5 text-[18px] font-semibold text-space-text">{summary.findings}</p></div>
            <div className="rounded-lg border border-space-line bg-space-panel px-3 py-2"><p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Active critical</p><p className={`mt-0.5 text-[18px] font-semibold ${summary.activeCritical ? 'text-space-coral' : 'text-space-text'}`}>{summary.activeCritical}</p></div>
            <div className="rounded-lg border border-space-line bg-space-panel px-3 py-2"><p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Resolved</p><p className={`mt-0.5 text-[18px] font-semibold ${summary.resolved ? 'text-space-teal' : 'text-space-text'}`}>{summary.resolved}</p></div>
            <div className="rounded-lg border border-space-line bg-space-panel px-3 py-2"><p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Retests passed</p><p className="mt-0.5 text-[18px] font-semibold text-space-text">{summary.passed}/{summary.retests}</p></div>
          </div>
          {summary.findings === 0 && summary.retests === 0 && (
            <p className="text-[13px] leading-relaxed text-space-muted">
              No finding or retest evidence is recorded for this connection in this run. It may be standby or outside the
              lab probe; do not treat it as secure. Run a new assessment if this route must be covered.
            </p>
          )}
          <FindingList session={session} route={route} runId={session.run.run_id} />
          {summary.inconclusive > 0 && <p className="text-[12px] text-space-gold">{summary.inconclusive} retest result(s) were inconclusive and are not counted as passed.</p>}
          {!assessmentJob && (
            <p className="text-[11px] leading-relaxed text-space-dim">
              The backend supports one security assessment per run. Selecting another connection reuses this run's assessment evidence; a new run is required to re-assess.
            </p>
          )}
        </div>
      )}
    </Section>
  )
}

function CapabilityRow({ label, available, detail }) {
  const text = available === true ? 'available' : available === false ? 'unavailable' : 'unknown'
  return (
    <div className="flex items-start justify-between gap-3 border-b border-space-line/60 py-2 last:border-0">
      <div>
        <p className="text-[12px] text-space-text">{label}</p>
        {detail && <p className="mt-0.5 text-[11px] leading-snug text-space-dim">{detail}</p>}
      </div>
      <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-[0.08em] ${available === true ? 'border-space-teal/50 text-space-teal' : available === false ? 'border-space-coral/50 text-space-coral' : 'border-space-line text-space-dim'}`}>
        {text}
      </span>
    </div>
  )
}

function capability(providerAvailable, policyAllows) {
  if (providerAvailable === false || policyAllows === false) return false
  if (providerAvailable === true && policyAllows === true) return true
  return null
}

function RemediationBlock({ platform, session, route, disabled, navigate }) {
  const [configuring, setConfiguring] = useState(false)
  const [reassessArmed, setReassessArmed] = useState(false)
  const status = connectionStatus(session, route, platform.activeJob)
  const findings = routeFindings(session, route.id).filter((finding) => finding.observed_encryption === 'plaintext' || finding.finding === 'plaintext')
  const policy = policyForClient(session.topology, route.client_id)
  const providers = platform.providers || []
  const providersKnown = Boolean(platform.providers)
  const qkdProviders = providers.filter((provider) => provider.source === 'qkd_emulated')
  const pqcProviders = providers.filter((provider) => provider.source === 'pqc')
  const policySources = policy?.allowed_key_sources
  const qkdAvailable = capability(
    providersKnown ? qkdProviders.some((provider) => provider.status === 'available') : null,
    policySources ? policySources.includes('qkd_emulated') : null,
  )
  const pqcAvailable = capability(
    providersKnown ? pqcProviders.some((provider) => provider.status === 'available') : null,
    policySources ? policySources.includes('pqc') : null,
  )
  const protectionJob = platform.activeJob?.type === 'protection' ? platform.activeJob : null
  const verified = routeVerifiedSecurity(session, route)

  const eligible = canEncrypt(session, route, platform.activeJob)

  if (protectionJob) {
    return <Section title="Quantum-safe remediation" hint="The backend applies policy-approved protection, then immediately re-tests protected traffic."><JobPanel job={protectionJob} /></Section>
  }

  if (verified && (status.code === 'secured' || status.code === 'degraded')) {
    const warnings = routeRisks(session, route).length
    return (
      <Section title="Quantum-safe remediation" hint="Verified evidence from the retest observer. Job completion alone is not security.">
        <div className="flex flex-wrap items-center gap-2">
          <Badge status={status} />
          <span className="text-[12px] text-space-muted">
            {fmtTime(verified.verifiedAt)} · {fmtCipher(verified.cipher)} · {verified.keySource ? keyLabel(verified.keySource) : 'key source not reported'} · receiver {verified.outcome || 'not reported'}
          </span>
        </div>
        <p className="mt-2 text-[12px] leading-relaxed text-space-muted">
          {verified.integrity ? 'Receiver verified message integrity.' : 'Message integrity was not verified.'}
          {findings.length > 0 ? ` ${findings.length} encryption finding${findings.length === 1 ? '' : 's'} resolved.` : ''}
        </p>
        {status.code === 'degraded' && <p className="mt-2 text-[12px] text-space-gold">Connection is degraded; check availability and recovery before treating it as secure.</p>}
        {(verified.plaintext != null || warnings > 0) && (
          <details className="mt-2">
            <summary className="cursor-pointer text-[11px] text-space-dim hover:text-space-muted">More detail</summary>
            <p className="mt-1.5 text-[11px] leading-relaxed text-space-dim">
              {verified.plaintext === false ? 'The plaintext canary was not seen. ' : verified.plaintext ? 'The plaintext canary was still observed. ' : ''}
              {warnings > 0 ? `${warnings} resilience warning${warnings === 1 ? '' : 's'} remain; this is not a fully risk-free connection. ` : ''}
              The before/after comparison and evidence actions are in the section above.
            </p>
          </details>
        )}
      </Section>
    )
  }

  if (!eligible) {
    return (
      <Section title="Quantum-safe remediation" hint="Contextual actions appear only when a current finding is actionable.">
        <p className="text-[13px] leading-relaxed text-space-muted">
          {session.run.stage === 'imported'
            ? 'Run a security assessment first. Encryption is not offered before a finding exists.'
            : findings.length === 0
              ? 'There is no current encryption finding for this connection, so no Encrypt action is shown.'
              : route.status !== 'available'
                ? `This route is ${route.status}; protection cannot be applied while it cannot carry traffic.`
                : 'Remediation is not available at the current run stage. Assessment evidence remains read-only.'}
        </p>
        {session.run.stage !== 'imported' && findings.length === 0 && (
          <div className="mt-3">
            {!reassessArmed ? (
              <button type="button" className="btn" disabled={disabled} onClick={() => setReassessArmed(true)}>Run assessment again</button>
            ) : (
              <div className="rounded-lg border border-space-gold/40 bg-space-gold/5 px-3 py-2.5">
                <p className="text-[12px] text-space-muted">Re-assessment starts a new run from this topology. Protection already applied to the current run will not carry over.</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" className="btn btn--primary" disabled={disabled} onClick={async () => {
                    setReassessArmed(false)
                    await platform.reassessWith(session.topology)
                  }}>Start new assessment run</button>
                  <button type="button" className="btn" onClick={() => setReassessArmed(false)}>Cancel</button>
                </div>
              </div>
            )}
          </div>
        )}
      </Section>
    )
  }

  return (
    <Section title="Quantum-safe remediation" hint="Only mechanisms the backend actually supports are offered.">
      {!configuring ? (
        <div className="space-y-3">
          <p className="text-[13px] leading-relaxed text-space-muted">
            Readable traffic was found. Protection establishes an encrypted session and re-tests delivery.
          </p>
          <button type="button" className="btn btn--primary" disabled={disabled} onClick={() => setConfiguring(true)}>Encrypt connection</button>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="rounded-xl border border-space-line bg-space-panel px-3.5 py-3">
            <h4 className="text-[13px] font-medium text-space-text">Protection configuration</h4>
            <div className="mt-2"><EndpointChain topology={session.topology} route={route} compact /></div>
            <KeyValue rows={[
              ['Detected vulnerability', 'Readable traffic (plaintext observed)'],
              ['Existing mechanism', `${fmtCipher(route.encryption)} · ${route.key_source ? keyLabel(route.key_source) : 'no declared key source'}`],
              ['Policy', policy ? `${policy.id} · allowed ${policy.allowedLabels.join(', ')}` : 'No client policy'],
              ['Protection method', 'Automatic · policy-selected'],
            ]} />
          </div>
          <div>
            <h4 className="text-[13px] font-medium text-space-text">Available capabilities</h4>
            <div className="mt-2 rounded-lg border border-space-line bg-space-panel px-3">
              <CapabilityRow label="Post-quantum key establishment (ML-KEM-768)" available={pqcAvailable}
                detail={providersKnown ? `${pqcProviders.length} provider(s) registered${policySources ? ` · policy ${policySources.includes('pqc') ? 'allows' : 'does not allow'} PQC` : ''}` : 'Provider status has not loaded'} />
              <CapabilityRow label="Quantum key distribution (emulated QKD)" available={qkdAvailable}
                detail={platform.qkd.status ? `${(platform.qkd.status.links || []).filter((link) => link.online).length} online link(s) · emulated, not physical QKD${policySources ? ` · policy ${policySources.includes('qkd_emulated') ? 'allows' : 'does not allow'} QKD` : ''}` : 'QKD status unavailable'} />
              <CapabilityRow label="AES-256-GCM authenticated payload encryption" available
                detail="Symmetric authenticated encryption; ML-KEM only establishes key material." />
            </div>
            <details className="mt-2">
              <summary className="cursor-pointer text-[11px] text-space-dim hover:text-space-muted">Why can't I choose QKD or PQC here?</summary>
              <p className="mt-1.5 text-[11px] leading-relaxed text-space-dim">
                The backend applies the policy-selected mechanism automatically and exposes no per-route override; the
                outcome is reported after the retest. Endpoint authentication is separate and is not implied by key
                establishment alone.
              </p>
            </details>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn--primary" disabled={disabled} onClick={() => { setConfiguring(false); platform.protect(route) }}>Apply protection</button>
            <button type="button" className="btn" onClick={() => setConfiguring(false)}>Cancel</button>
          </div>
        </div>
      )}
    </Section>
  )
}

function RecoveryBlock({ platform, session, route, disabled }) {
  const { run, incident, plan } = session
  const job = platform.activeJob
  const allocation = routeAllocation(session, route.id)
  if (!incident && !['incident', 'planned', 'recovered', 'validated'].includes(run.stage)) return null
  const affected = incident && ((incident.type === 'satellite_loss' && route.satellite_id === incident.target_id) ||
    (incident.type === 'gateway_quarantined' && route.gateway_id === incident.target_id))
  const rejected = (plan?.rejected_routes || []).find((item) => item.route_id === route.id)
  const recoveryJob = job && ['recovery', 'incident', 'validation'].includes(job.type) ? job : null
  return (
    <Section title="Resilience and recovery" hint="Incidents and recovery are run-level operations in the current backend. This connection's outcome is filtered from the run.">
      {incident && (
        <div className="rounded-lg border border-space-coral/50 bg-space-coral/5 px-3.5 py-3">
          <p className="text-[12px] font-medium text-space-coral">{incident.type.replaceAll('_', ' ')} · {incident.target_id}</p>
          <p className="mt-1 text-[11px] text-space-dim">Declared {fmtTime(incident.timestamp)}. {affected ? 'This connection is directly affected.' : 'This connection is not on the failed endpoint.'}</p>
        </div>
      )}
      {recoveryJob && <JobPanel job={recoveryJob} className="mt-3" />}
      {allocation && (
        <div className="mt-3 rounded-lg border border-space-line bg-space-panel px-3.5 py-3 text-[12px] text-space-muted">
          Recovery allocation: <span className="font-mono text-space-text">{allocation.route_id}</span> · {keyLabel(allocation.key_source)}
        </div>
      )}
      {rejected && <p className="mt-3 rounded-lg border border-space-gold/40 bg-space-gold/5 px-3 py-2 text-[12px] text-space-gold">Rejected during planning: {rejected.reason}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {run.stage === 'incident' && <button type="button" className="btn btn--primary" disabled={disabled} onClick={() => platform.planRecovery()}>Plan recovery</button>}
        {run.stage === 'planned' && <button type="button" className="btn btn--primary" disabled={disabled} onClick={() => platform.executeRecovery()}>Execute recovery plan</button>}
        {run.stage === 'recovered' && <button type="button" className="btn btn--primary" disabled={disabled} onClick={() => platform.validateRecovery()}>Validate recovered delivery</button>}
        {run.stage === 'validated' && <p className="text-[13px] text-space-teal">Recovery validation is recorded in the run evidence.</p>}
      </div>
      {run.stage === 'incident' && <p className="mt-2 text-[11px] text-space-dim">Plan recovery is a run-level action; the optimizer may deliberately leave a client down if no policy-compliant route exists.</p>}
    </Section>
  )
}

function BeforeAfter({ session, route, verified }) {
  const scan = routeFindings(session, route.id).find((finding) => finding.observed_encryption === 'plaintext')
  const declared = routeDeclaredSecurity(route)
  const policy = policyForClient(session.topology, route.client_id)
  const before = {
    encryption: scan?.observed_encryption || declared.encryption,
    key: declared.keySource,
    pqc: 'Not verified',
    integrity: 'Unverified',
    session: 'Inactive',
  }
  const after = {
    encryption: verified?.cipher,
    key: verified?.keySource,
    pqc: verified?.keySource && policy?.allowed_key_sources?.includes(verified.keySource) ? 'Satisfied by observed key source' : 'Not verified',
    integrity: verified?.integrity ? 'Verified at receiver' : 'Not verified',
    session: verified?.verdict === 'pass' ? 'Active · verified' : 'Not established',
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[420px] border-collapse text-left text-[12px]">
        <thead>
          <tr className="border-b border-space-line text-[10px] uppercase tracking-[0.08em] text-space-dim">
            <th scope="col" className="py-2 pr-3 font-medium">Security property</th>
            <th scope="col" className="py-2 pr-3 font-medium">Before</th>
            <th scope="col" className="py-2 font-medium">After (verified)</th>
          </tr>
        </thead>
        <tbody className="text-space-muted">
          <tr className="border-b border-space-line/60"><th scope="row" className="py-2 pr-3 font-normal text-space-text">Encryption</th><td className="py-2 pr-3">{fmtCipher(before.encryption)}</td><td className="py-2">{fmtCipher(after.encryption)}</td></tr>
          <tr className="border-b border-space-line/60"><th scope="row" className="py-2 pr-3 font-normal text-space-text">Key establishment</th><td className="py-2 pr-3">{before.key ? keyLabel(before.key) : 'Unknown'}</td><td className="py-2">{after.key ? keyLabel(after.key) : 'Not reported'}</td></tr>
          <tr className="border-b border-space-line/60"><th scope="row" className="py-2 pr-3 font-normal text-space-text">PQC / QKD policy</th><td className="py-2 pr-3">{policy ? 'Declared only' : 'No policy'}</td><td className="py-2">{after.pqc}</td></tr>
          <tr className="border-b border-space-line/60"><th scope="row" className="py-2 pr-3 font-normal text-space-text">Message integrity</th><td className="py-2 pr-3">{before.integrity}</td><td className="py-2">{after.integrity}</td></tr>
          <tr><th scope="row" className="py-2 pr-3 font-normal text-space-text">Secure session</th><td className="py-2 pr-3">{before.session}</td><td className="py-2">{after.session}</td></tr>
        </tbody>
      </table>
    </div>
  )
}

export function ConnectionPanel({ platform, route, onClose, navigate, euSpace }) {
  const { session } = platform
  const job = platform.activeJob
  const status = connectionStatus(session, route, job)
  const verified = routeVerifiedSecurity(session, route)
  const summary = assessmentSummary(session, route.id)
  const policy = policyForClient(session.topology, route.client_id)
  const disabled = platform.busy || Boolean(job)
  const endpoints = routeEndpoints(session.topology, route)
  const risks = routeRisks(session, route)
  const protectedNow = status.code === 'secured'
  const assessmentRecord = platform.assessments.find((entry) => entry.runId === session.run.run_id)

  return (
    <div className="space-y-4">
      <div className="panel p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="break-words text-[20px] font-semibold leading-tight text-space-text">{route.id}</h2>
            <div className="mt-2"><EndpointChain topology={session.topology} route={route} /></div>
          </div>
          <div className="flex flex-col items-end gap-2">
            <Badge status={status} />
            <button type="button" className="text-[11px] text-space-dim hover:text-space-text" onClick={onClose}>Close</button>
          </div>
        </div>
        <p className="mt-2 text-[12px] leading-relaxed text-space-muted">{status.detail}</p>
        <div className="mt-3">
          <KeyValue rows={[
            ['Source', endpoints[0]?.label],
            ['Destination', clientName(route.client_id)],
            ['Type', 'Multi-hop route · satellite → gateway → terminal → client'],
            ['Availability', route.status || 'unknown'],
            ['Declared encryption', `${fmtCipher(route.encryption)} · ${route.key_source ? keyLabel(route.key_source) : 'no key source'}`],
            ['Security status (declared)', route.security_status || 'UNVERIFIED'],
            ['Last assessment', assessmentRecord ? `${fmtTime(assessmentRecord.timestamp)} · run-level scan` : 'Not assessed in this run'],
            ['Last verification', summary?.assessedAt ? fmtTime(summary.assessedAt) : 'None'],
            ['Verified session', verified ? `${fmtCipher(verified.cipher)} · ${verified.keySource ? keyLabel(verified.keySource) : 'no key source'}` : 'None verified'],
            ['Policy', policy ? `${policy.id} · ${policy.allowedLabels.join(', ')}` : 'No policy'],
          ]} />
        </div>
        <p className="mt-2 text-[11px] leading-relaxed text-space-dim">
          Declared configuration is what the imported topology claims. Verified status comes only from a scan or retest observation.
        </p>
      </div>

      <DataSources session={session} route={route} euSpace={euSpace} summary={summary} />

      <AssessmentBlock platform={platform} session={session} route={route} disabled={disabled} onAssess={() => platform.assess(route)} />

      {protectedNow && verified && (
        <Section title="Before and after" hint="Values are from the scan finding and the verified retest, not from a template.">
          <BeforeAfter session={session} route={route} verified={verified} />
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className="btn" onClick={() => navigate?.('assessments')}>View security details</button>
            <button type="button" className="btn" onClick={() => navigate?.('encryption')}>View session</button>
            <button type="button" className="btn" onClick={() => navigate?.('reports')}>Export report</button>
            <button type="button" className="btn" onClick={onClose}>Return to topology</button>
          </div>
          {risks.length > 0 && <p className="mt-3 text-[12px] text-space-gold">{risks.length} resilience warning(s) remain; the connection is cryptographically secured, not fully risk-free.</p>}
        </Section>
      )}

      <RemediationBlock platform={platform} session={session} route={route} disabled={disabled} navigate={navigate} />

      <RecoveryBlock platform={platform} session={session} route={route} disabled={disabled} />

      <Section title="Connection summary" hint="The same status is used by the topology, assessments, encryption and jobs pages.">
        <div className="flex flex-wrap items-center gap-2">
          <Badge status={status} />
          <span className="text-[12px] text-space-dim">{route.status === 'available' ? 'Available' : route.status} · {summary ? `${summary.findings} finding(s)` : 'no assessment'}</span>
        </div>
      </Section>
    </div>
  )
}
