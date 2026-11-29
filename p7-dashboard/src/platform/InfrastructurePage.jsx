import { useMemo, useState } from 'react'
import { GalileoDeviceSummary } from './EuSpaceData'
import { deviceRoutes, deviceStatus, policyForClient, routeLabel, routeRetest } from './status'
import { Badge, EmptyState, EndpointChain, KeyValue, SearchField, Section, SelectField } from './ui'

const TYPES = [
  ['satellite', 'Satellite'], ['gateway', 'Ground gateway'], ['terminal', 'Terminal'], ['client', 'Client'],
]

const TYPE_LABEL = Object.fromEntries(TYPES)

function deviceList(topology) {
  if (!topology) return []
  return [
    ...topology.satellites.map((item) => ({ kind: 'satellite', item })),
    ...topology.gateways.map((item) => ({ kind: 'gateway', item })),
    ...topology.terminals.map((item) => ({ kind: 'terminal', item })),
    ...topology.clients.map((item) => ({ kind: 'client', item })),
  ]
}

export function InfrastructurePage({ platform, navigate, selectDevice, euSpace }) {
  const { session, activeJob } = platform
  const [query, setQuery] = useState('')
  const [type, setType] = useState('all')
  const [availability, setAvailability] = useState('all')
  const [security, setSecurity] = useState('all')
  const [selected, setSelected] = useState(null)

  const devices = useMemo(() => {
    if (!session) return []
    return deviceList(session.topology).map((entry) => {
      const status = deviceStatus(session, entry.kind, entry.item.id, activeJob)
      return { ...entry, status }
    })
  }, [session, activeJob])

  const filtered = useMemo(() => devices.filter(({ kind, item, status }) => {
    if (type !== 'all' && kind !== type) return false
    if (availability !== 'all' && (item.status || 'unknown') !== availability) return false
    if (security !== 'all' && status.code !== security) return false
    if (query) {
      const text = `${item.id} ${item.name || ''} ${item.status || ''}`.toLowerCase()
      if (!text.includes(query.toLowerCase())) return false
    }
    return true
  }), [devices, type, availability, security, query])

  if (!session) {
    return (
      <EmptyState
        title="No infrastructure imported"
        body="Import a topology to see its satellites, gateways, terminals and clients. Device editing is not exposed by the current backend; importing replaces the active topology."
        action={<button type="button" className="btn btn--primary" onClick={() => navigate('import')}>Import Infrastructure</button>}
      />
    )
  }

  const selectedEntry = selected ? devices.find((entry) => `${entry.kind}:${entry.item.id}` === selected) : null
  const routes = selectedEntry ? deviceRoutes(session, selectedEntry.kind, selectedEntry.item.id) : []
  const client = selectedEntry?.kind === 'client' ? selectedEntry.item : null
  const policy = client ? policyForClient(session.topology, client.id) : null

  const openInTopology = (entry) => {
    selectDevice(`${entry.kind}:${entry.item.id}`)
    navigate('topology')
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight text-space-text">Devices and connections</h1>
          <p className="mt-1 text-[13px] text-space-muted">{session.topology.satellites.length} satellites · {session.topology.gateways.length} gateways · {session.topology.terminals.length} terminals · {session.topology.clients.length} clients · {session.topology.routes.length} routes</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" onClick={() => navigate('import')}>Import / replace infrastructure</button>
          <button type="button" className="btn" onClick={() => navigate('topology')}>Open topology</button>
        </div>
      </header>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Section title="Device inventory" hint="Declared availability and derived security posture. Security is unknown until an assessment verifies it.">
          <div className="mb-3 grid gap-2 sm:grid-cols-4">
            <SearchField value={query} onChange={setQuery} placeholder="Search id, name or status" label="Search devices" />
            <SelectField label="Device type" value={type} onChange={setType} options={[['all', 'All types'], ...TYPES]} />
            <SelectField label="Availability" value={availability} onChange={setAvailability} options={[['all', 'All availability'], ['available', 'Available'], ['unavailable', 'Unavailable'], ['quarantined', 'Quarantined'], ['unknown', 'Unknown']]} />
            <SelectField label="Security status" value={security} onChange={setSecurity} options={[['all', 'All security states'], ['not_assessed', 'Not assessed'], ['vulnerable', 'Vulnerable'], ['warning', 'Warning'], ['secured', 'Secured'], ['degraded', 'Degraded'], ['unavailable', 'Unavailable']]} />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-space-line text-[11px] uppercase tracking-[0.08em] text-space-dim">
                  <th scope="col" className="py-2 pr-3 font-medium">Device</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Type</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Status</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Connections</th>
                  <th scope="col" className="py-2 pr-3 font-medium">Security status</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map(({ kind, item, status }) => {
                  const id = `${kind}:${item.id}`
                  const active = selected === id
                  return (
                    <tr key={id} className={`cursor-pointer border-b border-space-line/60 transition-colors hover:bg-space-raised/60 ${active ? 'bg-space-raised' : ''}`}
                      onClick={() => setSelected(id)}>
                      <td className="py-2.5 pr-3">
                        <button type="button" className="text-left" onClick={() => setSelected(id)}>
                          <span className="block font-medium text-space-text">{item.name || item.id}</span>
                          <span className="block font-mono text-[10px] text-space-dim">{item.id}</span>
                        </button>
                      </td>
                      <td className="py-2.5 pr-3 text-space-muted">{TYPE_LABEL[kind]}</td>
                      <td className="py-2.5 pr-3 text-space-muted">{item.status || 'unknown'}</td>
                      <td className="py-2.5 pr-3 text-space-muted">{status.routes}</td>
                      <td className="py-2.5 pr-3"><Badge status={status} /></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          {!filtered.length && <p className="mt-4 text-[13px] text-space-dim">No devices match these filters.</p>}
          <p className="mt-4 border-t border-space-line pt-3 text-[11px] leading-relaxed text-space-dim">
            Device add / update / delete is not exposed by the current backend. Importing a replacement topology is the supported change path; active sessions and assessments belong to the previous run.
          </p>
        </Section>

        <aside className="panel p-5 sm:p-6" aria-label="Device details">
          {!selectedEntry ? (
            <div>
              <h2 className="text-[17px] font-semibold text-space-text">Select a device</h2>
              <p className="mt-2 text-[13px] leading-relaxed text-space-muted">Choose a row to inspect its declared configuration, the routes that traverse it and the security evidence attached to those routes.</p>
            </div>
          ) : (
            <div>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-[22px] font-semibold leading-tight text-space-text">{selectedEntry.item.name || selectedEntry.item.id}</h2>
                  <p className="mt-0.5 font-mono text-[11px] text-space-dim">{selectedEntry.item.id}</p>
                </div>
                <Badge status={selectedEntry.status} />
              </div>
              <div className="mt-3">
                <KeyValue rows={[
                  ['Type', TYPE_LABEL[selectedEntry.kind]],
                  ['Declared availability', selectedEntry.item.status || 'unknown'],
                  ['Capacity', selectedEntry.item.capacity_mbps != null ? `${selectedEntry.item.capacity_mbps} Mbps` : null],
                  ['Priority', client ? client.priority : null],
                  ['Needs', client ? `${client.bandwidth_mbps} Mbps` : null],
                  ['RTO', client ? `${client.rto_seconds} s` : null],
                  ['Failure domains', (selectedEntry.item.failure_domains || []).join(', ') || 'None declared'],
                ]} />
              </div>
              <GalileoDeviceSummary galileo={euSpace?.galileo} deviceId={selectedEntry.item.id} kind={selectedEntry.kind} />
              {policy && (
                <div className="mt-3 rounded-lg border border-space-line bg-space-panel px-3 py-2.5">
                  <p className="text-[11px] uppercase tracking-[0.1em] text-space-dim">Security policy · {policy.id}</p>
                  <p className="mt-1 text-[12px] text-space-muted">Encryption {policy.encryption_required ? 'required' : 'not required'} · authentication {policy.authentication_required ? 'required' : 'not required'} · allowed key sources: {policy.allowedLabels.join(', ') || 'none'}</p>
                </div>
              )}
              <div className="mt-4">
                <h3 className="text-[13px] font-medium text-space-text">Connections through this device</h3>
                {routes.length ? (
                  <ul className="mt-2 space-y-2">
                    {routes.map((route) => {
                      const retest = routeRetest(session, route.id)
                      return (
                        <li key={route.id}>
                          <button type="button" className="w-full rounded-lg border border-space-line bg-space-panel px-3 py-2 text-left transition-colors hover:border-space-edge"
                            onClick={() => { platform.setSelection({ kind: 'route', id: route.id }); navigate('topology') }}>
                            <span className="block font-mono text-[11px] text-space-text">{route.id}</span>
                            <span className="mt-1 block"><EndpointChain topology={session.topology} route={route} compact /></span>
                            <span className="mt-1 block text-[11px] text-space-dim">{routeLabel(route)} · {route.status} · {retest ? `retest ${retest.verdict}` : 'not retested'}</span>
                          </button>
                        </li>
                      )
                    })}
                  </ul>
                ) : <p className="mt-2 text-[12px] text-space-dim">No routes traverse this device.</p>}
              </div>
              <button type="button" className="btn mt-4 w-full" onClick={() => openInTopology(selectedEntry)}>Open on network topology</button>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
