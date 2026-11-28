// Display-only coordinates for the 3D globe.
//
// The P1 backend topology has NO geographic coordinates for gateways, clients
// or satellites. For the demo globe we pin each ground node to a real capital
// city (per the project decision) so the scene reads as a world map. These are
// a presentation mapping — they are NOT the real geographic location of the
// hardware, and nothing here is live telemetry.

// Real capital-city coordinates (WGS84 lat/lon, degrees).
export const CAPITALS = [
  { name: 'Luxembourg', lat: 49.6117, lon: 6.1319 },
  { name: 'Berlin', lat: 52.52, lon: 13.405 },
  { name: 'Paris', lat: 48.8566, lon: 2.3522 },
  { name: 'Madrid', lat: 40.4168, lon: -3.7038 },
  { name: 'Rome', lat: 41.9028, lon: 12.4964 },
  { name: 'Bucharest', lat: 44.4268, lon: 26.1025 },
  { name: 'Warsaw', lat: 52.2297, lon: 21.0122 },
  { name: 'Stockholm', lat: 59.3293, lon: 18.0686 },
  { name: 'Vienna', lat: 48.2082, lon: 16.3738 },
  { name: 'Lisbon', lat: 38.7223, lon: -9.1393 },
  { name: 'Amsterdam', lat: 52.3676, lon: 4.9041 },
  { name: 'Athens', lat: 37.9838, lon: 23.7275 },
  { name: 'Dublin', lat: 53.3498, lon: -6.2603 },
  { name: 'Helsinki', lat: 60.1699, lon: 24.9384 },
  { name: 'Prague', lat: 50.0755, lon: 14.4378 },
  { name: 'Oslo', lat: 59.9139, lon: 10.7522 },
]

// Stable hash so a given node id always maps to the same capital.
function hashId(id) {
  let h = 0
  const s = String(id)
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) | 0
  return Math.abs(h)
}

// Deterministic capital for a ground node id. `offset` lets clients and
// gateways spread across different capitals instead of colliding.
export function siteFor(id, offset = 0) {
  return CAPITALS[(hashId(id) + offset) % CAPITALS.length]
}

// Equirectangular lat/lon -> point on a sphere of `radius`. Writes into `target`
// (a preallocated THREE.Vector3) to avoid per-call allocation. lon = 0 is the
// prime meridian; +lat is north.
export function latLonToVector3(lat, lon, radius, target) {
  const phi = (90 - lat) * (Math.PI / 180)
  const theta = (lon + 180) * (Math.PI / 180)
  target.set(
    -radius * Math.sin(phi) * Math.cos(theta),
    radius * Math.cos(phi),
    radius * Math.sin(phi) * Math.sin(theta),
  )
  return target
}
