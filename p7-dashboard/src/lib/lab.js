const labels = {
  aes_256_gcm: 'AES-256-GCM',
  pqc: 'PQC',
  qkd_emulated: 'Emulated QKD',
  session_mismatch: 'Session mismatch',
  unavailable: 'Unavailable',
}

export function label(value) {
  if (typeof value !== 'string' || !value) return 'Unknown'
  const key = value.toLowerCase()
  return labels[key] || key.replaceAll('_', ' ').replace(/^./, (first) => first.toUpperCase())
}

export async function requestLabDemo(signal, incidentType) {
  const query = incidentType ? `?${new URLSearchParams({ incident_type: incidentType })}` : ''
  const response = await fetch(`/api/lab/demo${query}`, {
    method: 'POST',
    headers: { Accept: 'application/json' },
    signal,
  })
  const result = await response.json().catch(() => null)
  if (!response.ok) throw new Error(result?.error?.message || `Lab backend returned HTTP ${response.status}.`)
  if (!result?.run?.run_id || !result.topology || !result.plan || !result.report ||
      !Array.isArray(result.results) || !Array.isArray(result.events) || !Array.isArray(result.findings)) {
    throw new Error('The lab backend returned an incomplete result.')
  }
  return result
}

const groupStyles = {
  satellite: { x: -1.55, type: 'satellite', role: 'Satellite', color: '#4fe3c7' },
  gateway: { x: -0.55, type: 'ground', role: 'Ground gateway', color: '#6ea8ff' },
  terminal: { x: 0.38, type: 'ground', role: 'Terminal', color: '#a3adfa' },
  client: { x: 1.35, type: 'service', role: 'Mission service', color: '#ffb15c' },
}

function positionGroup(resources, kind) {
  const style = groupStyles[kind]
  return resources.map((resource, index) => ({
    ...style,
    id: `${kind}:${resource.id}`,
    address: resource.id,
    name: resource.name || resource.id,
    detail: kind === 'client'
      ? `Priority ${resource.priority} · ${resource.bandwidth_mbps} Mbps demand`
      : resource.capacity_mbps == null ? '' : `${resource.capacity_mbps} Mbps available`,
    status: resource.status,
    y: resources.length === 1 ? 0 : -0.92 + (1.84 * index) / (resources.length - 1),
    z: index % 2 ? 0.25 : -0.2,
  }))
}

function routePath(route) {
  return [
    `satellite:${route.satellite_id}`, `gateway:${route.gateway_id}`,
    `terminal:${route.terminal_id}`, `client:${route.client_id}`,
  ]
}

function eventLog(events) {
  const since = events.find((event) => typeof event.timestamp === 'number')?.timestamp ?? 0
  return events.map((event) => {
    const time = typeof event.timestamp === 'number'
      ? `+${(event.timestamp - since).toFixed(3)} s`
      : typeof event.elapsed_ms === 'number' ? `+${event.elapsed_ms.toFixed(1)} ms` : ''

    if (event.type === 'receiver_verdict') {
      return {
        time, tag: 'Receiver', text: `${label(event.outcome)} · ${event.receiver_id}`,
        tone: event.outcome === 'ACCEPTED' ? 'cyan' : 'amber',
      }
    }
    if (event.type === 'incident') {
      return { time, tag: 'Incident', text: label(event.incident?.kind), tone: 'red' }
    }
    return {
      time, tag: 'Hop', text: `${event.component_id} · ${event.frame_size} B`, tone: 'muted',
    }
  })
}

export function demoScene(result) {
  const { topology, plan, incident, report, events } = result
  const routes = new Map(topology.routes.map((route) => [route.id, route]))
  const links = new Map()
  for (const route of routes.values()) {
    const path = routePath(route)
    for (const [index, node] of path.slice(1).entries()) links.set(`${path[index]}\0${node}`, [path[index], node])
  }

  const affectedKind = { gateway_quarantined: 'gateway', satellite_loss: 'satellite' }[incident?.type]
  const affected = affectedKind ? {
    id: `${affectedKind}:${incident.target_id}`,
    status: affectedKind === 'gateway' ? 'Quarantined' : 'Unavailable',
  } : null
  const restoredClients = new Set(report.restorations
    .filter((row) => row.observed_restore_seconds != null).map((row) => row.client_id))
  const restoredRoutes = new Set(plan.allocations
    .filter((allocation) => restoredClients.has(allocation.client_id)).map((allocation) => allocation.route_id))
  const delivery = events.findLast((event) =>
    event.type === 'receiver_verdict' && event.outcome === 'ACCEPTED' &&
    restoredRoutes.has(event.route_id) && event.context?.incident_epoch > 0)

  return {
    nodes: [
      ...positionGroup(topology.satellites, 'satellite'), ...positionGroup(topology.gateways, 'gateway'),
      ...positionGroup(topology.terminals, 'terminal'), ...positionGroup(topology.clients, 'client'),
    ],
    links: [...links.values()],
    path: delivery && routes.has(delivery.route_id) ? routePath(routes.get(delivery.route_id)) : [],
    affected,
    log: eventLog(events),
  }
}
