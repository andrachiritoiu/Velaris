import { useRef, useState } from 'react'
import { buildCustomTopology, createDraft, MODES, POLICIES } from '../lib/customTopology'

const inputClass = 'w-full min-w-0 rounded border border-space-line bg-space-void px-2.5 py-2 text-xs text-space-text'

function Field({ label, children }) {
  return <label className="block min-w-0 space-y-1 text-xs text-space-muted"><span>{label}</span>{children}</label>
}

function Rows({ title, rows, onAdd, onRemove, children }) {
  return (
    <fieldset className="space-y-3 border-b border-space-line/70 pb-4">
      <legend className="mb-2 font-display text-sm text-space-text">{title}</legend>
      {rows.map((row) => (
        <div key={row.id} className="grid gap-3 rounded border border-space-line/60 p-3 sm:grid-cols-2 lg:grid-cols-4" role="group" aria-label={row.id}>
          {children(row)}
          <button className="btn self-end justify-self-start" type="button" onClick={() => onRemove(row.id)} aria-label={`Remove ${row.id}`}>Remove</button>
        </div>
      ))}
      <button className="btn" type="button" onClick={onAdd}>Add {title.toLowerCase().replace(/s$/, '')}</button>
    </fieldset>
  )
}

export function TopologyBuilder({ busy, hidden, onImport, onClose }) {
  const [draft, setDraft] = useState(createDraft)
  const [error, setError] = useState('')
  const nextId = useRef(2)

  const update = (group, id, key, value) => setDraft((current) => ({
    ...current, [group]: current[group].map((item) => item.id === id ? { ...item, [key]: value } : item),
  }))
  const rows = (group, prefix, makeRow) => ({
    rows: draft[group],
    onRemove: (id) => setDraft((current) => ({ ...current, [group]: current[group].filter((item) => item.id !== id) })),
    onAdd: () => {
      const id = `${prefix}-${nextId.current++}`
      setDraft((current) => ({ ...current, [group]: [...current[group], { id, ...makeRow(id) }] }))
    },
  })
  const text = (group, row, key, label, required = true) => (
    <Field label={label}>
      <input className={inputClass} value={row[key]} maxLength={64} required={required}
        onChange={(event) => update(group, row.id, key, event.target.value)} />
    </Field>
  )
  const number = (group, row, key, label, min = 0, max, step = 'any') => (
    <Field label={label}>
      <input className={inputClass} type="number" value={row[key]} min={min} max={max} step={step} required
        onChange={(event) => update(group, row.id, key, event.target.value)} />
    </Field>
  )
  const select = (group, row, key, label, options) => (
    <Field label={label}>
      <select className={inputClass} value={options.some(([id]) => id === row[key]) ? row[key] : ''} required
        onChange={(event) => update(group, row.id, key, event.target.value)}>
        <option value="" disabled>Select {label.toLowerCase()}</option>
        {options.map(([id, name]) => <option key={id} value={id}>{name || id}</option>)}
      </select>
    </Field>
  )
  const references = (group, label = 'name') => draft[group].map((item) => [item.id, item[label]])

  async function submit(event) {
    event.preventDefault()
    setError('')
    try {
      const topology = buildCustomTopology(draft, `custom-${crypto.randomUUID()}`)
      if (await onImport(topology)) onClose()
    } catch (problem) {
      setError(problem.message)
    }
  }

  return (
    <section className="relative mx-auto max-w-[1680px] px-5 pt-6 sm:px-8 lg:px-10" id="topology-builder" aria-label="Custom topology" hidden={hidden}>
      <form className="panel panel--notch space-y-5 p-5 sm:p-6" onSubmit={submit}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-lg text-space-text">Build a lab topology</h2>
            <p className="mt-1 text-sm text-space-muted">Run synthetic traffic through the equipment you define. Give each client one initial traffic route and leave additional routes on standby.</p>
          </div>
          <button className="btn" type="button" onClick={onClose} disabled={busy}>Close builder</button>
        </div>
        <fieldset className="space-y-4" disabled={busy}>
          <Rows title="Satellites" {...rows('satellites', 'sat', (id) => ({ name: id, capacity: '40' }))}>
            {(row) => <>{text('satellites', row, 'name', 'Satellite name')}{number('satellites', row, 'capacity', 'Capacity (Mbps)')}</>}
          </Rows>
          <Rows title="Gateways" {...rows('gateways', 'gw', (id) => ({ name: id, capacity: '40', site: '', qkd: true }))}>
            {(row) => <>{text('gateways', row, 'name', 'Gateway name')}{number('gateways', row, 'capacity', 'Capacity (Mbps)')}
              {text('gateways', row, 'site', 'Shared ground site (optional)', false)}
              <label className="flex items-center gap-2 text-xs text-space-muted">
                <input type="checkbox" checked={row.qkd} onChange={(event) => update('gateways', row.id, 'qkd', event.target.checked)} />
                Emulated QKD link
              </label></>}
          </Rows>
          <Rows title="Terminals" {...rows('terminals', 'term', (id) => ({ name: id }))}>
            {(row) => text('terminals', row, 'name', 'Terminal name')}
          </Rows>
          <Rows title="Clients" {...rows('clients', 'client', (id) => ({ service: id, bandwidth: '10', priority: '3', rto: '30', policy: 'qkd-preferred' }))}>
            {(row) => <>{text('clients', row, 'service', 'Service name')}{number('clients', row, 'bandwidth', 'Demand (Mbps)', 0.001)}
              {number('clients', row, 'priority', 'Priority', 1, 5, '1')}{number('clients', row, 'rto', 'Recovery objective (seconds)', 0.001)}
              {select('clients', row, 'policy', 'Key policy', Object.entries(POLICIES).map(([id, policy]) => [id, policy.label]))}</>}
          </Rows>
          <Rows title="Routes" {...rows('routes', 'route', () => ({
            satellite: draft.satellites[0]?.id, gateway: draft.gateways[0]?.id, terminal: draft.terminals[0]?.id,
            client: draft.clients[0]?.id, capacity: '30', mode: 'unknown',
          }))}>
            {(row) => <>{select('routes', row, 'satellite', 'Satellite', references('satellites'))}
              {select('routes', row, 'gateway', 'Gateway', references('gateways'))}
              {select('routes', row, 'terminal', 'Terminal', references('terminals'))}
              {select('routes', row, 'client', 'Client', references('clients', 'service'))}
              {number('routes', row, 'capacity', 'Capacity (Mbps)')}
              {select('routes', row, 'mode', 'Initial simulated traffic', Object.entries(MODES))}</>}
          </Rows>
          <label className="flex items-center gap-2 text-sm text-space-muted">
            <input type="checkbox" checked={draft.pqc} onChange={(event) => setDraft({ ...draft, pqc: event.target.checked })} />
            Enable native PQC provider
          </label>
        </fieldset>
        {error && <p className="text-sm text-space-coral" role="alert">{error}</p>}
        <button className="btn btn--teal" type="submit" disabled={busy}>{busy ? 'Importing…' : 'Import and scan traffic'}</button>
      </form>
    </section>
  )
}
