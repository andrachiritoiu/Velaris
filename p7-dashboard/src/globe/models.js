import * as THREE from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'

const METALS = {
  chassis: ['#bfcbd8', 0.54],
  trim: ['#e3e9ef', 0.48],
  frame: ['#4b6079', 0.56],
  panels: ['#163458', 0.8],
  cells: ['#477598', 0.72],
  foil: ['#aa8f58', 0.62],
  antenna: ['#c4dde5', 0.62],
}

export function infrastructureKind(node) {
  if (node.type === 'satellite' || node.kind === 'satellite') return 'satellite'
  if (node.kind === 'gateway') return 'gateway'
  if (node.kind === 'terminal' || node.type === 'ground') return 'terminal'
  return 'endpoint'
}

function buildModel(draw) {
  const parts = new Map()
  const part = (metal, geometry, x = 0, y = 0, z = 0, tilt = 0) => {
    if (tilt) geometry.rotateZ(tilt)
    geometry.translate(x, y, z)
    if (!parts.has(metal)) parts.set(metal, [])
    parts.get(metal).push(geometry)
  }
  const box = (metal, x, y, z, w, h, d) => part(metal, new THREE.BoxGeometry(w, h, d), x, y, z)
  const rod = (metal, x, y, z, top, base, length, tilt = 0) => (
    part(metal, new THREE.CylinderGeometry(top, base, length, 8), x, y, z, tilt)
  )
  draw(part, box, rod)
  return [...parts].map(([metal, geometries]) => {
    const buffers = geometries.map((geometry) => geometry.index ? geometry.toNonIndexed() : geometry)
    const merged = mergeGeometries(buffers)
    for (const geometry of new Set([...geometries, ...buffers])) geometry.dispose()
    return [metal, merged]
  })
}

const spacecraft = (part, box, rod) => {
  box('chassis', 0, 0, 0, 0.94, 0.68, 0.74)
  box('foil', 0.05, 0, 0.382, 0.57, 0.43, 0.03)
  box('frame', 0, 0, -0.38, 0.82, 0.54, 0.08)
  box('trim', 0, -0.34, 0, 1.02, 0.09, 0.81)
  box('trim', 0, 0.34, 0, 1.02, 0.09, 0.81)
  rod('trim', 0.19, 0.42, 0.12, 0.15, 0.22, 0.22)
  rod('antenna', 0.19, 0.63, 0.12, 0.037, 0.049, 0.28)
  box('trim', 0.19, 0.78, 0.12, 0.33, 0.04, 0.07)
  const bowl = new THREE.LatheGeometry([new THREE.Vector2(0, 0), new THREE.Vector2(0.16, 0.025), new THREE.Vector2(0.27, 0.09)], 16)
  bowl.rotateX(Math.PI / 2)
  part('trim', bowl, -0.17, 0.02, 0.4)

  for (const side of [-1, 1]) {
    box('trim', side * 0.66, 0, 0.01, 0.42, 0.13, 0.12)
    box('frame', side * 1.62, 0, 0, 1.66, 0.88, 0.09)
    box('panels', side * 1.62, 0, 0.06, 1.59, 0.82, 0.045)
    box('panels', side * 1.62, 0, -0.06, 1.59, 0.82, 0.045)
    for (let column = 0; column < 5; column += 1) {
      for (const row of [-1, 1]) {
        for (const face of [-1, 1]) {
          box('cells', side * (1.62 + (column - 2) * 0.306), row * 0.2, face * 0.09, 0.248, 0.34, 0.019)
        }
      }
    }
  }
}

const dish = (part, box, rod) => {
  box('frame', 0, -0.4, 0, 0.97, 0.14, 0.75)
  rod('chassis', 0, -0.19, 0, 0.115, 0.18, 0.38)
  const profile = Array.from({ length: 8 }, (_, index) => {
    const radius = index / 7 * 0.52
    return new THREE.Vector2(radius, radius * radius * 1.13)
  })
  part('trim', new THREE.LatheGeometry(profile, 20), 0.08, -0.03, 0, -0.49)
  rod('antenna', 0.19, 0.17, 0, 0.03, 0.05, 0.37, -0.49)
  rod('foil', 0.29, 0.32, 0, 0.061, 0.079, 0.13, -0.49)
}

const gateway = (_part, box, rod) => {
  box('frame', 0, -0.4, 0, 1.03, 0.13, 0.77)
  box('chassis', 0, -0.18, 0, 0.72, 0.42, 0.53)
  box('panels', 0, -0.16, 0.278, 0.54, 0.23, 0.025)
  box('trim', 0, 0.06, 0, 0.77, 0.07, 0.59)
  rod('antenna', 0, 0.32, 0, 0.045, 0.066, 0.52)
  box('antenna', 0, 0.46, 0, 0.74, 0.06, 0.085)
  for (const side of [-1, 1]) box('trim', side * 0.29, 0.54, 0, 0.06, 0.21, 0.08)
}

const endpoint = (_part, box) => {
  box('frame', 0, -0.38, 0, 0.88, 0.13, 0.69)
  box('chassis', 0, -0.03, 0, 0.66, 0.63, 0.51)
  for (const y of [-0.20, -0.01, 0.18]) {
    box('panels', 0, y, 0.264, 0.57, 0.105, 0.022)
    box('antenna', -0.17, y, 0.278, 0.065, 0.034, 0.021)
  }
}

export function createModels(parent) {
  const templates = new Map(Object.entries({ satellite: spacecraft, terminal: dish, gateway, endpoint })
    .map(([kind, draw]) => [kind, buildModel(draw)]))
  const materials = new Map(Object.entries(METALS).map(([name, [color, roughness]]) => [name,
    new THREE.MeshStandardMaterial({ color, roughness, metalness: 0.23, side: name === 'trim' ? THREE.DoubleSide : THREE.FrontSide }),
  ]))
  const batches = new Map()
  const layout = new THREE.Object3D()
  const basis = new THREE.Matrix4()
  const up = new THREE.Vector3(0, 1, 0)
  const radial = new THREE.Vector3()
  const east = new THREE.Vector3()
  const tangent = new THREE.Vector3()
  const view = new THREE.Vector3()
  const neutral = new THREE.Color('#ffffff')
  const highlighted = new THREE.Color('#b9daff')
  const unavailable = new THREE.Color('#f98f87')

  function clear() {
    for (const { meshes } of batches.values()) {
      for (const mesh of meshes) {
        mesh.removeFromParent()
        mesh.dispose()
      }
    }
    batches.clear()
  }

  return {
    rebuild(records) {
      clear()
      for (const [kind, template] of templates) {
        const devices = records.filter((record) => record.kind === kind)
        if (!devices.length) continue
        const meshes = template.map(([name, geometry]) => new THREE.InstancedMesh(geometry, materials.get(name), devices.length))
        for (const mesh of meshes) parent.add(mesh)
        batches.set(kind, { devices, meshes })
      }
    },
    update(scale, selected, affected, related, cameraPosition, cameraOnly = false) {
      for (const [kind, { devices, meshes }] of batches) {
        if (cameraOnly && kind !== 'satellite') continue
        devices.forEach((record, index) => {
          const emphatic = selected === record.node.id || related.has(record.node.id)
          const isolated = affected === record.node.id || record.node.isolated
          radial.copy(record.position).normalize()
          east.crossVectors(up, radial).normalize()
          if (east.lengthSq() < 0.01) east.set(1, 0, 0)
          if (kind === 'satellite' && cameraPosition) {
            view.subVectors(cameraPosition, record.position).normalize()
            radial.lerp(view, 0.73).normalize()
            east.addScaledVector(radial, -east.dot(radial)).normalize()
            if (east.lengthSq() < 0.01) east.crossVectors(up, radial).normalize()
          }
          tangent.crossVectors(radial, east).normalize()
          layout.position.copy(record.position)
          if (kind === 'satellite') {
            basis.makeBasis(east, tangent, radial)
          } else {
            tangent.negate()
            basis.makeBasis(east, radial, tangent)
          }
          layout.quaternion.setFromRotationMatrix(basis)
          if (kind === 'satellite') layout.rotateZ(record.tilt)
          const intrinsicSize = kind === 'satellite' ? (record.exactGeo ? 0.046 : 0.060) : 0.047
          layout.scale.setScalar(scale * intrinsicSize * (emphatic ? 1.12 : 1))
          layout.updateMatrix()
          for (const mesh of meshes) {
            mesh.setMatrixAt(index, layout.matrix)
            mesh.setColorAt(index, isolated ? unavailable : emphatic ? highlighted : neutral)
          }
        })
        for (const mesh of meshes) {
          mesh.instanceMatrix.needsUpdate = true
          mesh.instanceColor.needsUpdate = true
          mesh.computeBoundingSphere()
        }
      }
    },
    dispose() {
      clear()
      for (const template of templates.values()) for (const [, geometry] of template) geometry.dispose()
      for (const material of materials.values()) material.dispose()
    },
  }
}
