import { breakImpact, clientName, keyLabel, STAGES, stageResult } from './mission'

const plural = (n, word) => `${n} ${n === 1 ? word : `${word}s`}`

function Result({ result, onHighlight }) {
  if (!result) return null
  return (
    <section aria-live="polite" className="console-reveal">
      <h3 className="text-[13px] text-space-dim">What just happened</h3>
      <p className="mt-1.5 text-[19px] font-medium leading-snug text-space-text">{result.headline}</p>
      {result.lines.length > 0 && (
        <ul className="mt-2.5 space-y-1.5 text-[14px] leading-relaxed text-space-muted">
          {result.lines.map((line) => <li key={line}>{line}</li>)}
        </ul>
      )}
      {result.findings?.length > 0 && (
        <ul className="mt-4 space-y-2" aria-label="Findings">
          {result.findings.map((finding) => (
            <li key={finding.id}>
              <button type="button"
                className="w-full rounded-xl border border-space-line px-3.5 py-2.5 text-left transition-colors duration-150 hover:border-space-edge hover:bg-space-raised focus-visible:bg-space-raised"
                onMouseEnter={() => onHighlight(finding.routes)} onMouseLeave={() => onHighlight(null)}
                onFocus={() => onHighlight(finding.routes)} onBlur={() => onHighlight(null)}>
                <span className="flex items-center gap-2 text-[14px] text-space-text">
                  <span aria-hidden="true" className={`h-2 w-2 shrink-0 rounded-full ${finding.tone === 'ember' ? 'bg-space-coral' : 'bg-space-gold'}`} />
                  {finding.title}
                </span>
                <span className="mt-0.5 block pl-4 text-[13px] leading-snug text-space-dim">{finding.detail}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <details className="group mt-4 border-t border-space-line pt-3">
        <summary className="cursor-pointer list-none text-[14px] text-space-muted marker:hidden hover:text-space-text">
          <span className="inline-flex items-center gap-1.5">
            Why it matters
            <svg aria-hidden="true" width="10" height="10" viewBox="0 0 10 10" className="transition-transform duration-200 group-open:rotate-90"><path d="M3.5 2 6.5 5 3.5 8" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </span>
        </summary>
        <p className="mt-2 text-[14px] leading-relaxed text-space-muted">{result.why}</p>
      </details>
    </section>
  )
}

function Device({ session, node, onBack }) {
  const routes = session.topology.routes.filter((r) =>
    r[`${node.kind}_id`] === node.ref)
  const item = node.item
  const title = node.kind === 'client' ? clientName(node.ref) : item.name || node.ref
  const allocation = node.kind === 'client' ? session.plan?.allocations.find((a) => a.client_id === node.ref) : null
  const rows = [
    ['ID', node.ref],
    item.capacity_mbps != null && ['Capacity', `${item.capacity_mbps} Mbps`],
    item.bandwidth_mbps != null && ['Needs', `${item.bandwidth_mbps} Mbps`],
    item.priority != null && ['Priority', String(item.priority)],
    item.security_policy && ['Allowed keys', item.security_policy.allowed_key_sources.map(keyLabel).join(', ')],
    ['Routes through it', String(routes.length)],
    allocation && ['Recovery route', `${allocation.route_id.split(':').slice(1).join(' → ')} · ${keyLabel(allocation.key_source)}`],
  ].filter(Boolean)
  return (
    <section>
      <button type="button" className="text-[13px] text-space-muted hover:text-space-text" onClick={onBack}>← Back to the mission</button>
      <h2 className="mt-3 text-[22px] font-semibold leading-tight">{title}</h2>
      <dl className="mt-3">
        {rows.map(([k, v]) => <div key={k} className="readout-row"><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
    </section>
  )
}

export function StageCard({ workflow, mission, target, hovered, selectedDevice, onCloseDevice, onHighlight, onBuild, onAdvance, resultId }) {
  const { session, busy, connection } = workflow

  if (connection === 'offline') {
    return (
      <div className="space-y-4">
        <h2 className="text-[22px] font-semibold">The lab backend is not reachable</h2>
        <p className="text-[14px] leading-relaxed text-space-muted">Start the FastAPI backend on port 8000, then try again.</p>
        <button className="btn btn--primary" type="button" disabled={busy} onClick={workflow.connect}>{busy ? 'Connecting…' : 'Try again'}</button>
      </div>
    )
  }

  if (!session) {
    return (
      <div className="space-y-5">
        <h2 className="text-[24px] font-semibold leading-tight">Run the mission</h2>
        <p className="text-[15px] leading-relaxed text-space-muted">
          Six steps on a small fictional satellite network: find what is exposed, encrypt it, break part of it,
          recover, prove the recovery worked, then report.
        </p>
        <div className="flex flex-wrap gap-2.5">
          <button className="btn btn--primary" type="button" disabled={busy || connection !== 'online'} onClick={workflow.newRun}>
            {busy ? 'Loading…' : 'Use the example network'}
          </button>
          <button className="btn" type="button" disabled={busy || connection !== 'online'} onClick={onBuild}>Build your own</button>
        </div>
        {connection === 'idle' && <p className="text-[13px] text-space-dim">Connecting to the lab…</p>}
      </div>
    )
  }

  if (selectedDevice && mission.stage?.id !== 'break') {
    return <Device session={session} node={selectedDevice} onBack={onCloseDevice} />
  }

  const stage = mission.stage
  const result = resultId ? stageResult(session, resultId) : null
  const breaking = stage?.id === 'break'
  const preview = breaking ? breakImpact(session, target || (hovered && ['satellite', 'gateway'].includes(hovered.kind) ? { kind: hovered.kind, id: hovered.ref } : null)) : null
  const running = session.run.status === 'running'

  return (
    <div className="space-y-6">
      {stage ? (
        <section>
          <p className="text-[13px] text-space-dim">Step {mission.index + 1} of {STAGES.length}</p>
          <h2 className="mt-1 text-[26px] font-semibold leading-tight">{mission.reviewing ? 'Review the plan' : stage.label}</h2>
          <p className="mt-2 text-[15px] leading-relaxed text-space-muted">
            {mission.reviewing
              ? 'The plan is ready but nothing has moved yet. Check who gets restored, and who is left down on purpose, then run it.'
              : stage.intro}
          </p>
          {breaking && (
            <div className="mt-4 rounded-xl border border-space-line px-3.5 py-3 text-[14px] leading-relaxed" aria-live="polite">
              {preview ? (
                <>
                  <p className="text-space-text">
                    Breaking <b className="font-semibold">{preview.node.id}</b> cuts{' '}
                    {preview.clients.length ? <>{plural(preview.clients.length, 'client')}: {preview.clients.map(clientName).join(', ')}</> : 'no client that is using it right now'}.
                  </p>
                  {!target && <p className="mt-1 text-space-dim">Click it on the diagram to choose it.</p>}
                </>
              ) : (
                <p className="text-space-muted">Pick a satellite or ground gateway on the diagram. The ringed ones can be broken.</p>
              )}
            </div>
          )}
          <button className="btn btn--primary mt-5 min-h-[44px] px-5 text-[14px]" type="button"
            disabled={busy || running || (breaking && !target)} onClick={onAdvance}>
            {busy ? 'Working…' : breaking && target ? `Break ${target.id}` : mission.action}
          </button>
        </section>
      ) : (
        <section>
          <h2 className="text-[26px] font-semibold leading-tight">Mission complete</h2>
          <p className="mt-2 text-[15px] leading-relaxed text-space-muted">Every step left evidence. Open the tabs below the diagram to inspect it, or start again.</p>
          <div className="mt-5 flex flex-wrap gap-2.5">
            <button className="btn btn--primary" type="button" disabled={busy} onClick={workflow.newRun}>Run it again</button>
            <button className="btn" type="button" disabled={busy} onClick={onBuild}>Build your own</button>
          </div>
        </section>
      )}
      {result && <div className="border-t border-space-line pt-5"><Result key={resultId} result={result} onHighlight={onHighlight} /></div>}
    </div>
  )
}
