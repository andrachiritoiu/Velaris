import { useEffect, useMemo, useState } from 'react'
import { api } from '../lib/api'

const SERIES = [
  { key: 'classical', label: 'Classical · X25519 / Ed25519', color: '#28a794' },
  { key: 'pqc', label: 'PQC · ML-KEM-768 / ML-DSA-65', color: '#8063d8' },
]
const INK = '#e8ecfb'
const MUTED = '#8a96b8'
const DIM = '#525d80'
const GRID = '#2a3156'

function number(value, digits = 3) {
  return value == null ? '—' : value.toFixed(digits)
}

function bytes(value) {
  if (value == null) return '—'
  if (value >= 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(2)} MiB`
  if (value >= 1024) return `${(value / 1024).toFixed(2)} KiB`
  return `${value} B`
}

function percent(value) {
  return value == null ? '—' : `${value >= 0 ? '+' : ''}${value.toFixed(1)}%`
}

function Stat({ label, classical, pqc, format = number, unit }) {
  return (
    <div className="border border-space-line/60 px-3 py-3">
      <p className="font-mono text-[9px] uppercase tracking-[0.12em] text-space-dim">{label}</p>
      <div className="mt-2 grid grid-cols-2 gap-2">
        {SERIES.map((series) => (
          <div key={series.key}>
            <span className="flex items-center gap-1.5 font-mono text-[9px] uppercase tracking-[0.08em] text-space-muted">
              <i className="h-1.5 w-1.5 rounded-full" style={{ background: series.color }} />
              {series.key === 'classical' ? 'Classical' : 'PQC'}
            </span>
            <p className="mt-0.5 font-mono text-[13px] text-space-text">
              {format(series.key === 'classical' ? classical : pqc)}{unit ? ` ${unit}` : ''}
            </p>
          </div>
        ))}
      </div>
    </div>
  )
}

function Legend() {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5" aria-label="Chart legend">
      {SERIES.map((series) => (
        <span key={series.key} className="inline-flex items-center gap-1.5 text-[10px] text-space-muted">
          <i className="h-2 w-2 rounded-sm" style={{ background: series.color }} />
          {series.label}
        </span>
      ))}
    </div>
  )
}

function DataTable({ columns, rows, caption }) {
  return (
    <details className="mt-3">
      <summary className="cursor-pointer font-mono text-[9px] uppercase tracking-[0.1em] text-space-dim">Table view</summary>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full min-w-[440px] border-collapse text-left text-[11px]">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="border-b border-space-line/60 text-space-dim">
              {columns.map((column) => <th key={column.key} scope="col" className="py-1.5 pr-4 font-normal">{column.label}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={`${caption}-${index}`} className="border-b border-space-line/30 text-space-muted">
                {columns.map((column) => (
                  <td key={column.key} className="py-1.5 pr-4 font-mono">{column.format ? column.format(row[column.key]) : row[column.key]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

function LatencyChart({ result }) {
  const groups = [
    {
      label: 'Handshake median',
      classical: result.classical.operations.handshake?.median,
      pqc: result.pqc.operations.handshake?.median,
    },
    {
      label: 'Handshake p95',
      classical: result.classical.operations.handshake?.p95,
      pqc: result.pqc.operations.handshake?.p95,
    },
  ]
  const values = groups.flatMap((group) => [group.classical, group.pqc]).filter((value) => value != null)
  if (!values.length) return <p className="text-xs text-space-dim">No handshake timings were recorded.</p>
  const width = 520
  const height = 238
  const margin = { top: 24, right: 12, bottom: 40, left: 42 }
  const plotWidth = width - margin.left - margin.right
  const plotHeight = height - margin.top - margin.bottom
  const max = Math.max(...values, 0.000001)
  const groupWidth = plotWidth / groups.length
  const barWidth = Math.min(36, groupWidth / 3.4)
  const y = (value) => margin.top + plotHeight - (value / max) * plotHeight
  const ticks = [0, 0.25, 0.5, 0.75, 1]

  return (
    <figure className="min-w-0">
      <figcaption className="font-display text-[13px] text-space-text">Measured handshake latency</figcaption>
      <Legend />
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Classical and post-quantum handshake median and p95 latency" className="mt-2 w-full">
        {ticks.map((tick) => (
          <g key={tick}>
            <line x1={margin.left} x2={width - margin.right} y1={y(max * tick)} y2={y(max * tick)} stroke={GRID} strokeWidth="1" />
            <text x={margin.left - 7} y={y(max * tick) + 3} textAnchor="end" fill={MUTED} fontSize="8" fontFamily="IBM Plex Mono, monospace">
              {number(max * tick, max < 1 ? 3 : 1)}
            </text>
          </g>
        ))}
        {groups.map((group, index) => {
          const center = margin.left + groupWidth * index + groupWidth / 2
          return (
            <g key={group.label}>
              {SERIES.map((series, seriesIndex) => {
                const value = group[series.key]
                if (value == null) return null
                const barHeight = Math.max(1, plotHeight - (value / max) * plotHeight)
                const x = center + (seriesIndex === 0 ? -barWidth - 2 : 2)
                return (
                  <g key={series.key}>
                    <rect x={x} y={y(value)} width={barWidth} height={barHeight} rx="4" fill={series.color}>
                      <title>{`${series.label} — ${group.label}: ${number(value)} ms`}</title>
                    </rect>
                    <text x={x + barWidth / 2} y={y(value) - 5} textAnchor="middle" fill={INK} fontSize="8.5" fontFamily="IBM Plex Mono, monospace">
                      {number(value, value < 1 ? 3 : 2)}
                    </text>
                  </g>
                )
              })}
              <text x={center} y={height - 18} textAnchor="middle" fill={MUTED} fontSize="8.5">
                {group.label}
              </text>
            </g>
          )
        })}
        <line x1={margin.left} x2={width - margin.right} y1={margin.top + plotHeight} y2={margin.top + plotHeight} stroke="#3a4166" strokeWidth="1" />
        <text x={margin.left - 7} y={margin.top - 8} textAnchor="end" fill={DIM} fontSize="8">ms</text>
      </svg>
      <DataTable
        caption="Handshake latency values"
        columns={[
          { key: 'label', label: 'Metric' },
          { key: 'classical', label: 'Classical (ms)', format: (value) => number(value) },
          { key: 'pqc', label: 'PQC (ms)', format: (value) => number(value) },
        ]}
        rows={groups}
      />
    </figure>
  )
}

function NetworkChart({ result }) {
  const scenarios = useMemo(() => {
    const names = [...new Set(result.network.map((item) => item.scenario))]
    return names.map((name) => ({
      name,
      classical: result.network.find((item) => item.scenario === name && item.profile === 'classical'),
      pqc: result.network.find((item) => item.scenario === name && item.profile === 'pqc'),
    }))
  }, [result.network])
  const values = scenarios.flatMap((scenario) => [scenario.classical?.modeled_handshake_latency_ms, scenario.pqc?.modeled_handshake_latency_ms]).filter((value) => value != null)
  if (!values.length) return <p className="text-xs text-space-dim">No network scenarios were configured.</p>
  const width = 640
  const margin = { top: 18, right: 66, bottom: 32, left: 154 }
  const rowHeight = 58
  const plotWidth = width - margin.left - margin.right
  const height = margin.top + scenarios.length * rowHeight + margin.bottom
  const max = Math.max(...values, 0.000001)
  const x = (value) => margin.left + (value / max) * plotWidth
  const ticks = [0, 0.5, 1]

  return (
    <figure className="min-w-0">
      <figcaption className="font-display text-[13px] text-space-text">Illustrative network model</figcaption>
      <Legend />
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Modeled end-to-end handshake latency by illustrative network scenario" className="mt-2 w-full">
        {ticks.map((tick) => (
          <g key={tick}>
            <line x1={x(max * tick)} x2={x(max * tick)} y1={margin.top} y2={height - margin.bottom} stroke={GRID} strokeWidth="1" />
            <text x={x(max * tick)} y={height - margin.bottom + 13} textAnchor="middle" fill={MUTED} fontSize="8" fontFamily="IBM Plex Mono, monospace">
              {number(max * tick, max < 10 ? 2 : 0)}
            </text>
          </g>
        ))}
        {scenarios.map((scenario, index) => {
          const top = margin.top + index * rowHeight
          return (
            <g key={scenario.name}>
              <text x={margin.left - 10} y={top + 16} textAnchor="end" fill={INK} fontSize="9" fontFamily="IBM Plex Mono, monospace">
                {scenario.name}
              </text>
              {SERIES.map((series, seriesIndex) => {
                const value = scenario[series.key]?.modeled_handshake_latency_ms
                if (value == null) return null
                const y = top + 5 + seriesIndex * 20
                return (
                  <g key={series.key}>
                    <rect x={margin.left} y={y} width={Math.max(2, x(value) - margin.left)} height="14" rx="3" fill={series.color}>
                      <title>{`${series.label} — ${scenario.name}: ${number(value)} ms modeled`}</title>
                    </rect>
                    <text x={x(value) + 7} y={y + 10} fill={INK} fontSize="8.5" fontFamily="IBM Plex Mono, monospace">
                      {number(value, 1)} ms
                    </text>
                  </g>
                )
              })}
            </g>
          )
        })}
        <line x1={margin.left} x2={margin.left} y1={margin.top} y2={height - margin.bottom} stroke="#3a4166" strokeWidth="1" />
        <text x={margin.left} y={height - 5} textAnchor="middle" fill={DIM} fontSize="8">ms</text>
      </svg>
      <p className="mt-1 text-[10px] leading-4 text-space-dim">
        Measured crypto time + one sequential round trip + serialization. Packet loss, jitter, and retransmission are not modeled.
      </p>
      <DataTable
        caption="Modeled network latency values"
        columns={[
          { key: 'name', label: 'Scenario' },
          { key: 'classical', label: 'Classical (ms)', format: (value) => number(value?.modeled_handshake_latency_ms, 1) },
          { key: 'pqc', label: 'PQC (ms)', format: (value) => number(value?.modeled_handshake_latency_ms, 1) },
        ]}
        rows={scenarios}
      />
    </figure>
  )
}

function PayloadTable({ result }) {
  if (!result.payload_comparisons.length) return <p className="text-xs text-space-dim">No payload sizes were configured.</p>
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[560px] border-collapse text-left text-[11px]">
        <caption className="sr-only">Payload encryption comparison</caption>
        <thead>
          <tr className="border-b border-space-line/60 text-space-dim">
            <th scope="col" className="py-2 pr-4 font-normal">Payload</th>
            <th scope="col" className="py-2 pr-4 font-normal">Classical enc / dec</th>
            <th scope="col" className="py-2 pr-4 font-normal">PQC enc / dec</th>
            <th scope="col" className="py-2 pr-4 font-normal">Ciphertext</th>
            <th scope="col" className="py-2 font-normal">Encryption Δ</th>
          </tr>
        </thead>
        <tbody>
          {result.payload_comparisons.map((item) => (
            <tr key={item.payload_size_bytes} className="border-b border-space-line/30 font-mono text-space-muted">
              <td className="py-2 pr-4 text-space-text">{bytes(item.payload_size_bytes)}</td>
              <td className="py-2 pr-4">{number(item.encryption_time.classical)} / {number(item.decryption_time.classical)} ms</td>
              <td className="py-2 pr-4">{number(item.encryption_time.pqc)} / {number(item.decryption_time.pqc)} ms</td>
              <td className="py-2 pr-4">{bytes(item.ciphertext_size.pqc)}</td>
              <td className="py-2">{percent(item.encryption_time.relative_overhead_percent)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function parsePayloads(value) {
  return value.split(',').map((item) => Number(item.trim())).filter((item) => Number.isInteger(item) && item > 0)
}

export function CryptoBenchmark() {
  const [result, setResult] = useState(null)
  const [summaries, setSummaries] = useState([])
  const [state, setState] = useState('loading')
  const [error, setError] = useState('')
  const [iterations, setIterations] = useState(40)
  const [warmup, setWarmup] = useState(5)
  const [payloads, setPayloads] = useState('64, 1024, 16384, 65536')
  const [rawSamples, setRawSamples] = useState(false)
  const [maxMs, setMaxMs] = useState('')
  const [maxBytes, setMaxBytes] = useState('')

  const loadLatest = () => {
    setState('loading')
    setError('')
    api.cryptoBenchmarks()
      .then(({ benchmarks }) => {
        setSummaries(benchmarks)
        if (!benchmarks.length) {
          setResult(null)
          setState('empty')
          return null
        }
        return api.cryptoBenchmark(benchmarks[0].benchmark_id).then((value) => {
          setResult(value)
          setState('ready')
        })
      })
      .catch((problem) => {
        setResult(null)
        setError(problem.message)
        setState(problem.status === 503 ? 'unavailable' : 'error')
      })
  }

  useEffect(() => {
    loadLatest()
  }, [])

  const loadBenchmark = (benchmarkId) => {
    if (!benchmarkId) return
    setState('loading')
    setError('')
    api.cryptoBenchmark(benchmarkId)
      .then((value) => {
        setResult(value)
        setState('ready')
      })
      .catch((problem) => {
        setError(problem.message)
        setState('error')
      })
  }

  const run = async () => {
    const payloadSizes = parsePayloads(payloads)
    if (!payloadSizes.length) {
      setError('Enter at least one positive integer payload size in bytes.')
      return
    }
    setState('running')
    setError('')
    try {
      const value = await api.runCryptoBenchmark({
        measured_iterations: Number(iterations),
        warmup_iterations: Number(warmup),
        payload_sizes: payloadSizes,
        include_raw_samples: rawSamples,
        max_additional_handshake_ms: maxMs === '' ? null : Number(maxMs),
        max_handshake_bytes: maxBytes === '' ? null : Number(maxBytes),
      })
      setResult(value)
      setState('ready')
      api.cryptoBenchmarks().then(({ benchmarks }) => setSummaries(benchmarks)).catch(() => {})
    } catch (problem) {
      setError(problem.message)
      setState(problem.status === 503 ? 'unavailable' : 'error')
    }
  }

  const handshake = result && {
    classical: result.classical.operations.handshake,
    pqc: result.pqc.operations.handshake,
  }

  return (
    <section className="mx-auto max-w-[1680px] px-5 pb-8 sm:px-8 lg:px-10" aria-label="Cryptographic performance benchmark">
      <div className="panel panel--notch p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <span className="kicker">Cryptographic performance</span>
            <h2 className="mt-2 font-display text-[22px] font-semibold text-space-text">Classical vs post-quantum</h2>
            <p className="mt-1 max-w-[720px] text-xs leading-5 text-space-muted">
              Real local X25519/Ed25519 and ML-KEM-768/ML-DSA-65 operations with the same HKDF-SHA256 and AES-256-GCM path.
              Network figures are illustrative models. A fast benchmark is not a production-readiness or security claim.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {summaries.length > 1 && (
              <label className="text-[10px] text-space-dim">
                <span className="mr-1">Run</span>
                <select className="border border-space-line bg-space-void px-2 py-1 font-mono text-[10px] text-space-text" value={result?.benchmark_id || ''} onChange={(event) => loadBenchmark(event.target.value)}>
                  {summaries.map((item) => <option key={item.benchmark_id} value={item.benchmark_id}>{item.generated_at?.slice(0, 19).replace('T', ' ')}</option>)}
                </select>
              </label>
            )}
            <button className="btn btn--teal" type="button" disabled={state === 'running'} onClick={run}>
              {state === 'running' ? 'Running locally…' : 'Run benchmark'}
            </button>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-end gap-3 border-y border-space-line/60 py-3 text-[11px]">
          <label className="text-space-muted">Measured iterations
            <input className="ml-2 w-20 border border-space-line bg-space-void px-2 py-1 font-mono text-space-text" type="number" min="1" max="1000" value={iterations} onChange={(event) => setIterations(event.target.value)} />
          </label>
          <label className="text-space-muted">Warm-up
            <input className="ml-2 w-20 border border-space-line bg-space-void px-2 py-1 font-mono text-space-text" type="number" min="0" max="100" value={warmup} onChange={(event) => setWarmup(event.target.value)} />
          </label>
          <label className="min-w-[230px] flex-1 text-space-muted">Payload sizes (bytes)
            <input className="ml-2 w-full max-w-[330px] border border-space-line bg-space-void px-2 py-1 font-mono text-space-text" value={payloads} onChange={(event) => setPayloads(event.target.value)} />
          </label>
          <label className="text-space-muted">Max added ms
            <input className="ml-2 w-20 border border-space-line bg-space-void px-2 py-1 font-mono text-space-text" type="number" min="0" value={maxMs} onChange={(event) => setMaxMs(event.target.value)} />
          </label>
          <label className="text-space-muted">Max bytes
            <input className="ml-2 w-24 border border-space-line bg-space-void px-2 py-1 font-mono text-space-text" type="number" min="1" value={maxBytes} onChange={(event) => setMaxBytes(event.target.value)} />
          </label>
          <label className="inline-flex items-center gap-2 text-space-muted">
            <input type="checkbox" checked={rawSamples} onChange={(event) => setRawSamples(event.target.checked)} /> Export raw samples
          </label>
        </div>

        {error && <p className="mt-4 rounded border border-space-coral/30 bg-space-void px-4 py-3 text-sm text-space-coral" role="alert">{error}</p>}
        {state === 'unavailable' && <p className="mt-4 text-xs text-space-gold">The native PQC provider is unavailable in this backend process, so the benchmark cannot run.</p>}
        {state === 'loading' && !result && <p className="mt-4 text-sm text-space-muted">Loading benchmark evidence…</p>}
        {state === 'empty' && !result && <p className="mt-4 text-sm text-space-muted">No saved benchmark yet. Run one to measure both profiles on this machine.</p>}
        {state === 'running' && <p className="mt-4 text-xs text-space-gold">Running both profiles synchronously. The API permits one run at a time.</p>}

        {result && (
          <div className={state === 'running' ? 'mt-5 opacity-60' : 'mt-5'} aria-busy={state === 'running'}>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <Stat label="Handshake median" classical={handshake.classical?.median} pqc={handshake.pqc?.median} unit="ms" />
              <Stat label="Handshake p95" classical={handshake.classical?.p95} pqc={handshake.pqc?.p95} unit="ms" />
              <Stat label="Serialized handshake" classical={result.classical.handshake.serialized_bytes} pqc={result.pqc.handshake.serialized_bytes} format={bytes} />
              <div className="border border-space-line/60 px-3 py-3">
                <p className="font-mono text-[9px] uppercase tracking-[0.12em] text-space-dim">Migration assessment</p>
                <p className="mt-2 font-display text-[15px] capitalize text-space-text">{result.migration.outcome.replaceAll('_', ' ')}</p>
                <p className="mt-1 font-mono text-[10px] text-space-muted">
                  {percent(result.migration.relative_handshake_latency_percent)} latency · {percent(result.migration.relative_handshake_bytes_percent)} bytes
                </p>
                <p className="mt-1 text-[10px] leading-4 text-space-dim">Optional thresholds only; not a production decision.</p>
              </div>
            </div>

            <div className="mt-4 grid gap-6 lg:grid-cols-2">
              <LatencyChart result={result} />
              <NetworkChart result={result} />
            </div>

            <section className="mt-6" aria-label="Payload encryption comparison">
              <h3 className="font-display text-[13px] text-space-text">AES-256-GCM payload comparison</h3>
              <PayloadTable result={result} />
            </section>

            <div className="mt-5 flex flex-wrap items-start justify-between gap-3 border-t border-space-line/60 pt-4">
              <div className="text-[10px] leading-5 text-space-dim">
                <p>Benchmark {result.benchmark_id} · {result.generated_at} · {result.environment.python_version}</p>
                <p>{result.environment.platform} · {result.environment.cryptography_version} · liboqs {result.environment.liboqs_version || '—'}</p>
                <p className="mt-1">Measured locally; network latency is modeled, not measured. No private keys or shared secrets are included.</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <a className="btn" href={`/api/security/benchmarks/${encodeURIComponent(result.benchmark_id)}/export/json`} target="_blank" rel="noreferrer">Export JSON</a>
                <a className="btn" href={`/api/security/benchmarks/${encodeURIComponent(result.benchmark_id)}/export/csv`} target="_blank" rel="noreferrer">Export CSV</a>
              </div>
            </div>

            <details className="mt-4">
              <summary className="cursor-pointer font-mono text-[9px] uppercase tracking-[0.1em] text-space-dim">Limitations and assumptions</summary>
              <div className="mt-2 text-[10px] leading-5 text-space-dim">
                {result.limitations.map((item) => <p key={item}>· {item}</p>)}
                {result.network[0]?.assumptions.map((item) => <p key={item}>· {item}</p>)}
              </div>
            </details>
          </div>
        )}
      </div>
    </section>
  )
}
