// Geographic data for the 3D globe.
//
// The P1 backend topology has NO coordinates, so the globe places each ground
// node at a REAL European ground-station / teleport site (coordinates below are
// the real, publicly known locations of those sites). This is a display mapping
// from an abstract topology node to a real site — it is a presentation choice,
// not a claim that a given backend node physically lives there, and nothing
// here is live telemetry. Major world cities are drawn only as faint
// geographic reference points.

// Real European ground stations / teleports (approximate real lat/lon, degrees).
export const GROUND_STATIONS = [
  { name: 'Betzdorf', country: 'LU', lat: 49.6847, lon: 6.3501 },
  { name: 'Redu', country: 'BE', lat: 50.0017, lon: 5.1456 },
  { name: 'Darmstadt', country: 'DE', lat: 49.8706, lon: 8.6225 },
  { name: 'Weilheim', country: 'DE', lat: 47.8808, lon: 11.0808 },
  { name: 'Cebreros', country: 'ES', lat: 40.4527, lon: -4.3676 },
  { name: 'Villafranca', country: 'ES', lat: 40.4436, lon: -3.9527 },
  { name: 'Maspalomas', country: 'ES', lat: 27.7639, lon: -15.6336 },
  { name: 'Fucino', country: 'IT', lat: 41.9795, lon: 13.6003 },
  { name: 'Kiruna', country: 'SE', lat: 67.8558, lon: 21.0905 },
  { name: 'Svalbard', country: 'NO', lat: 78.2297, lon: 15.3977 },
  { name: 'Aussaguel', country: 'FR', lat: 43.4294, lon: 1.4983 },
  { name: 'Santa Maria', country: 'PT', lat: 36.9735, lon: -25.1356 },
]

// Capitals + select major cities (incl. New York) — faint geographic reference only.
export const CITIES = [
  { name: 'London', lat: 51.5074, lon: -0.1278 },
  { name: 'Paris', lat: 48.8566, lon: 2.3522 },
  { name: 'Berlin', lat: 52.52, lon: 13.405 },
  { name: 'Madrid', lat: 40.4168, lon: -3.7038 },
  { name: 'Rome', lat: 41.9028, lon: 12.4964 },
  { name: 'Warsaw', lat: 52.2297, lon: 21.0122 },
  { name: 'Stockholm', lat: 59.3293, lon: 18.0686 },
  { name: 'Vienna', lat: 48.2082, lon: 16.3738 },
  { name: 'Athens', lat: 37.9838, lon: 23.7275 },
  { name: 'Bucharest', lat: 44.4268, lon: 26.1025 },
  { name: 'Lisbon', lat: 38.7223, lon: -9.1393 },
  { name: 'Helsinki', lat: 60.1699, lon: 24.9384 },
  { name: 'New York', lat: 40.7128, lon: -74.006 },
  { name: 'Washington', lat: 38.9072, lon: -77.0369 },
]

function hashId(id) {
  let h = 0
  const s = String(id)
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) | 0
  return Math.abs(h)
}

// If text mentions a station's name or country, prefer that station; else -1.
function stationIndexByText(text) {
  if (!text) return -1
  const t = String(text).toLowerCase()
  for (let i = 0; i < GROUND_STATIONS.length; i += 1) {
    if (t.includes(GROUND_STATIONS[i].name.toLowerCase())) return i
  }
  return -1
}

// Assign each ground/service node a DISTINCT ground station (so markers and
// labels never stack on one coordinate). Prefer a station named in the node's
// own data, else a deterministic hash; probe forward for the next free slot.
export function assignStations(nodes) {
  const used = new Set()
  const out = new Map()
  const take = (pref) => {
    for (let k = 0; k < GROUND_STATIONS.length; k += 1) {
      const idx = (pref + k) % GROUND_STATIONS.length
      if (!used.has(idx)) {
        used.add(idx)
        return idx
      }
    }
    return pref % GROUND_STATIONS.length
  }
  const sorted = [...nodes].sort((a, b) => String(a.id).localeCompare(String(b.id)))
  sorted.forEach((n) => {
    let pref = stationIndexByText(`${n.detail || ''} ${n.role || ''} ${n.name || ''}`)
    if (pref < 0) pref = hashId(n.id) % GROUND_STATIONS.length
    const station = GROUND_STATIONS[take(pref)]
    out.set(n.id, { lat: station.lat, lon: station.lon, station })
  })
  return out
}

// Equirectangular lat/lon -> point on a sphere of `radius`. Writes into `target`
// (a preallocated THREE.Vector3) to avoid per-call allocation. lon = 0 is the
// prime meridian; +lat is north; latitude clamped to [-90, 90].
export function latLonToVector3(lat, lon, radius, target) {
  const clampedLat = Math.max(-90, Math.min(90, lat))
  const phi = (90 - clampedLat) * (Math.PI / 180)
  const theta = (lon + 180) * (Math.PI / 180)
  target.set(
    -radius * Math.sin(phi) * Math.cos(theta),
    radius * Math.cos(phi),
    radius * Math.sin(phi) * Math.sin(theta),
  )
  return target
}
