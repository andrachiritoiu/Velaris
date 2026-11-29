import * as THREE from 'three'
import { Line2 } from 'three/addons/lines/Line2.js'
import { LineGeometry } from 'three/addons/lines/LineGeometry.js'
import { LineMaterial } from 'three/addons/lines/LineMaterial.js'
import { assignStations, latLonToVector3 } from '../data/geoSites.js'
import { segmentKey } from '../lib/topologyLayout.js'
import { infrastructureKind } from './models.js'

const ORBIT_RADIUS = 1.43
const STEP_COUNT = 26
const xAxis = new THREE.Vector3(1, 0, 0)
const north = new THREE.Vector3(0, 1, 0)

export function layOutNetwork(nodes, links, modelSlots = false) {
  const grounds = nodes.filter((node) => infrastructureKind(node) !== 'satellite')
  const satellites = nodes.filter((node) => infrastructureKind(node) === 'satellite')
    .sort((a, b) => String(a.id).localeCompare(String(b.id)))
  const knownSlots = satellites.filter((node) => node.modelPosition?.orbit === 'GEO')
    .sort((a, b) => a.modelPosition.lon - b.modelPosition.lon)
  const slotRanks = new Map(knownSlots.map((node, index) => [node.id, index - (knownSlots.length - 1) / 2]))
  const stations = assignStations(grounds)
  const occupied = new Map()
  const records = new Map()
  const neighbors = new Map()
  for (const [a, b] of links) {
    if (!neighbors.has(a)) neighbors.set(a, [])
    if (!neighbors.has(b)) neighbors.set(b, [])
    neighbors.get(a).push(b)
    neighbors.get(b).push(a)
  }
  for (const node of grounds) {
    const kind = infrastructureKind(node)
    if (node.modelPosition) {
      const { lat, lon } = node.modelPosition
      records.set(node.id, { node, kind, position: latLonToVector3(lat, lon, 1.024, new THREE.Vector3()) })
      continue
    }
    const station = stations.get(node.id)
    const count = occupied.get(station.station.name) || 0
    occupied.set(station.station.name, count + 1)
    const offset = Math.sqrt(count) * 3.7
    const angle = count * 2.39996
    const lat = station.lat + Math.cos(angle) * offset
    const lon = station.lon + Math.sin(angle) * offset * 1.45
    records.set(node.id, {
      node, kind, position: latLonToVector3(lat, lon, 1.024, new THREE.Vector3()),
    })
  }

  satellites.forEach((node, index) => {
    const places = (neighbors.get(node.id) || []).map((id) => records.get(id)?.node.modelPosition || stations.get(id)).filter(Boolean)
    const origin = places.length ? places.reduce((sum, place) => sum + place.lon, 0) / places.length : 12
    const side = index % 2 === 0 ? -1 : 1
    const tier = Math.floor(index / 2)
    const distance = 45 + (tier % 2) * 48 + Math.floor(tier / 2) * 18
    const rank = slotRanks.get(node.id)
    const slot = node.modelPosition
    const exactGeo = modelSlots && rank !== undefined
    const lat = exactGeo ? slot.lat : rank !== undefined ? 68 - Math.abs(rank) * 12 : 50 + (index % 3) * 5 - Math.min(tier, 7) * 3
    const lon = exactGeo ? slot.lon : rank !== undefined ? slot.lon + rank * 43 : origin + distance * side
    const radius = ORBIT_RADIUS + (exactGeo ? 0 : Math.min(tier, 4) * 0.022)
    const tilt = exactGeo ? 0.09 : Math.sign(rank ?? side) * (0.18 + (tier % 3) * 0.13)
    const position = latLonToVector3(lat, lon, radius, new THREE.Vector3())
    records.set(node.id, { node, kind: 'satellite', position, tilt, exactGeo })
  })

  return records
}

export function drawOrbits(records, material) {
  const orbits = new THREE.Group()
  const planes = []
  for (const record of records.values()) {
    if (record.kind !== 'satellite') continue
    const axis = record.position.clone().normalize()
    const tangent = new THREE.Vector3().crossVectors(north, axis).normalize()
    if (tangent.lengthSq() < 0.001) tangent.copy(xAxis)
    if (!record.exactGeo) tangent.applyAxisAngle(axis, record.tilt * 2.1)
    const radius = record.position.length()
    const normal = new THREE.Vector3().crossVectors(axis, tangent).normalize()
    if (planes.some((plane) => Math.abs(plane.radius - radius) < 0.015 && Math.abs(plane.normal.dot(normal)) > 0.998)) continue
    planes.push({ radius, normal })
    const points = Array.from({ length: 96 }, (_, index) => {
      const angle = index / 96 * Math.PI * 2
      return axis.clone().multiplyScalar(Math.cos(angle) * radius).addScaledVector(tangent, Math.sin(angle) * radius)
    })
    orbits.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(points), material))
  }
  return orbits
}

function linkCurve(a, b) {
  const chord = a.distanceTo(b)
  const height = THREE.MathUtils.clamp(chord * 0.35, 0.032, 0.16)
  const midpoint = a.clone().lerp(b, 0.5)
  if (midpoint.lengthSq() < 0.01) midpoint.crossVectors(a, north).normalize()
  midpoint.setLength(Math.max(midpoint.length() + height * 2, Math.min(a.length(), b.length()) + height * 2))
  return new THREE.QuadraticBezierCurve3(a, midpoint, b)
}

export function makeLinks(links, records, parent) {
  const edges = new Map()
  for (const [from, to] of links) {
    const a = records.get(from)
    const b = records.get(to)
    if (!a || !b || from === to) continue
    const key = segmentKey(from, to)
    if (edges.has(key)) continue
    const curve = linkCurve(a.position, b.position)
    const points = curve.getPoints(STEP_COUNT)
    const geometry = new LineGeometry().setPositions(points.flatMap((point) => point.toArray()))
    const material = new LineMaterial({
      color: '#586783', linewidth: 1, transparent: true, opacity: 0.7,
      depthWrite: false, dashSize: 0.035, gapSize: 0.023, alphaToCoverage: true,
    })
    const line = new Line2(geometry, material)
    line.computeLineDistances()
    line.renderOrder = 1
    parent.add(line)
    edges.set(key, { key, from, to, curve, points, line })
  }
  return edges
}

const stateStyles = {
  idle: '#708098',
  unassessed: '#708098',
  'not-assessed': '#708098',
  scanned: '#a1b6d3',
  selected: '#6baef6',
  running: '#72b4fa',
  assessing: '#72b4fa',
  remediating: '#72b4fa',
  validating: '#72b4fa',
  vulnerable: '#f47770',
  exposed: '#f47770',
  warning: '#deb06a',
  secured: '#6dd3a3',
  secure: '#6dd3a3',
  encrypted: '#83a2cd',
  planned: '#798fb3',
  degraded: '#cca060',
  unavailable: '#a76a71',
  down: '#a76a71',
  alternative: '#798fb3',
}

export function styleLinks(edges, records, path, { affectedId, selectedId, linkTones, selectedLink }, hoveredLink) {
  const pathKeys = new Set(path.slice(1).flatMap((id, index) => [segmentKey(path[index], id), segmentKey(id, path[index])]))
  const selected = edges.get(selectedLink)
  const related = new Set(selected ? [selected.from, selected.to] : [])
  const animated = []
  for (const edge of edges.values()) {
    const { key, from, to, line } = edge
    const tone = linkTones?.get(key) || linkTones?.get(segmentKey(to, from))
    const failed = [from, to].some((id) => id === affectedId || records.get(id)?.node.isolated)
    const state = tone?.state || (failed ? 'down' : 'idle')
    const unavailable = state === 'down' || state === 'unavailable'
    const focus = selectedLink === key
    const hover = hoveredLink === key
    const incidentToSelected = from === selectedId || to === selectedId
    const marked = tone?.related || incidentToSelected
    const active = tone?.active || pathKeys.has(key)
    const busy = tone?.active || /^(running|in.progress|assessing|remediating|validating|assessment.running|remediation.running)$/.test(state)
    const { material } = line
    const dashed = Boolean(tone?.dashed || unavailable || state === 'degraded' || state === 'alternative' || state === 'planned' || busy)
    if (material.dashed !== dashed) material.dashed = dashed
    const actualColor = tone?.color || stateStyles[state] || stateStyles.idle
    const neutral = state === 'idle' || state === 'unassessed'
    material.color.set(focus && neutral ? '#a5ccf8' : active && neutral ? '#9ec9fa' : actualColor)
    material.opacity = focus ? 1 : hover || active || marked || busy ? 0.96 : tone?.opacity ?? (state === 'idle' ? 0.58 : 0.78)
    material.linewidth = focus ? 2.6 : active || hover ? 2.3 : marked || busy ? 1.8 : 1.15
    line.renderOrder = focus ? 7 : active ? 4 : marked ? 3 : 1
    edge.priority = focus ? 3 : active ? 2 : marked ? 1 : 0
    edge.label = tone?.label
    if (busy) animated.push(material)
    if (tone?.related) {
      related.add(from)
      related.add(to)
    }
  }
  return { related, animated }
}

export function disposeLinks(edges) {
  for (const { line } of edges.values()) {
    line.removeFromParent()
    line.geometry.dispose()
    line.material.dispose()
  }
}
