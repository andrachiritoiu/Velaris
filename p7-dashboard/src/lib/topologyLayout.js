// Project the P1 topology into the satellite-to-client path drawn by P6.
const ISOLATING = new Set(['quarantined', 'unavailable'])
const groups = {
  satellite: { type: 'satellite', role: 'Satellite', color: '#4fe3c7', x: -1.55 },
  gateway: { type: 'ground', role: 'Ground gateway', color: '#6ea8ff', x: -0.55 },
  terminal: { type: 'ground', role: 'Terminal', color: '#a3adfa', x: 0.38 },
  client: { type: 'service', role: 'Mission service', color: '#ffb15c', x: 1.35 },
}

function column(items, kind, affected) {
  const style = groups[kind]
  return items.map((item, index) => {
    const id = `${kind}:${item.id}`
    const t = items.length === 1 ? 0.5 : index / (items.length - 1)
    return {
      ...style, id, kind, address: item.id, name: item.name || item.id, status: item.status,
      isolated: affected?.id === id || ISOLATING.has(item.status),
      detail: kind === 'client'
        ? `Priority ${item.priority} · ${item.bandwidth_mbps} Mbps · ${(item.security_policy?.allowed_key_sources || []).map(keyLabel).join('/')}`
        : item.capacity_mbps == null ? '' : `${item.capacity_mbps} Mbps capacity`,
      x: style.x + Math.sin(t * Math.PI) * 0.12,
      y: -0.95 + t * 1.9,
      z: Math.sin(t * Math.PI * 2 + style.x) * 0.4,
    }
  })
}

export function routePath(route) {
  return [
    `satellite:${route.satellite_id}`, `gateway:${route.gateway_id}`,
    `terminal:${route.terminal_id}`, `client:${route.client_id}`,
  ]
}

export function buildScene(topology, incident) {
  const kind = { gateway_quarantined: 'gateway', satellite_loss: 'satellite' }[incident?.type]
  const affected = kind ? {
    id: `${kind}:${incident.target_id}`,
    status: kind === 'gateway' ? 'Quarantined' : 'Unavailable',
  } : null
  const clients = [...topology.clients].sort((a, b) => b.priority - a.priority || a.id.localeCompare(b.id))
  const nodes = [
    ...column(topology.satellites, 'satellite', affected), ...column(topology.gateways, 'gateway', affected),
    ...column(topology.terminals, 'terminal', affected), ...column(clients, 'client', affected),
  ]
  const links = new Map()
  for (const route of topology.routes) {
    const path = routePath(route)
    for (const [index, node] of path.slice(1).entries()) links.set(`${path[index]}\0${node}`, [path[index], node])
  }
  return { nodes, links: [...links.values()], affected }
}

export function keyLabel(source) {
  return source === 'qkd_emulated' ? 'QKD' : source === 'pqc' ? 'PQC' : source
}
