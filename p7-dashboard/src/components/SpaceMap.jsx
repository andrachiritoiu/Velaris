import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { CITIES, assignStations, latLonToVector3 } from '../data/geoSites'

// A 3D Earth (globe) rendering of the topology, replacing the former Canvas 2D
// map. Continents come from an equirectangular Earth texture (with a stylised
// dark-globe fallback if it cannot load). Ground/client nodes sit on real
// European ground-station coordinates (see geoSites.js — a display mapping, not
// a claim of real hardware location); satellites float on a schematic orbit.
//
// Performance guardrails: devicePixelRatio capped at 2, markers batched in one
// InstancedMesh, cities in one Points cloud, reusable scratch vectors (no
// per-frame allocation), positions rebuilt only on data change, rendering
// paused when the tab is hidden, and full .dispose() on unmount.

const R = 1
const SAT_R = 1.52
const COLORS = {
  satellite: new THREE.Color('#4fe3c7'),
  service: new THREE.Color('#ffb15c'),
  ground: new THREE.Color('#6ea8ff'),
  isolated: new THREE.Color('#ff7a6b'),
  selected: new THREE.Color('#ffffff'),
}
// Optional local override (drop a file at p7-dashboard/public/earth-dark.jpg),
// then a well-known CDN texture; both are static assets (no user data sent).
// Earth textures: a local override in public/earth/ first, then a CDN; the
// globe falls back to a stylised sphere if neither loads. Blue-marble map
// (blue oceans + land), topology bump (relief: plains/hills/mountains) and
// water specular (ocean sheen).
const TEX = (file) => [`/earth/${file}`, `https://unpkg.com/three-globe/example/img/${file}`]

function colorFor(node) {
  if (node.isolated) return COLORS.isolated
  if (node.color) return new THREE.Color(node.color)
  if (node.type === 'satellite') return COLORS.satellite
  if (node.type === 'service') return COLORS.service
  return COLORS.ground
}

function labelTexture(text) {
  const pad = 10
  const font = '500 26px "IBM Plex Mono", monospace'
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  ctx.font = font
  const width = Math.ceil(ctx.measureText(text).width) + pad * 2
  canvas.width = width
  canvas.height = 40
  ctx.font = font
  ctx.textBaseline = 'middle'
  ctx.fillStyle = 'rgba(5,6,14,0.72)'
  ctx.fillRect(0, 0, width, 40)
  ctx.fillStyle = 'rgba(232,238,251,0.96)'
  ctx.fillText(text, pad, 21)
  const texture = new THREE.CanvasTexture(canvas)
  texture.anisotropy = 2
  return { texture, aspect: width / 40 }
}

export function SpaceMap({ selectedId, affectedId, nodes, links, path, packet, onSelect }) {
  const mountRef = useRef(null)
  const propsRef = useRef({ packet, onSelect })
  const coreRef = useRef(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    propsRef.current = { packet, onSelect }
  }, [packet, onSelect])

  useEffect(() => {
    const mount = mountRef.current
    if (!mount) return undefined

    let renderer
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
    } catch {
      setFailed(true)
      return undefined
    }
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setSize(mount.clientWidth || 1, mount.clientHeight || 1)
    mount.appendChild(renderer.domElement)
    renderer.domElement.style.cssText = 'display:block;width:100%;height:100%'

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(42, (mount.clientWidth || 1) / (mount.clientHeight || 1), 0.1, 100)
    camera.position.set(0.4, 1.0, 3.3)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.dampingFactor = 0.08
    controls.enablePan = false
    controls.minDistance = 1.5
    controls.maxDistance = 6
    controls.rotateSpeed = 0.6
    controls.autoRotate = !reduceMotion
    controls.autoRotateSpeed = 0.3

    const root = new THREE.Group()
    scene.add(root)

    // Globe: dark fallback colour now; swap in the Earth texture once loaded.
    const globeMat = new THREE.MeshPhongMaterial({ color: new THREE.Color('#0a1430'), specular: new THREE.Color('#0d2a4a'), shininess: 12, bumpScale: 0.012 })
    const globe = new THREE.Mesh(new THREE.SphereGeometry(R, 64, 48), globeMat)
    root.add(globe)

    // Sun + fill so the bump-mapped relief reads as plains / hills / mountains.
    const ambient = new THREE.AmbientLight(0x8092c0, 1.1)
    const sun = new THREE.DirectionalLight(0xfff2e0, 1.1)
    sun.position.set(-2, 1.4, 2.2)
    scene.add(ambient, sun)

    const earthTextures = []
    const loader = new THREE.TextureLoader()
    loader.setCrossOrigin('anonymous')
    const loadInto = (urls, apply, srgb) => {
      const attempt = (i) => {
        if (i >= urls.length) return
        loader.load(
          urls[i],
          (tex) => {
            if (srgb) tex.colorSpace = THREE.SRGBColorSpace
            earthTextures.push(tex)
            apply(tex)
            globeMat.needsUpdate = true
          },
          undefined,
          () => attempt(i + 1),
        )
      }
      attempt(0)
    }
    loadInto(TEX('earth-blue-marble.jpg'), (t) => { globeMat.map = t; globeMat.color.set('#ffffff') }, true)
    loadInto(TEX('earth-topology.png'), (t) => { globeMat.bumpMap = t }, false)
    loadInto(TEX('earth-water.png'), (t) => { globeMat.specularMap = t }, false)

    // Lat/lon graticule (faint) — geographic reference over the texture.
    const gratPts = []
    const pushCircle = (fn) => {
      const seg = 96
      for (let i = 0; i < seg; i += 1) gratPts.push(fn((i / seg) * Math.PI * 2), fn(((i + 1) / seg) * Math.PI * 2))
    }
    for (let lat = -60; lat <= 60; lat += 30) {
      const rl = Math.cos((lat * Math.PI) / 180) * R * 1.002
      const y = Math.sin((lat * Math.PI) / 180) * R * 1.002
      pushCircle((a) => new THREE.Vector3(Math.cos(a) * rl, y, Math.sin(a) * rl))
    }
    for (let lon = 0; lon < 180; lon += 30) {
      const tt = (lon * Math.PI) / 180
      pushCircle((a) => new THREE.Vector3(Math.cos(a) * R * 1.002 * Math.cos(tt), Math.sin(a) * R * 1.002, Math.cos(a) * R * 1.002 * Math.sin(tt)))
    }
    const graticule = new THREE.LineSegments(
      new THREE.BufferGeometry().setFromPoints(gratPts),
      new THREE.LineBasicMaterial({ color: new THREE.Color('#5b74b0'), transparent: true, opacity: 0.18 }),
    )
    root.add(graticule)

    // Atmosphere halo.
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

    // Major cities as faint reference dots (one draw call, no labels => no pileup).
    const cityTmp = new THREE.Vector3()
    const cityPos = new Float32Array(CITIES.length * 3)
    CITIES.forEach((c, i) => {
      latLonToVector3(c.lat, c.lon, R * 1.004, cityTmp)
      cityPos[i * 3] = cityTmp.x
      cityPos[i * 3 + 1] = cityTmp.y
      cityPos[i * 3 + 2] = cityTmp.z
    })
    const cityGeo = new THREE.BufferGeometry()
    cityGeo.setAttribute('position', new THREE.BufferAttribute(cityPos, 3))
    const cities = new THREE.Points(cityGeo, new THREE.PointsMaterial({ color: new THREE.Color('#8fa6d8'), size: 0.02, sizeAttenuation: true, transparent: true, opacity: 0.55, depthWrite: false }))
    cities.renderOrder = 1
    root.add(cities)

    const reticle = new THREE.Mesh(
      new THREE.RingGeometry(0.045, 0.058, 32),
      new THREE.MeshBasicMaterial({ color: COLORS.selected, transparent: true, opacity: 0.9, side: THREE.DoubleSide, depthTest: true }),
    )
    reticle.visible = false
    reticle.renderOrder = 4
    root.add(reticle)

    const packetMesh = new THREE.Mesh(new THREE.SphereGeometry(0.03, 16, 16), new THREE.MeshBasicMaterial({ color: new THREE.Color('#4fe3c7') }))
    packetMesh.visible = false
    packetMesh.renderOrder = 5
    root.add(packetMesh)

    const dynamic = { markers: null, indexToId: [], positions: new Map(), nodeById: new Map(), arcs: [], pathCurves: [], pathSet: new Set(), labelById: new Map() }
    const scratch = { pkt: new THREE.Vector3(), proj: new THREE.Vector3(), n: new THREE.Vector3(), view: new THREE.Vector3(), down: { x: 0, y: 0 } }
    const core = { renderer, scene, camera, controls, root, globeMat, dynamic, scratch, reticle, packetMesh, raf: 0, running: true, selectedId: null, hovered: null }
    coreRef.current = core

    const updateLabels = () => {
      dynamic.labelById.forEach((sprite, id) => {
        sprite.visible = id === core.selectedId || id === core.hovered || dynamic.pathSet.has(id)
      })
    }
    core.updateLabels = updateLabels

    const pickAt = (clientX, clientY) => {
      if (!dynamic.markers) return null
      const rect = renderer.domElement.getBoundingClientRect()
      const px = clientX - rect.left
      const py = clientY - rect.top
      let best = 26
      let bestId = null
      for (const id of dynamic.indexToId) {
        const p = dynamic.positions.get(id)
        if (!p) continue
        scratch.n.copy(p).normalize()
        scratch.view.copy(camera.position).sub(p).normalize()
        if (scratch.n.dot(scratch.view) < -0.05) continue // on the far side of the globe
        scratch.proj.copy(p).project(camera)
        if (scratch.proj.z > 1) continue
        const sx = (scratch.proj.x * 0.5 + 0.5) * rect.width
        const sy = (-scratch.proj.y * 0.5 + 0.5) * rect.height
        const d = Math.hypot(sx - px, sy - py)
        if (d < best) {
          best = d
          bestId = id
        }
      }
      return bestId
    }

    const onPointerDown = (e) => {
      scratch.down.x = e.clientX
      scratch.down.y = e.clientY
    }
    const onPointerUp = (e) => {
      if (Math.hypot(e.clientX - scratch.down.x, e.clientY - scratch.down.y) > 5) return
      const id = pickAt(e.clientX, e.clientY)
      if (id && propsRef.current.onSelect) propsRef.current.onSelect(id)
    }
    const onPointerMove = (e) => {
      const id = pickAt(e.clientX, e.clientY)
      renderer.domElement.style.cursor = id ? 'pointer' : 'grab'
      if (id !== core.hovered) {
        core.hovered = id
        updateLabels()
      }
    }
    const onKeyDown = (e) => {
      if (e.key === 'Escape') controls.reset()
    }
    renderer.domElement.addEventListener('pointerdown', onPointerDown)
    renderer.domElement.addEventListener('pointerup', onPointerUp)
    renderer.domElement.addEventListener('pointermove', onPointerMove)
    mount.addEventListener('keydown', onKeyDown)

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
      renderer.domElement.removeEventListener('pointermove', onPointerMove)
      mount.removeEventListener('keydown', onKeyDown)
      controls.dispose()
      disposeDynamic(dynamic)
      globe.geometry.dispose(); globeMat.dispose(); earthTextures.forEach((t) => t.dispose())
      graticule.geometry.dispose(); graticule.material.dispose()
      atmosphere.geometry.dispose(); atmosphere.material.dispose()
      starGeo.dispose(); stars.material.dispose()
      cityGeo.dispose(); cities.material.dispose()
      reticle.geometry.dispose(); reticle.material.dispose()
      packetMesh.geometry.dispose(); packetMesh.material.dispose()
      renderer.dispose()
      if (renderer.domElement.parentNode === mount) mount.removeChild(renderer.domElement)
      coreRef.current = null
    }
  }, [])

  useEffect(() => {
    const core = coreRef.current
    if (!core) return
    rebuild(core, nodes || [], links || [], path || [])
    applyHighlight(core, selectedId, affectedId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes, links, path])

  useEffect(() => {
    const core = coreRef.current
    if (!core || !core.dynamic.markers) return
    applyHighlight(core, selectedId, affectedId)
  }, [selectedId, affectedId])

  return (
    <>
      <div ref={mountRef} className="space-canvas" tabIndex={0} role="img" aria-label="3D Earth mission map. Drag to orbit, scroll to zoom, click a device to inspect it." />
      <div className="pointer-events-none absolute right-6 top-6 z-[4] flex flex-col items-end gap-1 text-right font-mono text-[9px] leading-[1.5] tracking-[0.12em] text-space-dim">
        <span title="Aligned with the EU direction to move to quantum-safe cryptography (QKD here is emulated; PQC uses ML-KEM in the lab).">QUANTUM-SAFE TRANSITION</span>
        <span title="Encryption follows established published standards; no compliance numbers are claimed.">ENCRYPTION · PUBLISHED STANDARDS</span>
        <span title="Efficient routing and low-overhead rendering reduce compute, supporting carbon-reduction goals.">LOW-CARBON ROUTING</span>
      </div>
      {failed && (
        <div className="absolute inset-0 z-[5] flex flex-col items-center justify-center gap-3 bg-space-void/90 p-6 text-center">
          <p className="font-mono text-[11px] tracking-[0.1em] text-space-muted">3D MAP UNAVAILABLE — WEBGL NOT SUPPORTED</p>
          <div className="flex max-w-[520px] flex-wrap justify-center gap-1.5">
            {(nodes || []).map((node) => (
              <button
                key={node.id}
                type="button"
                onClick={() => onSelect && onSelect(node.id)}
                className="border border-space-edge px-2 py-1 font-mono text-[10px] text-space-muted transition-colors hover:text-space-text"
              >
                {node.name || node.id}
              </button>
            ))}
          </div>
        </div>
      )}
    </>
  )
}

// ---- helpers --------------------------------------------------------------

function disposeDynamic(dynamic) {
  if (dynamic.markers) {
    dynamic.markers.parent?.remove(dynamic.markers)
    dynamic.markers.geometry.dispose()
    dynamic.markers.material.dispose()
    dynamic.markers = null
  }
  dynamic.arcs.forEach(({ line }) => {
    line.parent?.remove(line)
    line.geometry.dispose()
    line.material.dispose()
  })
  dynamic.arcs = []
  dynamic.labelById.forEach((sprite) => {
    sprite.parent?.remove(sprite)
    sprite.material.map?.dispose()
    sprite.material.dispose()
  })
  dynamic.labelById = new Map()
  dynamic.pathCurves = []
  dynamic.pathSet = new Set()
  dynamic.indexToId = []
  dynamic.positions = new Map()
  dynamic.nodeById = new Map()
}

function computePositions(nodes, links) {
  const latLon = new Map()
  const grounds = nodes.filter((n) => n.type !== 'satellite')
  const assigned = assignStations(grounds)
  assigned.forEach((v, id) => latLon.set(id, { lat: v.lat, lon: v.lon }))

  const sats = nodes.filter((n) => n.type === 'satellite')
  sats.forEach((sat, i) => {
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
    const spread = (i - (sats.length - 1) / 2) * 16 // keep co-routed satellites apart
    if (count) latLon.set(sat.id, { lat: (lat / count) * 0.4, lon: lon / count + spread, sat: true })
    else latLon.set(sat.id, { lat: 5, lon: ((i * 61) % 360) - 180, sat: true })
  })

  const positions = new Map()
  const tmp = new THREE.Vector3()
  latLon.forEach((v, id) => {
    positions.set(id, latLonToVector3(v.lat, v.lon, v.sat ? SAT_R : R * 1.006, tmp).clone())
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

  const markers = new THREE.InstancedMesh(new THREE.SphereGeometry(0.02, 14, 14), new THREE.MeshBasicMaterial(), Math.max(1, drawn.length))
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

  const pathSet = new Set()
  const pathPairs = new Set()
  for (let i = 0; i < path.length; i += 1) pathSet.add(path[i])
  for (let i = 0; i < path.length - 1; i += 1) {
    pathPairs.add(`${path[i]}|${path[i + 1]}`)
    pathPairs.add(`${path[i + 1]}|${path[i]}`)
  }
  dynamic.pathSet = pathSet

  links.forEach(([a, b]) => {
    const pa = positions.get(a)
    const pb = positions.get(b)
    if (!pa || !pb) return
    const onPath = pathPairs.has(`${a}|${b}`)
    const line = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(makeArc(pa, pb).getPoints(40)),
      new THREE.LineBasicMaterial({ transparent: true }),
    )
    line.renderOrder = 1
    root.add(line)
    dynamic.arcs.push({ line, a, b, onPath })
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
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: true }))
    const h = 0.05
    sprite.scale.set(h * aspect, h, 1)
    sprite.position.copy(p).multiplyScalar(node.type === 'satellite' ? 1.08 : 1.11)
    sprite.renderOrder = 3
    sprite.visible = false
    root.add(sprite)
    dynamic.labelById.set(node.id, sprite)
  })
}

function applyHighlight(core, selectedId, affectedId) {
  const { dynamic, reticle } = core
  const markers = dynamic.markers
  if (!markers) return
  core.selectedId = selectedId

  const isIso = (id) => dynamic.nodeById.get(id)?.isolated || id === affectedId

  dynamic.indexToId.forEach((id, i) => {
    const node = dynamic.nodeById.get(id)
    if (!node) return
    let color = colorFor(node)
    if (id === affectedId) color = COLORS.isolated
    if (id === selectedId) color = COLORS.selected
    markers.setColorAt(i, color)
  })
  if (markers.instanceColor) markers.instanceColor.needsUpdate = true

  // Recolour arcs: compromised (touching an isolated/affected node) in coral,
  // the active delivery path in teal, everything else faint.
  dynamic.arcs.forEach(({ line, a, b, onPath }) => {
    const compromised = isIso(a) || isIso(b)
    line.material.color.set(compromised ? '#ff7a6b' : onPath ? '#4fe3c7' : '#2f6c86')
    line.material.opacity = compromised ? 0.8 : onPath ? 0.85 : 0.28
  })

  const pos = selectedId ? dynamic.positions.get(selectedId) : null
  if (pos) {
    reticle.position.copy(pos).multiplyScalar(1.03)
    reticle.visible = true
  } else {
    reticle.visible = false
  }
  core.updateLabels?.()
}
