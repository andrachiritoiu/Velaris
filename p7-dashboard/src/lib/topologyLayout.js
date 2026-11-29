// Project the P1 topology into the satellite-to-client path drawn by P6.
const ISOLATING = new Set(['quarantined', 'unavailable'])
const groups = {
  satellite: { type: 'satellite', role: 'Satellite', color: '#FFC85C', x: -1.55 },
  gateway: { type: 'ground', role: 'Ground gateway', color: '#A59CFF', x: -0.55 },
  terminal: { type: 'ground', role: 'Terminal', color: '#C9C3FF', x: 0.38 },
  client: { type: 'service', role: 'Mission service', color: '#FF9C6E', x: 1.35 },
}

function column(items, kind, affected, unavailableDomains) {
  const style = groups[kind]
  return items.map((item, index) => {
    const id = `${kind}:${item.id}`
    const t = items.length === 1 ? 0.5 : index / (items.length - 1)
    return {
      ...style, id, kind, address: item.id, name: item.name || item.id, status: item.status,
      isolated: affected?.id === id || ISOLATING.has(item.status) || Boolean(item.failure_domains?.some((ref) => unavailableDomains.has(ref))),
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

// Imported identifiers may contain separators. Keep a physical segment unique for any two endpoints.
export function segmentKey(from, to) {
  const escape = (id) => id.replaceAll('%', '%25').replaceAll('|', '%7C')
  return `${escape(from)}|${escape(to)}`
}

export function buildScene(topology, incident) {
  const kind = { gateway_quarantined: 'gateway', satellite_loss: 'satellite' }[incident?.type]
  const affected = kind ? {
    id: `${kind}:${incident.target_id}`,
    status: kind === 'gateway' ? 'Quarantined' : 'Unavailable',
  } : null
  const clients = [...topology.clients].sort((a, b) => b.priority - a.priority || a.id.localeCompare(b.id))
  const unavailableDomains = new Set((topology.failure_domains || []).filter((domain) => ISOLATING.has(domain.status)).map((domain) => domain.id))
  const nodes = [
    ...column(topology.satellites, 'satellite', affected, unavailableDomains), ...column(topology.gateways, 'gateway', affected, unavailableDomains),
    ...column(topology.terminals, 'terminal', affected, unavailableDomains), ...column(clients, 'client', affected, unavailableDomains),
  ]
  const links = new Map()
  for (const route of topology.routes) {
    const path = routePath(route)
    for (const [index, node] of path.slice(1).entries()) links.set(segmentKey(path[index], node), [path[index], node])
  }
  return { nodes, links: [...links.values()], affected }
}

export function keyLabel(source) {
  return source === 'qkd_emulated' ? 'QKD' : source === 'pqc' ? 'PQC' : source
}
