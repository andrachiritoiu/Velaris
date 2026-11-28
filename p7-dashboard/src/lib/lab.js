import { api } from './api.js'
import { buildScene, routePath } from './topologyLayout.js'

const labels = {
  aes_256_gcm: 'AES-256-GCM',
  pqc: 'PQC',
  qkd_emulated: 'Emulated QKD',
  session_mismatch: 'Session mismatch',
  unavailable: 'Unavailable',
  encrypted_probe_unavailable: 'Encrypted probe could not be established',
  synthetic_traffic_unconfirmed: 'Probe evidence was inconclusive',
}

export function label(value) {
  if (typeof value !== 'string' || !value) return 'Unknown'
  const key = value.toLowerCase()
  return labels[key] || key.replaceAll('_', ' ').replace(/^./, (first) => first.toUpperCase())
}

export async function requestLabDemo(signal, incidentType) {
  const result = await api.labDemo(incidentType, signal)
  if (!result?.run?.run_id || !result.topology || !result.plan || !result.report ||
      !Array.isArray(result.results) || !Array.isArray(result.events) || !Array.isArray(result.findings)) {
    throw new Error('The lab backend returned an incomplete result.')
  }
  return result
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
  const restoredClients = new Set(report.restorations
    .filter((row) => row.observed_restore_seconds != null).map((row) => row.client_id))
  const restoredRoutes = new Set(plan.allocations
    .filter((allocation) => restoredClients.has(allocation.client_id)).map((allocation) => allocation.route_id))
  const delivery = events.findLast((event) =>
    event.type === 'receiver_verdict' && event.outcome === 'ACCEPTED' &&
    restoredRoutes.has(event.route_id) && event.context?.incident_epoch > 0)

  return {
    ...buildScene(topology, incident),
    path: delivery && routes.has(delivery.route_id) ? routePath(routes.get(delivery.route_id)) : [],
    log: eventLog(events),
  }
}
