import { useEffect, useRef } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { latLonToVector3, siteFor } from '../data/geoSites'

// A stylised 3D Earth (globe) rendering of the topology, replacing the former
// Canvas 2D map. Ground nodes sit on the surface at demo capital-city
// coordinates (see src/data/geoSites.js — display-only, not real hardware
// positions); satellites float on a schematic orbit above the links they serve.
//
// Performance guardrails (project spec): devicePixelRatio capped at 2, markers
// batched in a single InstancedMesh, reusable scratch vectors (no per-frame
// allocation), positions recomputed only when data changes, rendering paused
// when the tab is hidden, and full .dispose() on unmount.

const R = 1 // globe radius
const SAT_R = 1.52 // schematic satellite orbit radius
const COLORS = {
  ground: new THREE.Color('#6ea8ff'),
  satellite: new THREE.Color('#4fe3c7'),
  service: new THREE.Color('#ffb15c'),
  isolated: new THREE.Color('#ff7a6b'),
  selected: new THREE.Color('#ffffff'),
}

function colorFor(node) {
  if (node.isolated) return COLORS.isolated
  if (node.type === 'satellite') return COLORS.satellite
  if (node.type === 'service') return COLORS.service
  return COLORS.ground
}

function labelTexture(text) {
  const pad = 8
  const font = '500 26px "IBM Plex Mono", monospace'
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  ctx.font = font
  const width = Math.ceil(ctx.measureText(text).width) + pad * 2
  canvas.width = width
  canvas.height = 40
  ctx.font = font
  ctx.textBaseline = 'middle'
  ctx.fillStyle = 'rgba(232,238,251,0.95)'
  ctx.fillText(text, pad, 21)
  const texture = new THREE.CanvasTexture(canvas)
  texture.anisotropy = 2
  return { texture, aspect: canvas.width / canvas.height }
}

export function SpaceMap({ selectedId, affectedId, nodes, links, path, packet, onSelect }) {
  const mountRef = useRef(null)
  const propsRef = useRef({ packet, onSelect })
  const coreRef = useRef(null)

  useEffect(() => {
    propsRef.current = { packet, onSelect }
  }, [packet, onSelect])

  // One-time scene setup.
  useEffect(() => {
    const mount = mountRef.current
    if (!mount) return undefined

    let renderer
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
    } catch {
      mount.innerHTML = '<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font:12px monospace;color:#8a96b8">WebGL unavailable</div>'
      return undefined
    }
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setSize(mount.clientWidth || 1, mount.clientHeight || 1)
    mount.appendChild(renderer.domElement)
    renderer.domElement.style.display = 'block'
    renderer.domElement.style.width = '100%'
    renderer.domElement.style.height = '100%'

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(42, (mount.clientWidth || 1) / (mount.clientHeight || 1), 0.1, 100)
    camera.position.set(0, 1.1, 3.3)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.dampingFactor = 0.08
    controls.enablePan = false
    controls.minDistance = 1.5
    controls.maxDistance = 6
    controls.rotateSpeed = 0.6
    controls.autoRotate = !reduceMotion
    controls.autoRotateSpeed = 0.35

    const root = new THREE.Group()
    scene.add(root)

    // Globe body.
    const globe = new THREE.Mesh(
      new THREE.SphereGeometry(R, 64, 48),
      new THREE.MeshBasicMaterial({ color: new THREE.Color('#0a1430') }),
    )
    root.add(globe)

    // Graticule (lat/lon grid) for a readable, stylised Earth.
    const gratPts = []
    const pushCircle = (fn) => {
      const seg = 96
      for (let i = 0; i < seg; i += 1) {
        gratPts.push(fn((i / seg) * Math.PI * 2), fn(((i + 1) / seg) * Math.PI * 2))
      }
    }
    for (let lat = -60; lat <= 60; lat += 30) {
      const rl = Math.cos((lat * Math.PI) / 180) * R * 1.001
      const y = Math.sin((lat * Math.PI) / 180) * R * 1.001
      pushCircle((a) => new THREE.Vector3(Math.cos(a) * rl, y, Math.sin(a) * rl))
    }
    for (let lon = 0; lon < 180; lon += 30) {
      const tt = (lon * Math.PI) / 180
      pushCircle((a) => new THREE.Vector3(Math.cos(a) * R * 1.001 * Math.cos(tt), Math.sin(a) * R * 1.001, Math.cos(a) * R * 1.001 * Math.sin(tt)))
    }
    const graticule = new THREE.LineSegments(
      new THREE.BufferGeometry().setFromPoints(gratPts),
      new THREE.LineBasicMaterial({ color: new THREE.Color('#2a3a66'), transparent: true, opacity: 0.5 }),
    )
    root.add(graticule)

    // Atmosphere halo: a larger back-side sphere, additive and faint.
    const atmosphere = new THREE.Mesh(
      new THREE.SphereGeometry(R * 1.12, 48, 32),
      new THREE.MeshBasicMaterial({ color: new THREE.Color('#4a74d0'), transparent: true, opacity: 0.12, side: THREE.BackSide, blending: THREE.AdditiveBlending, depthWrite: false }),
    )
    root.add(atmosphere)

    // Starfield.
    const starCount = 900
    const starPos = new Float32Array(starCount * 3)
    for (let i = 0; i < starCount; i += 1) {
      const v = new THREE.Vector3().randomDirection().multiplyScalar(30 + Math.random() * 30)
      starPos[i * 3] = v.x
      starPos[i * 3 + 1] = v.y
      starPos[i * 3 + 2] = v.z
    }
    const starGeo = new THREE.BufferGeometry()
    starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3))
    const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({ color: new THREE.Color('#aebfe6'), size: 0.09, sizeAttenuation: true, transparent: true, opacity: 0.7 }))
    scene.add(stars)

    // Selection reticle (billboarded ring).
    const reticle = new THREE.Mesh(
      new THREE.RingGeometry(0.045, 0.058, 32),
      new THREE.MeshBasicMaterial({ color: COLORS.selected, transparent: true, opacity: 0.9, side: THREE.DoubleSide, depthTest: false }),
    )
    reticle.visible = false
    reticle.renderOrder = 3
    root.add(reticle)

    // Packet marker.
    const packetMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.03, 16, 16),
      new THREE.MeshBasicMaterial({ color: new THREE.Color('#4fe3c7') }),
    )
    packetMesh.visible = false
    packetMesh.renderOrder = 4
    root.add(packetMesh)

    const dynamic = { markers: null, indexToId: [], positions: new Map(), nodeById: new Map(), arcs: [], pathCurves: [], labels: [] }
    const scratch = { pointer: new THREE.Vector2(), pkt: new THREE.Vector3(), raycaster: new THREE.Raycaster(), down: { x: 0, y: 0 } }
    const core = { renderer, scene, camera, controls, root, dynamic, scratch, reticle, packetMesh, raf: 0, running: true }
    coreRef.current = core

    const onPointerDown = (e) => {
      scratch.down.x = e.clientX
      scratch.down.y = e.clientY
    }
    const onPointerUp = (e) => {
      if (Math.hypot(e.clientX - scratch.down.x, e.clientY - scratch.down.y) > 5) return
      if (!dynamic.markers) return
      const rect = renderer.domElement.getBoundingClientRect()
      scratch.pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1)
      scratch.raycaster.setFromCamera(scratch.pointer, camera)
      const hit = scratch.raycaster.intersectObject(dynamic.markers, false)[0]
      if (hit && hit.instanceId != null) {
        const id = dynamic.indexToId[hit.instanceId]
        if (id && propsRef.current.onSelect) propsRef.current.onSelect(id)
      }
    }
    renderer.domElement.addEventListener('pointerdown', onPointerDown)
    renderer.domElement.addEventListener('pointerup', onPointerUp)

    const resize = () => {
      const w = mount.clientWidth || 1
      const h = mount.clientHeight || 1
      renderer.setSize(w, h)
      camera.aspect = w / h
      camera.updateProjectionMatrix()
    }
    const observer = new ResizeObserver(resize)
    observer.observe(mount)

    let t = 0
    const loop = () => {
      if (!core.running) return
      t += 1
      controls.update()
      const pkt = propsRef.current.packet
      if (pkt && dynamic.pathCurves[pkt.edge]) {
        dynamic.pathCurves[pkt.edge].getPoint(Math.min(1, Math.max(0, pkt.progress)), scratch.pkt)
        packetMesh.position.copy(scratch.pkt)
        packetMesh.visible = true
      } else {
        packetMesh.visible = false
      }
      if (reticle.visible) {
        reticle.quaternion.copy(camera.quaternion)
        reticle.scale.setScalar(1 + Math.sin(t * 0.08) * 0.08)
      }
      renderer.render(scene, camera)
      core.raf = requestAnimationFrame(loop)
    }

    const onVisibility = () => {
      if (document.hidden) {
        core.running = false
        cancelAnimationFrame(core.raf)
      } else if (!core.running) {
        core.running = true
        core.raf = requestAnimationFrame(loop)
      }
    }
    document.addEventListener('visibilitychange', onVisibility)

    core.raf = requestAnimationFrame(loop)

    return () => {
      core.running = false
      cancelAnimationFrame(core.raf)
      observer.disconnect()
      document.removeEventListener('visibilitychange', onVisibility)
      renderer.domElement.removeEventListener('pointerdown', onPointerDown)
      renderer.domElement.removeEventListener('pointerup', onPointerUp)
      controls.dispose()
      disposeDynamic(dynamic)
      globe.geometry.dispose(); globe.material.dispose()
      graticule.geometry.dispose(); graticule.material.dispose()
      atmosphere.geometry.dispose(); atmosphere.material.dispose()
      starGeo.dispose(); stars.material.dispose()
      reticle.geometry.dispose(); reticle.material.dispose()
      packetMesh.geometry.dispose(); packetMesh.material.dispose()
      renderer.dispose()
      if (renderer.domElement.parentNode === mount) mount.removeChild(renderer.domElement)
      coreRef.current = null
    }
  }, [])

  // Rebuild markers / arcs / labels when the topology data changes.
  useEffect(() => {
    const core = coreRef.current
    if (!core) return
    rebuild(core, nodes || [], links || [], path || [])
    applyHighlight(core, selectedId, affectedId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes, links, path])

  // Update highlight without rebuilding geometry.
  useEffect(() => {
    const core = coreRef.current
    if (!core || !core.dynamic.markers) return
    applyHighlight(core, selectedId, affectedId)
  }, [selectedId, affectedId])

  return <div ref={mountRef} className="space-canvas" role="img" aria-label="3D Earth mission map. Drag to orbit, scroll to zoom, click a device to inspect it." />
}

// ---- helpers (module scope) -----------------------------------------------

function disposeDynamic(dynamic) {
  if (dynamic.markers) {
    dynamic.markers.parent?.remove(dynamic.markers)
    dynamic.markers.geometry.dispose()
    dynamic.markers.material.dispose()
    dynamic.markers = null
  }
  dynamic.arcs.forEach((line) => {
    line.parent?.remove(line)
    line.geometry.dispose()
    line.material.dispose()
  })
  dynamic.arcs = []
  dynamic.labels.forEach((sprite) => {
    sprite.parent?.remove(sprite)
    sprite.material.map?.dispose()
    sprite.material.dispose()
  })
  dynamic.labels = []
  dynamic.pathCurves = []
  dynamic.indexToId = []
  dynamic.positions = new Map()
  dynamic.nodeById = new Map()
}

function computePositions(nodes, links) {
  const latLon = new Map()
  nodes.forEach((n) => {
    if (n.type === 'satellite') return
    const offset = n.type === 'service' ? 7 : n.type === 'ground' ? 0 : 3
    const site = siteFor(n.id, offset)
    latLon.set(n.id, { lat: site.lat, lon: site.lon })
  })
  nodes.filter((n) => n.type === 'satellite').forEach((sat, i) => {
    let lat = 0
    let lon = 0
    let count = 0
    links.forEach(([a, b]) => {
      const other = a === sat.id ? b : b === sat.id ? a : null
      if (other && latLon.has(other)) {
        lat += latLon.get(other).lat
        lon += latLon.get(other).lon
        count += 1
      }
    })
    if (count) latLon.set(sat.id, { lat: (lat / count) * 0.4, lon: lon / count, sat: true })
    else latLon.set(sat.id, { lat: 5, lon: ((i * 61) % 360) - 180, sat: true })
  })

  const positions = new Map()
  const tmp = new THREE.Vector3()
  latLon.forEach((v, id) => {
    const radius = v.sat ? SAT_R : R * 1.004
    positions.set(id, latLonToVector3(v.lat, v.lon, radius, tmp).clone())
  })
  return positions
}

function makeArc(a, b) {
  const mid = a.clone().add(b).multiplyScalar(0.5)
  mid.setLength(Math.max(a.length(), b.length()) + 0.22)
  return new THREE.QuadraticBezierCurve3(a.clone(), mid, b.clone())
}

function rebuild(core, nodes, links, path) {
  const { root, dynamic } = core
  disposeDynamic(dynamic)

  const positions = computePositions(nodes, links)
  dynamic.positions = positions

  const drawn = nodes.filter((n) => positions.has(n.id))
  dynamic.nodeById = new Map(drawn.map((n) => [n.id, n]))

  const geo = new THREE.SphereGeometry(0.02, 14, 14)
  const mat = new THREE.MeshBasicMaterial()
  const markers = new THREE.InstancedMesh(geo, mat, Math.max(1, drawn.length))
  markers.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(Math.max(1, drawn.length) * 3), 3)
  const m = new THREE.Matrix4()
  const indexToId = []
  drawn.forEach((node, i) => {
    const p = positions.get(node.id)
    const s = node.type === 'satellite' ? 1.3 : 1
    m.makeScale(s, s, s)
    m.setPosition(p.x, p.y, p.z)
    markers.setMatrixAt(i, m)
    markers.setColorAt(i, colorFor(node))
    indexToId[i] = node.id
  })
  markers.instanceMatrix.needsUpdate = true
  if (markers.instanceColor) markers.instanceColor.needsUpdate = true
  markers.renderOrder = 2
  root.add(markers)
  dynamic.markers = markers
  dynamic.indexToId = indexToId

  const pathPairs = new Set()
  for (let i = 0; i < path.length - 1; i += 1) {
    pathPairs.add(`${path[i]}|${path[i + 1]}`)
    pathPairs.add(`${path[i + 1]}|${path[i]}`)
  }

  links.forEach(([a, b]) => {
    const pa = positions.get(a)
    const pb = positions.get(b)
    if (!pa || !pb) return
    const onPath = pathPairs.has(`${a}|${b}`)
    const line = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(makeArc(pa, pb).getPoints(40)),
      new THREE.LineBasicMaterial({ color: new THREE.Color(onPath ? '#4fe3c7' : '#2f6c86'), transparent: true, opacity: onPath ? 0.85 : 0.3 }),
    )
    line.renderOrder = 1
    root.add(line)
    dynamic.arcs.push(line)
  })

  dynamic.pathCurves = []
  for (let i = 0; i < path.length - 1; i += 1) {
    const pa = positions.get(path[i])
    const pb = positions.get(path[i + 1])
    dynamic.pathCurves.push(pa && pb ? makeArc(pa, pb) : null)
  }

  drawn.forEach((node) => {
    const p = positions.get(node.id)
    const { texture, aspect } = labelTexture(node.name || node.id)
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: false }))
    const h = 0.055
    sprite.scale.set(h * aspect, h, 1)
    sprite.position.copy(p).multiplyScalar(node.type === 'satellite' ? 1.08 : 1.11)
    sprite.renderOrder = 3
    root.add(sprite)
    dynamic.labels.push(sprite)
  })
}

function applyHighlight(core, selectedId, affectedId) {
  const { dynamic, reticle } = core
  const markers = dynamic.markers
  if (!markers) return
  dynamic.indexToId.forEach((id, i) => {
    const node = dynamic.nodeById.get(id)
    if (!node) return
    let color = colorFor(node)
    if (id === affectedId) color = COLORS.isolated
    if (id === selectedId) color = COLORS.selected
    markers.setColorAt(i, color)
  })
  if (markers.instanceColor) markers.instanceColor.needsUpdate = true

  const pos = selectedId ? dynamic.positions.get(selectedId) : null
  if (pos) {
    reticle.position.copy(pos).multiplyScalar(1.03)
    reticle.visible = true
  } else {
    reticle.visible = false
  }
}
