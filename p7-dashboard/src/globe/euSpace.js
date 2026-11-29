import * as THREE from 'three'
import { latLonToVector3 } from '../data/geoSites.js'

// Optional EU-space layers for the operations globe. Galileo sites are drawn
// where the API reports their declared coordinates; the Copernicus footprint is
// the real STAC geometry. Neither layer invents imagery or a position.
const SITE_RADIUS = 1.035
const FOOTPRINT_RADIUS = 1.032
const GALILEO_COLORS = {
  VERIFIED: '#73D8A6',
  DEGRADED: '#F3BC68',
  UNKNOWN: '#FA817D',
}
const COPERNICUS_COLOR = '#83BCFF'

function disposeObjects(group) {
  for (const object of [...group.children]) {
    group.remove(object)
    object.geometry?.dispose()
    object.material?.dispose()
  }
}

function geometryRings(footprint) {
  if (!footprint || !Array.isArray(footprint.coordinates)) return []
  if (footprint.type === 'Polygon') return footprint.coordinates.filter(Array.isArray)
  if (footprint.type === 'MultiPolygon') {
    return footprint.coordinates.flatMap((polygon) => (
      Array.isArray(polygon) && Array.isArray(polygon[0]) ? [polygon[0]] : []
    ))
  }
  return []
}

function footprintPoints(ring) {
  const valid = (ring || []).filter((pair) => (
    Array.isArray(pair) && pair.length >= 2 && Number.isFinite(pair[0]) && Number.isFinite(pair[1])
  ))
  if (valid.length < 3) return []
  const points = []
  const closed = [...valid, valid[0]]
  const steps = 12
  for (let index = 0; index < closed.length - 1; index += 1) {
    const [lon1, lat1] = closed[index]
    const [lon2, lat2] = closed[index + 1]
    let delta = lon2 - lon1
    if (delta > 180) delta -= 360
    if (delta < -180) delta += 360
    for (let step = 0; step < steps; step += 1) {
      const t = step / steps
      points.push(latLonToVector3(lat1 + (lat2 - lat1) * t, lon1 + delta * t, FOOTPRINT_RADIUS, new THREE.Vector3()))
    }
  }
  points.push(points[0].clone())
  return points
}

function makeRing(color, inner, outer) {
  const geometry = new THREE.RingGeometry(inner, outer, 28)
  const material = new THREE.MeshBasicMaterial({
    color, transparent: true, opacity: 0.94, side: THREE.DoubleSide, depthWrite: false,
  })
  const ring = new THREE.Mesh(geometry, material)
  ring.renderOrder = 4
  return ring
}

function placeOnGlobe(object, lat, lon, radius) {
  object.position.copy(latLonToVector3(lat, lon, radius, new THREE.Vector3()))
  object.lookAt(0, 0, 0)
  return object
}

export function createEuSpaceOverlay(scene) {
  const root = new THREE.Group()
  const galileo = new THREE.Group()
  const copernicus = new THREE.Group()
  root.add(galileo, copernicus)
  scene.add(root)

  function update(overlays) {
    disposeObjects(galileo)
    disposeObjects(copernicus)
    if (Array.isArray(overlays?.galileo)) {
      for (const site of overlays.galileo) {
        if (!Number.isFinite(site.lat) || !Number.isFinite(site.lon)) continue
        const ring = makeRing(GALILEO_COLORS[site.status] || GALILEO_COLORS.UNKNOWN, 0.034, 0.054)
        placeOnGlobe(ring, site.lat, site.lon, SITE_RADIUS)
        galileo.add(ring)
      }
    }
    if (overlays?.copernicus?.footprint) {
      for (const ring of geometryRings(overlays.copernicus.footprint)) {
        const points = footprintPoints(ring)
        if (points.length < 4) continue
        const geometry = new THREE.BufferGeometry().setFromPoints(points)
        const material = new THREE.LineBasicMaterial({
          color: COPERNICUS_COLOR, transparent: true, opacity: 0.92, depthWrite: false,
        })
        const line = new THREE.Line(geometry, material)
        line.renderOrder = 4
        copernicus.add(line)
      }
      const bbox = overlays.copernicus.bbox
      if (Array.isArray(bbox) && bbox.length >= 4) {
        const lat = (bbox[1] + bbox[3]) / 2
        const lon = (bbox[0] + bbox[2]) / 2
        if (Number.isFinite(lat) && Number.isFinite(lon)) {
          copernicus.add(placeOnGlobe(makeRing(COPERNICUS_COLOR, 0.028, 0.042), lat, lon, SITE_RADIUS))
        }
      }
    }
  }

  function setVisible(showGalileo = true, showCopernicus = true) {
    galileo.visible = Boolean(showGalileo)
    copernicus.visible = Boolean(showCopernicus)
  }

  function dispose() {
    disposeObjects(galileo)
    disposeObjects(copernicus)
    root.removeFromParent()
  }

  return { update, setVisible, dispose }
}
