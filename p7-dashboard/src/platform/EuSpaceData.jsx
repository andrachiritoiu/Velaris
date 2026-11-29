import { Badge } from './ui'

const fmtDateTime = (value) => {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString(undefined, {
    timeZone: 'UTC', dateStyle: 'medium', timeStyle: 'short',
  }) + ' UTC'
}

const shortSha = (value) => (value ? `${value.slice(0, 12)}…${value.slice(-6)}` : '—')
const fmtNumber = (value) => (typeof value === 'number' ? value.toFixed(2) : '—')

function SourceStatus({ source, loading, fallback }) {
  if (loading) return <Badge status={{ label: 'Loading', tone: 'neutral' }} />
  if (!source) return <Badge status={{ label: 'Unavailable', tone: 'critical' }} />
  if (source.status === 'unavailable') return <Badge status={{ label: 'Unavailable', tone: 'critical' }} />
  if (fallback) return <Badge status={{ label: fallback, tone: 'warning' }} />
  return <Badge status={{ label: 'Connected', tone: 'success' }} />
}

function Row({ label, children }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 border-b border-space-line/50 py-1.5 last:border-0">
      <dt className="text-[11px] text-space-dim">{label}</dt>
      <dd className="min-w-0 max-w-[70%] break-words text-right text-[11px] leading-snug text-space-muted">{children ?? '—'}</dd>
    </div>
  )
}

function Coverage({ bbox }) {
  if (!Array.isArray(bbox) || bbox.length < 4) return '—'
  const [west, south, east, north] = bbox
  const lon = (value) => `${Math.abs(value).toFixed(2)}°${value >= 0 ? 'E' : 'W'}`
  const lat = (value) => `${Math.abs(value).toFixed(2)}°${value >= 0 ? 'N' : 'S'}`
  return `${lon(west)}–${lon(east)}, ${lat(south)}–${lat(north)}`
}

function Limitations({ source, coordinatesNote }) {
  if (!source?.limitations?.length && !coordinatesNote) return null
  return (
    <details className="mt-3 border-t border-space-line pt-2.5 text-[11px] text-space-dim">
      <summary className="cursor-pointer text-space-muted">Provenance and limitations</summary>
      {coordinatesNote && <p className="mt-2 leading-relaxed">{coordinatesNote}</p>}
      <ul className="mt-2 list-disc space-y-1 pl-4 leading-relaxed">
        {(source?.limitations || []).map((item) => <li key={item}>{item}</li>)}
      </ul>
      {source?.warnings?.length > 0 && (
        <ul className="mt-2 space-y-1 text-space-gold">
          {source.warnings.map((item) => <li key={item}>{item}</li>)}
        </ul>
      )}
    </details>
  )
}

export function GalileoDeviceSummary({ galileo, deviceId, kind }) {
  if (kind !== 'gateway') return null
  if (!galileo) {
    return <p className="mt-3 border-t border-space-line pt-3 text-[11px] leading-relaxed text-space-dim">Galileo integration status is unavailable; no timing claim is made for this gateway.</p>
  }
  if (galileo.status !== 'connected') {
    return <p className="mt-3 border-t border-space-line pt-3 text-[11px] leading-relaxed text-space-gold">Galileo data is unavailable: {galileo.error || 'no verified cache'}. No timing claim is made for this gateway.</p>
  }
  const gateway = (galileo.gateways || []).find((item) => item.id === deviceId)
  if (!gateway) {
    return <p className="mt-3 border-t border-space-line pt-3 text-[11px] leading-relaxed text-space-dim">No Galileo timing site is mapped to this gateway in the P2 sidecar. No Galileo claim is made here.</p>
  }
  const site = (galileo.sites || []).find((item) => item.id === gateway.timing_site_id)
  const tone = gateway.timing_status === 'VERIFIED' ? 'text-space-teal' : gateway.timing_status === 'DEGRADED' ? 'text-space-gold' : 'text-space-coral'
  return (
    <div className="mt-3 border-t border-space-line pt-3">
      <p className="text-[11px] uppercase tracking-[0.1em] text-space-dim">Galileo timing reference</p>
      <dl className="mt-1">
        <Row label="Timing site">{gateway.timing_site_id || 'None mapped'}</Row>
        <Row label="Timing status"><span className={tone}>{gateway.timing_status || 'UNKNOWN'}</span></Row>
        <Row label="Usable SVs in view">{site?.usable_svs ?? '—'}</Row>
        <Row label="Signal health">{galileo.constellation ? `${galileo.constellation.usable.length}/${galileo.constellation.total_svs} usable · ${galileo.constellation.unusable.length} unhealthy` : '—'}</Row>
        <Row label="Timing reference">Broadcast ephemeris epoch (GST; no leap-second offset applied)</Row>
        <Row label="Gateway state (timing-derived)">{gateway.node_status}</Row>
        <Row label="Site coordinates">{site ? `${site.latitude.toFixed(4)}, ${site.longitude.toFixed(4)}` : '—'}</Row>
        <Row label="Coordinates source">{site?.coordinates_source || 'Declared demo input; not a Galileo PVT fix'}</Row>
        <Row label="Evaluation epoch">{fmtDateTime(galileo.evaluation_epoch)}</Row>
        <Row label="Data source">{galileo.dataset?.file_name || '—'}</Row>
        <Row label="SHA-256"><span className="font-mono" title={galileo.dataset?.sha256 || ''}>{shortSha(galileo.dataset?.sha256)}</span></Row>
        <Row label="OSNMA authentication">Not implemented — no authentication result is claimed</Row>
        <Row label="Altitude / accuracy">Not provided by this navigation dataset</Row>
      </dl>
      <p className="mt-2 text-[11px] leading-relaxed text-space-dim">
        This is a timing-site assessment, not a PVT fix. Timing can degrade the gateway; it does not determine encryption.
      </p>
    </div>
  )
}

function CopernicusSource({ source, error, loading }) {
  const scene = source?.scene
  const query = source?.search
  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-[15px] font-semibold text-space-text">Copernicus</h3>
        <SourceStatus source={source} loading={loading} fallback={source?.status === 'connected' && !scene ? 'Connected · no scene' : null} />
      </div>
      <p className="mt-0.5 text-[11px] text-space-dim">Earth Observation · Copernicus Data Space Ecosystem · metadata only</p>

      <dl className="mt-2">
        <Row label="Dataset">{`${source?.product || 'Sentinel-2 L2A (MSIL2A)'}${scene?.platform ? ` · ${scene.platform}` : ''}`}</Row>
        <Row label="Source">Copernicus Data Space Ecosystem (CDSE)</Row>
        <Row label="Active scene"><span className="font-mono">{scene?.id || (error || source?.error || 'No scene loaded')}</span></Row>
        {scene && <Row label="Acquired (UTC)">{fmtDateTime(scene.acquired_at)}</Row>}
        {scene && <Row label="Cloud cover">{scene.cloud_cover == null ? 'Not reported' : `${fmtNumber(scene.cloud_cover)}%`}</Row>}
        {scene && <Row label="Coverage">{Coverage({ bbox: scene.bbox })}</Row>}
        {query && <Row label="Query">{`${query.collection} · cloud < ${query.cloud_cover_lt}% · ${query.order} · bbox ${query.bbox.join(', ')}`}</Row>}
        <Row label="Last update">{source ? `${fmtDateTime(source.fetched_at)}${source.cached ? ' · cached' : ' · live query'}` : '—'}</Row>
        <Row label="Assessment use">
          <span className="text-space-sky">Metadata only — not an assessment input</span>
        </Row>
        <Row label="Consuming modules">api/space.py · EU Space Data panel · globe footprint</Row>
      </dl>

      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px]">
        {scene?.item_url && <a className="text-space-sky underline decoration-space-sky/40 underline-offset-2 hover:text-space-text" href={scene.item_url} target="_blank" rel="noreferrer">View data details</a>}
        {scene?.thumbnail_url && <a className="text-space-sky underline decoration-space-sky/40 underline-offset-2 hover:text-space-text" href={scene.thumbnail_url} target="_blank" rel="noreferrer">Browse thumbnail (external)</a>}
        <a className="text-space-sky underline decoration-space-sky/40 underline-offset-2 hover:text-space-text" href={source?.official_source || 'https://dataspace.copernicus.eu/'} target="_blank" rel="noreferrer">Copernicus Data Space</a>
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-space-dim">
        Only the scene footprint is drawn on the globe. Sentinel-2 footprints are small at globe scale; the sky locator ring marks the scene centre while the outline stays true to the reported geometry. The globe's base map is a static general-purpose Earth texture, not Copernicus imagery. The browse thumbnail is an external asset and is not embedded, treated as an Earth texture or consumed by the security assessment.
      </p>
      <Limitations source={source} />
    </div>
  )
}

function GalileoSource({ source, error, loading, compact }) {
  const dataset = source?.dataset
  const constellation = source?.constellation
  const unhealthy = constellation?.unusable?.length || 0
  return (
    <div className="min-w-0 lg:border-l lg:border-space-line lg:pl-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-[15px] font-semibold text-space-text">Galileo</h3>
        <SourceStatus source={source} loading={loading} />
      </div>
      <p className="mt-0.5 text-[11px] text-space-dim">Positioning, Navigation &amp; Timing · real cached broadcast navigation</p>
      {source?.warnings?.length > 0 && <p className="mt-1 text-[11px] leading-relaxed text-space-gold">{source.warnings.join(' ')}</p>}

      <dl className="mt-2">
        <Row label="Dataset"><span className="font-mono">{dataset?.file_name || (error || source?.error || 'No verified cache')}</span></Row>
        <Row label="Source">{dataset?.source_archive || '—'}</Row>
        <Row label="Retrieved">{fmtDateTime(dataset?.retrieved_at)}</Row>
        <Row label="SHA-256"><span className="font-mono" title={dataset?.sha256 || ''}>{shortSha(dataset?.sha256)}</span></Row>
        <Row label="Evaluation epoch">{fmtDateTime(source?.evaluation_epoch)}</Row>
        <Row label="Constellation">
          {constellation
            ? `${constellation.usable.length}/${constellation.total_svs} usable · ${unhealthy} unhealthy · ${constellation.status}`
            : 'Not available'}
        </Row>
        <Row label="Parameters">{`SV health/SISA · ${source?.elevation_mask_deg ?? 10}° elevation mask · min ${source?.min_usable_svs ?? 4} SVs`}</Row>
        <Row label="Assessment use">
          <span className="text-space-teal">Real recorded timing — used in the assessment</span>
        </Row>
        <Row label="Consuming modules">space.galileo / geometry / pipeline · graph.p1_adapter</Row>
      </dl>

      {source?.sites?.length > 0 && (
        <div className="mt-2 border-t border-space-line/60 pt-2">
          <p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Timing sites</p>
          <ul className="mt-1 space-y-1">
            {source.sites.map((site) => (
              <li key={site.id} className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <span className="font-mono text-space-text">{site.id}</span>
                <span className="text-space-muted">{site.status} · {site.usable_svs ?? '—'} SVs · {site.gateways.join(', ') || 'no gateway'}</span>
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[10px] leading-relaxed text-space-dim">Site and gateway rows use the P2 demo sidecar mapping; the timing values are computed from the real cached navigation file.</p>
        </div>
      )}
      {source?.gateways?.length > 0 && (
        <p className="mt-2 text-[11px] leading-relaxed text-space-dim">
          Gateway effect (P2 sidecar mapping): {source.gateways.map((gateway) => `${gateway.id} → ${gateway.timing_site_id || 'no site'} · ${gateway.node_status}`).join(' · ')}
        </p>
      )}

      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px]">
        <a className="text-space-sky underline decoration-space-sky/40 underline-offset-2 hover:text-space-text" href="/api/space/galileo" target="_blank" rel="noreferrer">View data details</a>
        {dataset?.source_url && <a className="text-space-sky underline decoration-space-sky/40 underline-offset-2 hover:text-space-text" href={dataset.source_url} target="_blank" rel="noreferrer">Source navigation file</a>}
        <a className="text-space-sky underline decoration-space-sky/40 underline-offset-2 hover:text-space-text" href={source?.official_source || 'https://www.gsc-europa.eu/'} target="_blank" rel="noreferrer">European GNSS Service Centre</a>
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-space-dim">
        {compact ? 'Timing status can degrade a gateway; it does not determine encryption.' : 'Only SV health, SISA and broadcast-ephemeris visibility are used. No Galileo PVT position or OSNMA authentication result is claimed; site coordinates are declared demo inputs.'}
      </p>
      <Limitations source={source} coordinatesNote={source?.sites?.[0]?.coordinates_source} />
    </div>
  )
}

function Pipeline({ copernicus, galileo }) {
  const galileoReal = galileo?.status === 'connected' && galileo?.classification === 'REAL_RECORDED'
  const copernicusContext = copernicus?.status === 'connected'
  return (
    <div className="mt-4 border-t border-space-line pt-3">
      <p className="text-[10px] uppercase tracking-[0.1em] text-space-dim">Data pipeline</p>
      <div className="mt-2 space-y-2 text-[11px] leading-relaxed">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={`rounded-full border px-2 py-0.5 ${galileoReal ? 'border-space-teal/50 bg-space-teal/10 text-space-teal' : 'border-space-line text-space-dim'}`}>Galileo · timing</span>
          <span aria-hidden="true" className="text-space-dim">→</span>
          <span className="text-space-muted">timing assessment</span>
          <span aria-hidden="true" className="text-space-dim">→</span>
          <span className="text-space-muted">gateway availability</span>
          <span aria-hidden="true" className="text-space-dim">→</span>
          <span className="text-space-muted">digital twin</span>
          <span aria-hidden="true" className="text-space-dim">→</span>
          <span className="text-space-muted">security assessment</span>
          <span aria-hidden="true" className="text-space-dim">→</span>
          <span className="text-space-muted">PQC / QKD</span>
          <span aria-hidden="true" className="text-space-dim">→</span>
          <span className="text-space-muted">validation</span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={`rounded-full border px-2 py-0.5 ${copernicusContext ? 'border-space-sky/50 bg-space-sky/10 text-space-sky' : 'border-space-line text-space-dim'}`}>Copernicus · metadata</span>
          <span aria-hidden="true" className="text-space-dim">→</span>
          <span className="text-space-muted">environmental context and globe footprint</span>
          <span className="text-space-dim">— not an assessment input</span>
        </div>
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-space-dim">
        OrbitalShield contributions: the network simulator and digital twin, scan/retest evidence, PQC/QKD protection and recovery validation.
        Copernicus and Galileo do not determine encryption; encryption findings come from the network/security assessment.
      </p>
    </div>
  )
}

export function EuSpaceData({ euSpace, compact = false, className = '' }) {
  if (!euSpace) return null
  const { copernicus, galileo, errors, loading, refreshing, refresh, error } = euSpace
  return (
    <section className={`panel min-w-0 p-5 sm:p-6 ${className}`} aria-label="EU space data">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-[17px] font-semibold leading-tight text-space-text">EU space data</h2>
          <p className="mt-1 max-w-3xl text-[12px] leading-relaxed text-space-dim">
            What each programme actually contributes to this run. Copernicus is context; Galileo is a real timing input. Neither determines encryption.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {refreshing && <span className="text-[11px] text-space-dim">Refreshing…</span>}
          <button type="button" className="btn" disabled={refreshing} onClick={refresh}>Refresh</button>
        </div>
      </div>
      {error && <p className="mt-3 rounded-lg border border-space-coral/50 bg-space-coral/5 px-3 py-2 text-[12px] text-space-coral" role="alert">{error}</p>}
      <div className="mt-4 grid gap-5 lg:grid-cols-2">
        <CopernicusSource source={copernicus} error={errors?.copernicus} loading={loading} />
        <GalileoSource source={galileo} error={errors?.galileo} loading={loading} compact={compact} />
      </div>
      <Pipeline copernicus={copernicus} galileo={galileo} />
    </section>
  )
}
