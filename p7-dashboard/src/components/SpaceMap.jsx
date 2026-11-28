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
// Performance guardrails: devicePixelRatio capped at 2, markers batched in two
// InstancedMeshes (satellites as octahedra, ground nodes as spheres), cities in
// one Points cloud, reusable scratch vectors (no per-frame allocation),
// positions rebuilt only on data change, rendering paused when the tab is
// hidden, and full .dispose() on unmount.

const R = 1
const SAT_R = 1.52
const COLORS = {
  satellite: new THREE.Color('#FFC85C'),
  service: new THREE.Color('#FF9C6E'),
  ground: new THREE.Color('#A59CFF'),
  isolated: new THREE.Color('#FF653F'),
  selected: new THREE.Color('#ffffff'),
}
// Earth textures ship in public/earth/ (4096x2048 Blue Marble, topology bump,
// water specular); a well-known CDN copy stays as a fallback. The globe falls
// back to a stylised sphere if neither loads. All are static assets, so no
// user data is sent.
const TEX = (file) => [`/earth/${file}`, `https://unpkg.com/three-globe/example/img/${file}`]

function colorFor(node) {
  if (node.isolated) return COLORS.isolated
  if (node.color) return new THREE.Color(node.color)
  if (node.type === 'satellite') return COLORS.satellite
  if (node.type === 'service') return COLORS.service
  return COLORS.ground
}

function labelTexture(text, accent) {
  const pad = 9
  const font = '500 23px "Made Tommy", sans-serif'
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  ctx.font = font
  const width = Math.ceil(ctx.measureText(text).width) + pad * 2 + 5
  canvas.width = width
  canvas.height = 34
  ctx.font = font
  ctx.textBaseline = 'middle'
  // A quiet night-indigo plaque rather than an opaque box; the 2px accent
  // tick carries the node's semantic colour without any glow.
  ctx.fillStyle = 'rgba(22, 17, 94, 0.66)'
  ctx.fillRect(0, 0, width, 34)
  ctx.fillStyle = accent
  ctx.fillRect(0, 0, 2, 34)
  ctx.fillStyle = 'rgba(255, 244, 230, 0.96)'
  ctx.fillText(text, pad + 4, 18)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.anisotropy = 4
  return { texture, aspect: width / 34 }
}

export function SpaceMap({ selectedId, affectedId, nodes, links, path, packet, onSelect, linkTones }) {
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
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    // Match the landing scene's colour pipeline: sRGB output with AgX tone
    // mapping, so the Earth's highlights roll off instead of clipping.
    renderer.outputColorSpace = THREE.SRGBColorSpace
    renderer.toneMapping = THREE.AgXToneMapping
    renderer.toneMappingExposure = 1.0
    renderer.setSize(mount.clientWidth || 1, mount.clientHeight || 1)
    mount.appendChild(renderer.domElement)
    renderer.domElement.style.cssText = 'display:block;width:100%;height:100%'

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(42, (mount.clientWidth || 1) / (mount.clientHeight || 1), 0.1, 100)
    latLonToVector3(40, 12, 3.2, camera.position)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.dampingFactor = 0.08
    controls.enablePan = false
    controls.minDistance = 1.5
    controls.maxDistance = 6
    controls.rotateSpeed = 0.6
    controls.enableZoom = true
    controls.autoRotate = false

    const root = new THREE.Group()
    scene.add(root)

    // Globe: muted blue fallback colour; swap in the Earth texture once loaded.
    const globeMat = new THREE.MeshPhongMaterial({ color: new THREE.Color('#1c2a48'), specular: new THREE.Color('#10233d'), shininess: 8, bumpScale: 0.009 })
    const globe = new THREE.Mesh(new THREE.SphereGeometry(R, 64, 48), globeMat)
    root.add(globe)

    // Two-temperature lighting after the landing scene: a warm key just off the
    // camera axis, a cool opposite fill, and a sky/ground hemisphere so the
    // night side stays readable instead of collapsing into a hard black shadow.
    const sky = new THREE.HemisphereLight(new THREE.Color('#dbe7ff'), new THREE.Color('#1a2440'), 1.45)
    const sun = new THREE.DirectionalLight(new THREE.Color('#fff3df'), 2.1)
    sun.position.set(3.6, 2.4, 1.4)
    const fill = new THREE.DirectionalLight(new THREE.Color('#7fa6e0'), 0.75)
    fill.position.set(-3.5, -1.2, -2.5)
    scene.add(sky, sun, fill)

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
    loadInto(TEX('earth-blue-marble.jpg'), (t) => {
      // Anisotropic filtering keeps the 4096px map crisp at the limb.
      t.anisotropy = renderer.capabilities.getMaxAnisotropy()
      globeMat.map = t
      globeMat.color.set('#ffffff')
    }, true)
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
      new THREE.LineBasicMaterial({ color: new THREE.Color('#8aa3d8'), transparent: true, opacity: 0.15, toneMapped: false }),
    )
    root.add(graticule)

    // Starfield. Kept very faint: it is spatial context, not decoration.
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
    const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({ color: new THREE.Color('#aebfe6'), size: 0.07, sizeAttenuation: true, transparent: true, opacity: 0.55, depthWrite: false, toneMapped: false }))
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
    const cities = new THREE.Points(cityGeo, new THREE.PointsMaterial({ color: new THREE.Color('#8fa6d8'), size: 0.02, sizeAttenuation: true, transparent: true, opacity: 0.5, depthWrite: false, toneMapped: false }))
    cities.renderOrder = 1
    root.add(cities)

    const reticle = new THREE.Mesh(
      new THREE.RingGeometry(0.05, 0.062, 32),
      new THREE.MeshBasicMaterial({ color: COLORS.selected, transparent: true, opacity: 0.9, side: THREE.DoubleSide, depthTest: true, toneMapped: false }),
    )
    reticle.visible = false
    reticle.renderOrder = 4
    root.add(reticle)

    const packetMesh = new THREE.Mesh(new THREE.SphereGeometry(0.03, 16, 16), new THREE.MeshBasicMaterial({ color: new THREE.Color('#FFC85C'), toneMapped: false }))
    packetMesh.visible = false
    packetMesh.renderOrder = 5
    root.add(packetMesh)

    const dynamic = { markerMeshes: [], markerRefs: [], indexToId: [], positions: new Map(), nodeById: new Map(), arcs: [], pathCurves: [], pathSet: new Set(), labelById: new Map() }
    const scratch = { pkt: new THREE.Vector3(), proj: new THREE.Vector3(), n: new THREE.Vector3(), view: new THREE.Vector3(), down: { x: 0, y: 0 } }
    const core = { renderer, scene, camera, controls, root, globeMat, dynamic, scratch, reticle, packetMesh, raf: 0, running: true, selectedId: null, hovered: null }
    coreRef.current = core

    const updateLabels = () => {
      dynamic.labelById.forEach((sprite, id) => {
        sprite.userData.wanted = id === core.selectedId || id === core.hovered || dynamic.pathSet.has(id)
      })
    }
    core.updateLabels = updateLabels

    // Screen-space label layout: hide far-side labels and nudge overlaps apart
    // while keeping each sprite attached to its node.
    const labelCamDir = new THREE.Vector3()
    const labelUp = new THREE.Vector3()
    const labelProj = new THREE.Vector3()
    const labelNormal = new THREE.Vector3()
    const layoutLabels = () => {
      const width = renderer.domElement.clientWidth || 1
      const height = renderer.domElement.clientHeight || 1
      camera.updateMatrixWorld()
      camera.matrixWorldInverse.copy(camera.matrixWorld).invert()
      camera.getWorldDirection(labelCamDir)
      labelUp.set(0, 1, 0).applyQuaternion(camera.quaternion)
      const halfFov = THREE.MathUtils.degToRad(camera.fov * 0.5)
      const visible = []
      dynamic.labelById.forEach((sprite, id) => {
        sprite.visible = false
        if (!sprite.userData.wanted) return
        const p = dynamic.positions.get(id)
        if (!p) return
        labelNormal.copy(p).normalize()
        if (labelNormal.dot(labelCamDir) > 0.02) return // behind the globe
        labelProj.copy(p).project(camera)
        if (labelProj.z > 1) return
        const distance = camera.position.distanceTo(p)
        const worldPerPixel = (2 * Math.tan(halfFov) * distance) / height
        // Labels keep a constant screen size, like the HTML HUD chips, so they
        // stay readable on a phone and while zooming.
        const pxHeight = 18
        visible.push({
          sprite,
          x: (labelProj.x * 0.5 + 0.5) * width,
          y: (-labelProj.y * 0.5 + 0.5) * height,
          w: pxHeight * sprite.userData.aspect,
          h: pxHeight,
          worldPerPixel,
        })
      })
      visible.sort((a, b) => a.y - b.y)
      const placed = []
      for (const label of visible) {
        // Sit the plaque above its marker first, then resolve any overlap.
        let offsetY = -(label.h * 0.5 + 22)
        for (const other of placed) {
          if (Math.abs(label.x - other.x) >= (label.w + other.w) * 0.5 + 4) continue
          if (Math.abs(label.y + offsetY - other.y) < (label.h + other.h) * 0.5 + 2) {
            offsetY = other.y + (other.h + label.h) * 0.5 + 2 - label.y
          }
        }
        placed.push({ x: label.x, y: label.y + offsetY, w: label.w, h: label.h })
        const worldHeight = label.h * label.worldPerPixel
        label.sprite.scale.set(worldHeight * label.sprite.userData.aspect, worldHeight, 1)
        // offsetY is in screen pixels (down positive); labelUp is screen-up.
        label.sprite.position.copy(label.sprite.userData.base).addScaledVector(labelUp, -offsetY * label.worldPerPixel)
        label.sprite.visible = true
      }
    }

    const pickAt = (clientX, clientY) => {
      if (!dynamic.markerMeshes.length) return null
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
      const aspect = w / h
      camera.aspect = aspect
      // Narrow stages need a wider vertical fov or the globe would be cropped
      // sideways; wide screens keep the original 42° framing.
      const fitted = THREE.MathUtils.radToDeg(2 * Math.atan(0.366 / Math.max(aspect, 0.2)))
      camera.fov = THREE.MathUtils.clamp(fitted, 42, 72)
      camera.updateProjectionMatrix()
    }
    const observer = new ResizeObserver(resize)
    observer.observe(mount)

    let t = 0
    const loop = () => {
      if (!core.running) return
      t += 1
      controls.update()
      layoutLabels()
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
    applyHighlight(core, selectedId, affectedId, linkTones)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes, links, path])

  useEffect(() => {
    const core = coreRef.current
    if (!core || !core.dynamic.markerRefs.length) return
    applyHighlight(core, selectedId, affectedId, linkTones)
  }, [selectedId, affectedId, linkTones])

  return (
    <>
      <div ref={mountRef} className="space-canvas" tabIndex={0} role="img" aria-label="Globe view of the network. Drag to turn the globe, click a device for details." />
      {failed && (
        <div className="absolute inset-0 z-[5] flex flex-col items-center justify-center gap-3 bg-space-void/90 p-6 text-center">
          <p className="text-[14px] text-space-muted">The globe needs WebGL, which this browser does not offer. The graph view shows the same network.</p>
          <div className="flex max-w-[520px] flex-wrap justify-center gap-1.5">
            {(nodes || []).map((node) => (
              <button
                key={node.id}
                type="button"
                onClick={() => onSelect && onSelect(node.id)}
                className="rounded-full border border-space-edge px-2.5 py-1 text-[12px] text-space-muted transition-colors hover:text-space-text"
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
  dynamic.markerMeshes.forEach((mesh) => {
    mesh.parent?.remove(mesh)
    mesh.geometry.dispose()
    mesh.material.dispose()
  })
  dynamic.markerMeshes = []
  dynamic.markerRefs = []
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

  const indexToId = []
  const addMarkers = (geometry, items, radius) => {
    if (!items.length) {
      geometry.dispose()
      return
    }
    const mesh = new THREE.InstancedMesh(geometry, new THREE.MeshBasicMaterial({ toneMapped: false }), items.length)
    mesh.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(items.length * 3), 3)
    const matrix = new THREE.Matrix4()
    items.forEach((node, index) => {
      const p = positions.get(node.id)
      matrix.makeScale(radius, radius, radius)
      matrix.setPosition(p.x, p.y, p.z)
      mesh.setMatrixAt(index, matrix)
      mesh.setColorAt(index, colorFor(node))
      dynamic.markerRefs.push({ mesh, index, id: node.id })
      indexToId.push(node.id)
    })
    mesh.instanceMatrix.needsUpdate = true
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
    mesh.renderOrder = 2
    root.add(mesh)
    dynamic.markerMeshes.push(mesh)
  }
  // Satellites are faceted octahedra; ground stations and services stay round,
  // so the two classes read apart by shape as well as by semantic colour.
  addMarkers(new THREE.OctahedronGeometry(1, 0), drawn.filter((node) => node.type === 'satellite'), 0.03)
  addMarkers(new THREE.SphereGeometry(1, 14, 12), drawn.filter((node) => node.type !== 'satellite'), 0.021)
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
      new THREE.LineBasicMaterial({ transparent: true, toneMapped: false }),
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
    const { texture, aspect } = labelTexture(node.name || node.id, `#${colorFor(node).getHexString()}`)
    // Labels are overlays: no depth test, so a plaque at the limb is not sliced
    // by the globe's silhouette. The layout pass hides far-side labels instead.
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: false, depthWrite: false, toneMapped: false }))
    const h = 0.058
    sprite.scale.set(h * aspect, h, 1)
    // Anchor at the node itself; layoutLabels lifts the plaque upward in
    // screen space so it never covers the marker or its reticle.
    sprite.position.copy(p)
    sprite.userData.base = sprite.position.clone()
    sprite.userData.aspect = aspect
    sprite.userData.wanted = false
    sprite.renderOrder = 3
    sprite.visible = false
    root.add(sprite)
    dynamic.labelById.set(node.id, sprite)
  })
}

function applyHighlight(core, selectedId, affectedId, linkTones) {
  const { dynamic, reticle } = core
  if (!dynamic.markerRefs.length) return
  core.selectedId = selectedId

  const isIso = (id) => dynamic.nodeById.get(id)?.isolated || id === affectedId

  const touched = new Set()
  dynamic.markerRefs.forEach(({ mesh, index, id }) => {
    const node = dynamic.nodeById.get(id)
    if (!node) return
    let color = colorFor(node)
    if (id === affectedId) color = COLORS.isolated
    if (id === selectedId) color = COLORS.selected
    mesh.setColorAt(index, color)
    touched.add(mesh)
  })
  touched.forEach((mesh) => {
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
  })

  // Recolour arcs: compromised (touching an isolated/affected node) in coral,
  // the active delivery path in teal, everything else faint.
  dynamic.arcs.forEach(({ line, a, b, onPath }) => {
    const tone = linkTones?.get(`${a}|${b}`)
    if (tone) {
      line.material.color.set(tone.color)
      line.material.opacity = tone.opacity
      return
    }
    const compromised = isIso(a) || isIso(b)
    line.material.color.set(compromised ? '#FF653F' : onPath ? '#FFC85C' : '#A59CFF')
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
