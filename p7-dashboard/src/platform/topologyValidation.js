// Client-side validation for the infrastructure import workflow. The backend
// remains authoritative (Pydantic); this only gives fast, actionable feedback
// before a request and builds the preview shown to the operator.

const STATUS = new Set(['available', 'unavailable', 'quarantined', 'unknown'])
const ENCRYPTION = new Set(['plaintext', 'aes_256_gcm', 'unknown'])
const SECURITY = new Set(['UNVERIFIED', 'VERIFIED', 'FAILED'])
const KEY_SOURCE = new Set(['qkd_emulated', 'pqc'])
const LISTS = ['satellites', 'gateways', 'terminals', 'clients', 'routes', 'failure_domains', 'key_providers', 'security_policies']

const hasText = (value) => typeof value === 'string' && value.trim().length > 0
const isObject = (value) => value !== null && typeof value === 'object' && !Array.isArray(value)
const asNumber = (value) => typeof value === 'number' && Number.isFinite(value)
const asBool = (value) => typeof value === 'boolean'

function uniqueIds(list, name, errors) {
  const seen = new Set()
  list.forEach((item, index) => {
    if (!isObject(item)) {
      errors.push(`${name}[${index}] must be an object.`)
      return
    }
    if (!hasText(item.id)) errors.push(`${name}[${index}] needs a non-empty id.`)
    else if (seen.has(item.id)) errors.push(`${name} has a duplicate id "${item.id}".`)
    else seen.add(item.id)
  })
  return seen
}

function requiredString(item, field, label, errors) {
  if (!hasText(item[field])) errors.push(`${label} needs "${field}".`)
}

export function validateTopology(raw) {
  const errors = []
  const warnings = []
  if (!isObject(raw)) return { ok: false, errors: ['The file must contain a JSON object.'], warnings: [], topology: null }

  for (const name of LISTS) {
    if (!Array.isArray(raw[name])) errors.push(`"${name}" must be an array.`)
  }
  if (errors.length) return { ok: false, errors, warnings, topology: null }

  if (!hasText(raw.topology_version)) {
    warnings.push('No topology_version was supplied; a local version identifier will be generated.')
  }

  const ids = {}
  for (const name of LISTS) ids[name] = uniqueIds(raw[name], name, errors)

  const satelliteIds = ids.satellites
  const gatewayIds = ids.gateways
  const terminalIds = ids.terminals
  const clientIds = ids.clients
  const domainIds = ids.failure_domains
  const policyIds = ids.security_policies

  raw.satellites.forEach((item, index) => {
    const label = `satellites[${index}]`
    if (!isObject(item)) return
    requiredString(item, 'name', label, errors)
    if (!asNumber(item.capacity_mbps)) errors.push(`${label} needs a numeric "capacity_mbps".`)
    if (item.status != null && !STATUS.has(item.status)) errors.push(`${label} has an unsupported status "${item.status}".`)
    for (const domain of item.failure_domains || []) if (!domainIds.has(domain)) errors.push(`${label} references unknown failure domain "${domain}".`)
  })
  raw.gateways.forEach((item, index) => {
    const label = `gateways[${index}]`
    if (!isObject(item)) return
    requiredString(item, 'name', label, errors)
    if (!asNumber(item.capacity_mbps)) errors.push(`${label} needs a numeric "capacity_mbps".`)
    if (item.status != null && !STATUS.has(item.status)) errors.push(`${label} has an unsupported status "${item.status}".`)
    for (const domain of item.failure_domains || []) if (!domainIds.has(domain)) errors.push(`${label} references unknown failure domain "${domain}".`)
  })
  raw.terminals.forEach((item, index) => {
    const label = `terminals[${index}]`
    if (!isObject(item)) return
    requiredString(item, 'name', label, errors)
    if (item.status != null && !STATUS.has(item.status)) errors.push(`${label} has an unsupported status "${item.status}".`)
    for (const domain of item.failure_domains || []) if (!domainIds.has(domain)) errors.push(`${label} references unknown failure domain "${domain}".`)
  })
  raw.failure_domains.forEach((item, index) => {
    if (isObject(item) && item.status != null && !STATUS.has(item.status)) errors.push(`failure_domains[${index}] has an unsupported status "${item.status}".`)
  })
  raw.key_providers.forEach((item, index) => {
    const label = `key_providers[${index}]`
    if (!isObject(item)) return
    if (!KEY_SOURCE.has(item.source)) errors.push(`${label} has unsupported source "${item.source}" (expected qkd_emulated or pqc).`)
    if (item.status != null && !STATUS.has(item.status)) errors.push(`${label} has an unsupported status "${item.status}".`)
  })
  raw.security_policies.forEach((item, index) => {
    const label = `security_policies[${index}]`
    if (!isObject(item)) return
    if (!asBool(item.encryption_required)) errors.push(`${label} needs boolean "encryption_required".`)
    if (!asBool(item.authentication_required)) errors.push(`${label} needs boolean "authentication_required".`)
    if (!Array.isArray(item.allowed_key_sources) || !item.allowed_key_sources.length) errors.push(`${label} needs a non-empty "allowed_key_sources" array.`)
    for (const source of item.allowed_key_sources || []) if (!KEY_SOURCE.has(source)) errors.push(`${label} allows unknown key source "${source}".`)
  })
  raw.clients.forEach((item, index) => {
    const label = `clients[${index}]`
    if (!isObject(item)) return
    if (!Number.isInteger(item.priority)) errors.push(`${label} needs an integer "priority".`)
    if (!asNumber(item.bandwidth_mbps)) errors.push(`${label} needs a numeric "bandwidth_mbps".`)
    if (!asNumber(item.rto_seconds)) errors.push(`${label} needs a numeric "rto_seconds".`)
    const policy = item.security_policy
    if (!isObject(policy)) errors.push(`${label} needs a "security_policy" object.`)
    else {
      if (!hasText(policy.id)) errors.push(`${label}.security_policy needs an id.`)
      if (!asBool(policy.encryption_required)) errors.push(`${label}.security_policy needs boolean "encryption_required".`)
      if (!asBool(policy.authentication_required)) errors.push(`${label}.security_policy needs boolean "authentication_required".`)
      if (!Array.isArray(policy.allowed_key_sources) || !policy.allowed_key_sources.length) errors.push(`${label}.security_policy needs allowed key sources.`)
      if (policy.id && !policyIds.has(policy.id)) warnings.push(`${label} embeds security policy "${policy.id}" that is not listed in security_policies.`)
    }
  })

  const seenRoutes = new Set()
  raw.routes.forEach((item, index) => {
    const label = `routes[${index}]`
    if (!isObject(item)) return
    for (const [field, set] of [
      ['satellite_id', satelliteIds], ['gateway_id', gatewayIds], ['terminal_id', terminalIds], ['client_id', clientIds],
    ]) {
      requiredString(item, field, label, errors)
      if (hasText(item[field]) && !set.has(item[field])) errors.push(`${label} references unknown ${field} "${item[field]}".`)
    }
    if (!asNumber(item.capacity_mbps)) errors.push(`${label} needs a numeric "capacity_mbps".`)
    if (item.status != null && !STATUS.has(item.status)) errors.push(`${label} has an unsupported status "${item.status}".`)
    if (item.encryption != null && !ENCRYPTION.has(item.encryption)) errors.push(`${label} has unsupported encryption "${item.encryption}".`)
    if (item.security_status != null && !SECURITY.has(item.security_status)) errors.push(`${label} has unsupported security_status "${item.security_status}".`)
    if (item.key_source != null && !KEY_SOURCE.has(item.key_source)) errors.push(`${label} has unsupported key_source "${item.key_source}".`)
    for (const domain of item.failure_domains || []) if (!domainIds.has(domain)) errors.push(`${label} references unknown failure domain "${domain}".`)
    if (hasText(item.id)) {
      if (seenRoutes.has(item.id)) errors.push(`routes has a duplicate id "${item.id}".`)
      seenRoutes.add(item.id)
    }
    const tuple = `${item.satellite_id}|${item.gateway_id}|${item.terminal_id}|${item.client_id}`
    if (seenRoutes.has(tuple)) warnings.push(`${label} duplicates an existing endpoint tuple.`)
    seenRoutes.add(tuple)
  })

  for (const client of raw.clients) {
    if (isObject(client) && !raw.routes.some((route) => route?.client_id === client.id)) {
      warnings.push(`Client "${client.id}" has no route and cannot be protected.`)
    }
  }
  for (const route of raw.routes) {
    if (isObject(route) && route.status && route.status !== 'available') {
      warnings.push(`Route "${route.id}" is declared ${route.status}; assessment may report it unavailable.`)
    }
    if (isObject(route) && (route.encryption === 'plaintext' || route.encryption === 'unknown')) {
      // Expected for new infrastructure; the assessment verifies it.
    }
  }
  for (const provider of raw.key_providers) {
    if (isObject(provider) && provider.status === 'unknown') {
      warnings.push(`Key provider "${provider.id}" has unknown availability until the backend reports it.`)
    }
  }

  if (errors.length) return { ok: false, errors, warnings, topology: null }

  const version = hasText(raw.topology_version) ? raw.topology_version : `custom-${Date.now().toString(36)}`
  const topology = {
    ...raw,
    topology_version: version,
    satellites: raw.satellites.map((item) => ({ status: 'available', failure_domains: [], ...item })),
    gateways: raw.gateways.map((item) => ({ status: 'available', failure_domains: [], ...item })),
    terminals: raw.terminals.map((item) => ({ status: 'available', failure_domains: [], ...item })),
    routes: raw.routes.map((item) => ({
      status: 'available', security_status: 'UNVERIFIED', encryption: 'unknown', key_source: null, failure_domains: [], ...item,
    })),
    failure_domains: raw.failure_domains.map((item) => ({ status: 'available', ...item })),
    key_providers: raw.key_providers.map((item) => ({ status: 'unknown', ...item })),
  }

  return {
    ok: true,
    errors,
    warnings,
    topology,
    preview: {
      version,
      satellites: topology.satellites.length,
      gateways: topology.gateways.length,
      terminals: topology.terminals.length,
      clients: topology.clients.length,
      routes: topology.routes.length,
      failureDomains: topology.failure_domains.length,
      keyProviders: topology.key_providers.length,
      policies: topology.security_policies.length,
    },
  }
}

export function parseTopologyJson(text) {
  try {
    return { value: JSON.parse(text), error: null }
  } catch (problem) {
    return { value: null, error: `Invalid JSON: ${problem.message}` }
  }
}
