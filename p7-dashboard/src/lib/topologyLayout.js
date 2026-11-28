// Turns a P1 Topology (GET /api/topology) into the nodes/links the 3D map draws.
// Layout follows the physical path: ground gateway -> satellite -> client.

const COLORS = { satellite: '#4fe3c7', ground: '#6ea8ff', service: '#ffb15c' }
const ISOLATING = new Set(['quarantined', 'unavailable'])

// Spread n items vertically in [-0.95, 0.95], with a gentle depth wave so the scene reads as 3D.
function column(items, x, zAmp, phase) {
  const n = items.length
  return items.map((item, i) => {
    const t = n === 1 ? 0.5 : i / (n - 1)
    return { item, x: x + Math.sin(t * Math.PI) * 0.12, y: -0.95 + t * 1.9, z: Math.sin(t * Math.PI * 2 + phase) * zAmp }
  })
}

export function buildScene(topology, incidents = []) {
  if (!topology) return { nodes: [], links: [] }
  const hit = new Set(incidents.map((incident) => incident.target_id))
  const isolated = (resource) => hit.has(resource.id) || ISOLATING.has(resource.status)

  const nodes = []
  column(topology.gateways, -1.35, 0.35, 0).forEach(({ item, x, y, z }) => nodes.push({
    id: item.id, name: item.id, role: item.name, type: 'ground', kind: 'Gateway',
    detail: `${item.capacity_mbps} Mbps · ${item.failure_domains.length} failure domains`,
    address: `GND://${item.id}`, color: COLORS.ground, status: item.status, isolated: isolated(item), x, y, z,
  }))
  column(topology.satellites, -0.1, 0.5, 1.2).forEach(({ item, x, y, z }) => nodes.push({
    id: item.id, name: item.id, role: item.name, type: 'satellite', kind: 'Satellite',
    detail: `${item.capacity_mbps} Mbps capacity`,
    address: `ORB://${item.id}`, color: COLORS.satellite, status: item.status, isolated: isolated(item), x, y: y * 0.8, z,
  }))
  const clients = [...topology.clients].sort((a, b) => b.priority - a.priority || a.id.localeCompare(b.id))
  column(clients, 1.3, 0.4, 2.4).forEach(({ item, x, y, z }) => nodes.push({
    id: item.id, name: item.id, role: 'Client service', type: 'service', kind: 'Client',
    detail: `Priority ${item.priority} · ${item.bandwidth_mbps} Mbps · ${item.security_policy.allowed_key_sources.map(keyLabel).join('/')}`,
    address: `SVC://${item.id}`, color: COLORS.service, status: 'available', isolated: false, x, y, z,
    priority: item.priority,
  }))

  const seen = new Set()
  const links = []
  const add = (a, b) => {
    const key = `${a}|${b}`
    if (seen.has(key)) return
    seen.add(key)
    links.push([a, b])
  }
  topology.routes.forEach((route) => {
    add(route.gateway_id, route.satellite_id)
    add(route.satellite_id, route.client_id)
  })

  return { nodes, links }
}

export function keyLabel(source) {
  return source === 'qkd_emulated' ? 'QKD' : source === 'pqc' ? 'PQC' : source
}

// Route used for the packet animation: the highest-priority client's first route that avoids isolated nodes.
export function pickPayloadPath(topology, nodes) {
  if (!topology) return []
  const down = new Set(nodes.filter((node) => node.isolated).map((node) => node.id))
  const priority = new Map(topology.clients.map((client) => [client.id, client.priority]))
  const candidates = topology.routes
    .filter((route) => !down.has(route.gateway_id) && !down.has(route.satellite_id))
    .sort((a, b) => (priority.get(b.client_id) || 0) - (priority.get(a.client_id) || 0) || a.id.localeCompare(b.id))
  const route = candidates[0]
  return route ? [route.gateway_id, route.satellite_id, route.client_id] : []
}
