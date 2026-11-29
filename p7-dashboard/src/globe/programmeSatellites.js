import * as THREE from 'three'
import { latLonToVector3 } from '../data/geoSites.js'

// Representative programme satellites for the operations globe. These are
// illustrative assets, not live Copernicus or Galileo telemetry. The positions
// are chosen to be visible from the default camera and deliberately separated.
const DEFINITIONS = [
  {
    id: 'copernicus',
    name: 'Copernicus',
    subtitle: 'Earth Observation',
    badge: 'EO Data',
    accent: '#8FC7FF',
    orbitRadius: 1.56,
    lat: -16,
    lon: -44,
  },
  {
    id: 'galileo',
    name: 'Galileo',
    subtitle: 'Positioning, Navigation & Timing',
    badge: 'PNT',
    accent: '#F3C46B',
    orbitRadius: 1.72,
    lat: 12,
    lon: 68,
  },
]

const UP = new THREE.Vector3(0, 1, 0)
const BASE_SCALE = 0.082

export const PROGRAMME_SATELLITES = DEFINITIONS.map((definition) => ({
  ...definition,
  position: latLonToVector3(definition.lat, definition.lon, definition.orbitRadius, new THREE.Vector3()),
}))

function materials() {
  const make = (color, roughness = 0.44, metalness = 0.34) => new THREE.MeshStandardMaterial({
    color, roughness, metalness,
  })
  return {
    body: make('#c9d5e2'),
    trim: make('#eef3f7', 0.38, 0.42),
    frame: make('#526980', 0.55, 0.28),
    panel: make('#1a3b61', 0.68, 0.25),
    cells: make('#46789e', 0.6, 0.3),
    gold: make('#c6a45c', 0.5, 0.38),
    antenna: make('#d9e8f1', 0.35, 0.3),
    copernicus: make('#8FC7FF', 0.45, 0.28),
    galileo: make('#F3C46B', 0.45, 0.28),
  }
}

function addBox(group, material, x, y, z, w, h, d, rotation) {
  const geometry = new THREE.BoxGeometry(w, h, d)
  const mesh = new THREE.Mesh(geometry, material)
  mesh.position.set(x, y, z)
  if (rotation) mesh.rotation.set(...rotation)
  group.add(mesh)
  return mesh
}

function addPanelWing(group, side, width, height, palette) {
  addBox(group, palette.frame, side * (0.55 + width / 2), 0, 0, width, height, 0.07)
  addBox(group, palette.panel, side * (0.55 + width / 2), 0, 0.045, width - 0.04, height - 0.05, 0.035)
  addBox(group, palette.panel, side * (0.55 + width / 2), 0, -0.045, width - 0.04, height - 0.05, 0.035)
  const columns = Math.max(2, Math.round(width / 0.34))
  for (let column = 0; column < columns; column += 1) {
    for (const row of [-1, 1]) {
      for (const face of [-1, 1]) {
        addBox(
          group, palette.cells,
          side * (0.55 + 0.17 + column * ((width - 0.34) / Math.max(1, columns - 1))),
          row * height * 0.22, face * 0.066,
          (width - 0.3) / columns - 0.03, height * 0.34, 0.012,
        )
      }
    }
  }
}

function copernicusModel(palette) {
  const group = new THREE.Group()
  addBox(group, palette.body, 0, 0, 0, 0.96, 0.68, 0.74)
  addBox(group, palette.trim, 0, 0.38, 0, 1.04, 0.09, 0.82)
  addBox(group, palette.trim, 0, -0.38, 0, 1.04, 0.09, 0.82)
  addBox(group, palette.copernicus, 0, 0.08, 0.385, 0.62, 0.12, 0.025)
  addBox(group, palette.gold, 0, -0.1, 0.38, 0.55, 0.24, 0.03)

  const sensor = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.26, 0.18, 20), palette.gold)
  sensor.rotation.x = Math.PI / 2
  sensor.position.set(0, 0.02, 0.45)
  group.add(sensor)
  const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.035, 20), palette.antenna)
  lens.rotation.x = Math.PI / 2
  lens.position.set(0, 0.02, 0.555)
  group.add(lens)

  addBox(group, palette.trim, 0.32, 0.52, 0.12, 0.05, 0.26, 0.05)
  const dish = new THREE.Mesh(
    new THREE.LatheGeometry([
      new THREE.Vector2(0, 0), new THREE.Vector2(0.1, 0.02), new THREE.Vector2(0.22, 0.08),
    ], 18),
    palette.antenna,
  )
  dish.rotation.x = Math.PI / 2
  dish.position.set(0.32, 0.68, 0.15)
  group.add(dish)

  for (const side of [-1, 1]) {
    addBox(group, palette.frame, side * 0.62, 0, 0, 0.22, 0.11, 0.11)
    addPanelWing(group, side, 1.76, 0.82, palette)
  }
  return group
}

function galileoModel(palette) {
  const group = new THREE.Group()
  addBox(group, palette.body, 0, 0, 0, 0.78, 0.86, 0.8)
  addBox(group, palette.trim, 0, 0.47, 0, 0.88, 0.1, 0.88)
  addBox(group, palette.trim, 0, -0.47, 0, 0.88, 0.1, 0.88)
  addBox(group, palette.galileo, 0, 0.12, 0.41, 0.5, 0.1, 0.025)
  addBox(group, palette.antenna, 0, -0.16, 0.4, 0.42, 0.28, 0.03)

  for (const x of [-0.2, 0, 0.2]) {
    const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.045, 0.36, 10), palette.antenna)
    mast.rotation.x = Math.PI / 2
    mast.position.set(x, 0.23, 0.48)
    group.add(mast)
    const antenna = new THREE.Mesh(
      new THREE.LatheGeometry([
        new THREE.Vector2(0, 0), new THREE.Vector2(0.055, 0.01), new THREE.Vector2(0.12, 0.04),
      ], 14),
      palette.antenna,
    )
    antenna.rotation.x = Math.PI / 2
    antenna.position.set(x, 0.23, 0.64)
    group.add(antenna)
  }

  addBox(group, palette.frame, 0, -0.57, 0, 0.22, 0.22, 0.22)
  for (const side of [-1, 1]) {
    addBox(group, palette.frame, side * 0.56, 0, 0, 0.2, 0.1, 0.1)
    addPanelWing(group, side, 1.22, 0.72, palette)
  }
  return group
}

function orbitPoints(definition) {
  const position = latLonToVector3(definition.lat, definition.lon, definition.orbitRadius, new THREE.Vector3())
  const axis = position.clone().normalize()
  const tangent = new THREE.Vector3().crossVectors(UP, axis)
  if (tangent.lengthSq() < 0.001) tangent.set(1, 0, 0)
  tangent.normalize()
  return Array.from({ length: 128 }, (_, index) => {
    const angle = index / 128 * Math.PI * 2
    return axis.clone().multiplyScalar(Math.cos(angle) * definition.orbitRadius)
      .addScaledVector(tangent, Math.sin(angle) * definition.orbitRadius)
  })
}

function disposeGroup(group) {
  group.traverse((object) => {
    object.geometry?.dispose()
    object.material?.dispose()
  })
  group.removeFromParent()
}

export function createProgrammeSatellites(scene) {
  const palette = materials()
  const root = new THREE.Group()
  const orbitGroup = new THREE.Group()
  const items = new Map()

  for (const definition of PROGRAMME_SATELLITES) {
    const group = definition.id === 'copernicus' ? copernicusModel(palette) : galileoModel(palette)
    group.position.copy(definition.position)
    group.scale.setScalar(BASE_SCALE)
    root.add(group)

    const ring = new THREE.Mesh(
      new THREE.RingGeometry(0.34, 0.4, 36),
      new THREE.MeshBasicMaterial({
        color: definition.accent, transparent: true, opacity: 0.9, side: THREE.DoubleSide, depthWrite: false,
      }),
    )
    ring.visible = false
    ring.renderOrder = 6
    group.add(ring)

    const geometry = new THREE.BufferGeometry().setFromPoints(orbitPoints(definition))
    const material = new THREE.LineBasicMaterial({
      color: definition.accent, transparent: true, opacity: 0.25, depthWrite: false,
    })
    orbitGroup.add(new THREE.LineLoop(geometry, material))

    items.set(definition.id, { definition, group, ring })
  }

  scene.add(root, orbitGroup)

  return {
    items,
    update(camera, selectedId) {
      for (const [id, { group, ring }] of items) {
        group.quaternion.copy(camera.quaternion)
        group.scale.setScalar(BASE_SCALE * (selectedId === id ? 1.14 : 1))
        ring.visible = selectedId === id
      }
    },
    setOrbitsVisible(visible) {
      orbitGroup.visible = Boolean(visible)
    },
    dispose() {
      for (const { group } of items.values()) disposeGroup(group)
      root.removeFromParent()
      for (const line of orbitGroup.children) {
        line.geometry.dispose()
        line.material.dispose()
      }
      orbitGroup.removeFromParent()
      for (const material of Object.values(palette)) material.dispose()
    },
  }
}
