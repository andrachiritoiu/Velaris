import { Badge, KeyValue } from './ui'

const fmtUtc = (value) => {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString(undefined, { timeZone: 'UTC', dateStyle: 'medium', timeStyle: 'short' }) + ' UTC'
}

function sourceStatus(euSpace, source) {
  if (!euSpace) return { label: 'Loading', tone: 'neutral' }
  if (!source) return { label: 'Unavailable', tone: 'critical' }
  if (source.status === 'connected') return { label: 'Connected', tone: 'success' }
  return { label: 'Unavailable', tone: 'critical' }
}

function UsageItem({ children }) {
  return <li className="flex gap-2 text-[12px] leading-relaxed text-space-muted"><span aria-hidden="true" className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-space-edge" />{children}</li>
}

export function ProgrammePanel({ programme, euSpace, navigate, gatewayId, onSelectGateway, onClose }) {
  const copernicus = programme.id === 'copernicus'
  const source = copernicus ? euSpace?.copernicus : euSpace?.galileo
  const status = sourceStatus(euSpace, source)
  const scene = euSpace?.copernicus?.scene
  const constellation = euSpace?.galileo?.constellation
  const sites = euSpace?.galileo?.sites || []

  const rows = copernicus ? [
    ['Programme', 'Copernicus'],
    ['Discipline', 'Earth Observation'],
    ['Integration', 'Live CDSE scene metadata · context only'],
    ['Active scene', scene?.id || source?.error || 'No scene loaded'],
    ['Acquired (UTC)', scene ? fmtUtc(scene.acquired_at) : null],
    ['Cloud cover', scene?.cloud_cover != null ? `${scene.cloud_cover.toFixed(2)}%` : null],
    ['Assessment use', 'Metadata only — not an assessment input'],
    ['Representative position', 'Illustrative orbit, not Copernicus telemetry'],
  ] : [
    ['Programme', 'Galileo'],
    ['Discipline', 'Positioning, Navigation & Timing'],
    ['Integration', 'Real cached broadcast navigation · timing input'],
    ['Dataset', euSpace?.galileo?.dataset?.file_name || source?.error || 'No verified cache'],
    ['Constellation', constellation ? `${constellation.usable.length}/${constellation.total_svs} usable · ${constellation.status}` : null],
    ['Evaluation epoch', euSpace?.galileo ? fmtUtc(euSpace.galileo.evaluation_epoch) : null],
    ['Assessment use', 'Real recorded timing — used in the assessment'],
    ['Representative position', 'Illustrative orbit, not Galileo telemetry'],
  ]

  return (
    <div className="space-y-4">
      <div className="panel p-5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full" style={{ background: programme.accent }} />
              <h2 className="text-[21px] font-semibold leading-tight text-space-text">{programme.name}</h2>
            </div>
            <p className="mt-0.5 text-[12px] text-space-muted">{programme.subtitle}</p>
          </div>
          <Badge status={status} />
        </div>

        <div className="mt-2 flex flex-wrap gap-1.5 text-[10px] uppercase tracking-[0.08em] text-space-dim">
          <span className="rounded-full border border-space-line px-2 py-0.5" style={{ borderColor: programme.accent }}>{programme.badge}</span>
          <span className="rounded-full border border-space-line px-2 py-0.5">Representative satellite</span>
          <span className="rounded-full border border-space-line px-2 py-0.5">Illustrative orbit</span>
        </div>

        <p className="mt-3 text-[12px] leading-relaxed text-space-muted">
          This is a representative {programme.name} programme satellite in the operations view. Its orbit is illustrative;
          no live official Copernicus or Galileo telemetry is claimed.
        </p>

        <div className="mt-3">
          <KeyValue rows={rows} />
        </div>

        {!copernicus && sites.length > 0 && (
          <div className="mt-3 border-t border-space-line/60 pt-2">
            <p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Timing sites used</p>
            <ul className="mt-1 space-y-1">
              {sites.map((site) => (
                <li key={site.id} className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <span className="font-mono text-space-text">{site.id}</span>
                  <span className="text-space-muted">{site.status} · {site.usable_svs ?? '—'} SVs · {site.gateways.join(', ') || 'no gateway'}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="mt-3 rounded-lg border border-space-line bg-space-panel px-3 py-2.5">
          <p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Data usage</p>
          <ul className="mt-2 space-y-1.5">
            {copernicus ? (
              <>
                <UsageItem>Globe scene footprint layer, drawn from the real STAC geometry when a scene is loaded.</UsageItem>
                <UsageItem>EU Space Data panel on Overview, Network Topology and Reports.</UsageItem>
                <UsageItem>Security report provenance, marked <span className="text-space-sky">METADATA_ONLY</span> and not used.</UsageItem>
                <UsageItem><span className="text-space-text">Not used for</span> route eligibility, protection or encryption findings.</UsageItem>
              </>
            ) : (
              <>
                <UsageItem>P2 timing assessment from the SHA-256 verified cached broadcast navigation file.</UsageItem>
                <UsageItem>Gateway timing status and route-eligibility context; site rows are shown above.</UsageItem>
                <UsageItem>Gateway device details and connection assessment inputs.</UsageItem>
                <UsageItem>Security report provenance, marked <span className="text-space-teal">REAL_RECORDED</span> and used as timing input.</UsageItem>
                <UsageItem><span className="text-space-text">Not used for</span> encryption determination. No PVT position or OSNMA authentication result is claimed.</UsageItem>
              </>
            )}
          </ul>
          <p className="mt-2 text-[11px] leading-relaxed text-space-dim">
            Usage reflects the integration in this repository. The satellite model and orbit are illustrative UI storytelling.
          </p>
        </div>

        {source?.error && <p className="mt-2 text-[11px] leading-relaxed text-space-gold">Data source note: {source.error}</p>}

        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" className="btn btn--primary" onClick={() => document.querySelector('section[aria-label="EU space data"]')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}>
            EU data panel
          </button>
          {!copernicus && gatewayId && onSelectGateway && (
            <button type="button" className="btn" onClick={() => onSelectGateway(gatewayId)}>Gateway timing</button>
          )}
          {navigate && <button type="button" className="btn" onClick={() => navigate('reports')}>Reports</button>}
          <button type="button" className="btn" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  )
}
