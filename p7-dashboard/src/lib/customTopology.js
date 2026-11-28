export const POLICIES = {
  'qkd-preferred': { label: 'Emulated QKD, then PQC', sources: ['qkd_emulated', 'pqc'] },
  'pqc-only': { label: 'PQC only', sources: ['pqc'] },
  'qkd-only': { label: 'Emulated QKD only', sources: ['qkd_emulated'] },
}

export const MODES = {
  plaintext: 'Plaintext',
  pqc: 'AES-256-GCM with PQC',
  qkd_emulated: 'AES-256-GCM with emulated QKD',
  unknown: 'Unspecified / standby',
}

export function createDraft() {
  return {
    satellites: [{ id: 'sat-1', name: 'Relay 1', capacity: '40' }],
    gateways: [{ id: 'gw-1', name: 'Ground gateway 1', capacity: '40', qkd: true, site: '' }],
    terminals: [{ id: 'term-1', name: 'Ground terminal 1' }],
    clients: [{ id: 'client-1', service: 'Telemetry', bandwidth: '10', priority: '3', rto: '30', policy: 'qkd-preferred' }],
    routes: [{ id: 'route-1', satellite: 'sat-1', gateway: 'gw-1', terminal: 'term-1', client: 'client-1', capacity: '30', mode: 'plaintext' }],
    pqc: true,
  }
}

export function buildCustomTopology(draft, version) {
  if (['satellites', 'gateways', 'terminals', 'clients', 'routes'].some((name) => !draft[name].length)) {
    throw new Error('Add a satellite, gateway, terminal, client, and route to start a traffic test.')
  }
  if ([...draft.satellites, ...draft.gateways, ...draft.terminals].some((item) => !item.name.trim())) {
    throw new Error('Give each satellite, gateway, and terminal a name.')
  }
  const clients = new Map(draft.clients.map((client) => [client.id, client.service.trim()]))
  if ([...clients.values()].some((id) => !id) || new Set(clients.values()).size !== clients.size) {
    throw new Error('Give each client a unique service name.')
  }
  const baselineClients = new Set()
  for (const route of draft.routes) {
    if (!clients.has(route.client) || !draft.satellites.some((item) => item.id === route.satellite)
      || !draft.gateways.some((item) => item.id === route.gateway) || !draft.terminals.some((item) => item.id === route.terminal)) {
      throw new Error(`Complete the infrastructure selections for ${route.id}.`)
    }
    if (route.mode !== 'unknown' && baselineClients.has(route.client)) {
      throw new Error(`Choose one initial traffic route for ${clients.get(route.client)}. Set its backup routes to Unspecified / standby.`)
    }
    if (route.mode !== 'unknown') baselineClients.add(route.client)
  }

  const available = 'available'
  const sites = (gateway) => gateway.site.trim() ? [gateway.site.trim()] : []
  const resource = ({ id, name }) => ({ id, name: name.trim(), status: available })
  const policies = Object.fromEntries(Object.entries(POLICIES).map(([id, { sources }]) => [id, {
    id, encryption_required: true, authentication_required: true, allowed_key_sources: sources,
  }]))
  return {
    topology_version: version,
    satellites: draft.satellites.map((item) => ({ ...resource(item), capacity_mbps: Number(item.capacity) })),
    gateways: draft.gateways.map((item) => ({ ...resource(item), capacity_mbps: Number(item.capacity), failure_domains: sites(item) })),
    terminals: draft.terminals.map(resource),
    clients: draft.clients.map((item) => ({
      id: clients.get(item.id), priority: Number(item.priority), bandwidth_mbps: Number(item.bandwidth),
      rto_seconds: Number(item.rto), security_policy: policies[item.policy],
    })),
    routes: draft.routes.map((route) => {
      const protectedTraffic = route.mode === 'pqc' || route.mode === 'qkd_emulated'
      return {
        id: route.id, satellite_id: route.satellite, gateway_id: route.gateway,
        terminal_id: route.terminal, client_id: clients.get(route.client), capacity_mbps: Number(route.capacity),
        status: available, encryption: protectedTraffic ? 'aes_256_gcm' : route.mode,
        key_source: protectedTraffic ? route.mode : null,
      }
    }),
    failure_domains: [...new Set(draft.gateways.flatMap(sites))].map((id) => ({ id, status: available })),
    key_providers: [
      ...draft.gateways.filter((item) => item.qkd).map((item) => ({ id: `qkd:${item.id}`, source: 'qkd_emulated' })),
      ...(draft.pqc ? [{ id: 'pqc:lab', source: 'pqc' }] : []),
    ],
    security_policies: [...new Set(draft.clients.map((item) => item.policy))].map((id) => policies[id]),
  }
}
