import { useEffect, useRef } from 'react'
import { collectFaces, faceNormal, getModel, rotate, shadeToCss } from '../lib/models'

const CAM = 3.75

const typeScale = {
  satellite: 0.4,
  ground: 0.42,
  service: 0.34,
}

function hexToRgb(hex) {
  const v = hex.replace('#', '')
  return [parseInt(v.slice(0, 2), 16), parseInt(v.slice(2, 4), 16), parseInt(v.slice(4, 6), 16)]
}

// Deterministic parallax starfield across three depth layers.
const starLayers = [0.18, 0.42, 0.78].map((depth, layer) =>
  Array.from({ length: layer === 2 ? 46 : 90 }, (_, index) => {
    const seed = index * (layer + 2) * 12.9898
    const a = (Math.sin(seed) * 43758.5453) % 1
    const b = (Math.sin(seed * 1.37 + 2.1) * 24634.6345) % 1
    const c = (Math.sin(seed * 2.11 + 4.7) * 15731.743) % 1
    const warm = Math.abs(c) > 0.88
    return {
      x: Math.abs(a) * 2 - 1,
      y: Math.abs(b) * 2 - 1,
      depth,
      size: (layer === 2 ? 1.5 : 0.7) + Math.abs(c) * (layer === 2 ? 1.1 : 0.7),
      base: 0.18 + Math.abs(c) * (layer === 2 ? 0.6 : 0.4),
      phase: Math.abs(a) * 7,
      warm,
    }
  }),
)

// Orbit rings as true 3D circles in tilted planes.
const orbitRings = [
  { radius: 1.95, tiltX: 1.15, tiltZ: 0.1, color: 'rgba(120,150,230,ALPHA)' },
  { radius: 2.35, tiltX: 0.55, tiltZ: -0.5, color: 'rgba(150,120,220,ALPHA)' },
  { radius: 1.55, tiltX: 1.35, tiltZ: 0.4, color: 'rgba(90,220,200,ALPHA)' },
].map((ring) => {
  const pts = Array.from({ length: 72 }, (_, i) => {
    const a = (i / 72) * Math.PI * 2
    let p = { x: Math.cos(a) * ring.radius, y: 0, z: Math.sin(a) * ring.radius }
    // tilt around X then Z
    const cx = Math.cos(ring.tiltX)
    const sx = Math.sin(ring.tiltX)
    p = { x: p.x, y: p.y * cx - p.z * sx, z: p.y * sx + p.z * cx }
    const cz = Math.cos(ring.tiltZ)
    const sz = Math.sin(ring.tiltZ)
    p = { x: p.x * cz - p.y * sz, y: p.x * sz + p.y * cz, z: p.z }
    return p
  })
  return { pts, color: ring.color }
})

export function SpaceMap({ nodes, links, payloadPath, selectedId, packet, onSelect }) {
  const canvasRef = useRef(null)
  const dataRef = useRef({ nodes, links, payloadPath, selectedId, packet })
  const callbackRef = useRef(onSelect)
  const viewRef = useRef({ yaw: -0.5, pitch: -0.16, zoom: 1, pointer: null, hover: null, autoYaw: 0, idle: 0 })

  useEffect(() => {
    dataRef.current = { nodes, links, payloadPath, selectedId, packet }
    callbackRef.current = onSelect
  }, [nodes, links, payloadPath, selectedId, packet, onSelect])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const ctx = canvas.getContext('2d')
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let frame = 0
    let width = 0
    let height = 0
    let last = performance.now()

    const resize = () => {
      const rect = canvas.getBoundingClientRect()
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      width = rect.width
      height = rect.height
      canvas.width = Math.floor(width * dpr)
      canvas.height = Math.floor(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }

    const center = () => ({ cx: width * 0.42, cy: height * 0.53, f: Math.min(width, height) * 0.52 * viewRef.current.zoom })

    const projectView = (vp, c) => {
      const depth = Math.max(0.4, CAM - vp.z)
      const scale = c.f / depth
      return { x: c.cx + vp.x * scale, y: c.cy + vp.y * scale, scale, depth }
    }

    const projectWorld = (p, c) => projectView(rotate(p, viewRef.current.yaw + viewRef.current.autoYaw, viewRef.current.pitch), c)

    const hitTest = (sx, sy) => {
      const c = center()
      let closest = null
      let best = 26
      dataRef.current.nodes.forEach((node) => {
        const p = projectWorld(node, c)
        const d = Math.hypot(p.x - sx, p.y - sy)
        if (d < best) {
          best = d
          closest = node
        }
      })
      return closest
    }

    const isPathSegment = (payloadPath, a, b) =>
      payloadPath.includes(a) && payloadPath.includes(b) && Math.abs(payloadPath.indexOf(a) - payloadPath.indexOf(b)) === 1

    const drawBackdrop = (time) => {
      const v = viewRef.current
      const yaw = v.yaw + v.autoYaw
      ctx.fillStyle = '#05060e'
      ctx.fillRect(0, 0, width, height)

      const clouds = [
        { x: 0.24, y: 0.2, r: 0.62, stops: [[79, 70, 160, 0.26], [40, 46, 110, 0.08], [5, 6, 14, 0]] },
        { x: 0.74, y: 0.34, r: 0.5, stops: [[48, 92, 170, 0.2], [30, 54, 110, 0.06], [5, 6, 14, 0]] },
        { x: 0.62, y: 0.92, r: 0.55, stops: [[150, 92, 60, 0.14], [90, 60, 54, 0.04], [5, 6, 14, 0]] },
        { x: 0.1, y: 0.86, r: 0.42, stops: [[120, 60, 150, 0.12], [60, 40, 90, 0.03], [5, 6, 14, 0]] },
      ]
      clouds.forEach((cloud) => {
        const g = ctx.createRadialGradient(
          width * cloud.x + yaw * 24,
          height * cloud.y + v.pitch * 20,
          2,
          width * cloud.x + yaw * 24,
          height * cloud.y + v.pitch * 20,
          Math.max(width, height) * cloud.r,
        )
        cloud.stops.forEach((s, i) => g.addColorStop(i / (cloud.stops.length - 1), `rgba(${s[0]},${s[1]},${s[2]},${s[3]})`))
        ctx.fillStyle = g
        ctx.fillRect(0, 0, width, height)
      })

      starLayers.forEach((layer) => {
        layer.forEach((star) => {
          const px = width * 0.5 + star.x * width * 0.62 - yaw * star.depth * 70
          const py = height * 0.5 + star.y * height * 0.62 - v.pitch * star.depth * 46
          if (px < -4 || px > width + 4 || py < -4 || py > height + 4) return
          const tw = reduceMotion ? 0.85 : 0.6 + Math.sin(time * 0.0016 + star.phase) * 0.4
          const alpha = Math.min(0.9, star.base * tw)
          ctx.fillStyle = star.warm
            ? `rgba(255, 206, 150, ${alpha})`
            : `rgba(206, 220, 255, ${alpha})`
          if (star.size > 1.4) {
            ctx.beginPath()
            ctx.arc(px, py, star.size * 0.6, 0, Math.PI * 2)
            ctx.fill()
          } else {
            ctx.fillRect(px, py, star.size, star.size)
          }
        })
      })
    }

    const drawRings = (c) => {
      const v = viewRef.current
      orbitRings.forEach((ring) => {
        for (let i = 0; i < ring.pts.length; i += 1) {
          const a = rotate(ring.pts[i], v.yaw + v.autoYaw, v.pitch)
          const b = rotate(ring.pts[(i + 1) % ring.pts.length], v.yaw + v.autoYaw, v.pitch)
          const pa = projectView(a, c)
          const pb = projectView(b, c)
          const depthAlpha = 0.04 + Math.max(0, (a.z + 2) / 4) * 0.12
          ctx.strokeStyle = ring.color.replace('ALPHA', depthAlpha.toFixed(3))
          ctx.lineWidth = 1
          ctx.beginPath()
          ctx.moveTo(pa.x, pa.y)
          ctx.lineTo(pb.x, pb.y)
          ctx.stroke()
        }
      })
    }

    const drawLinks = (c, state) => {
      const proj = new Map(state.nodes.map((n) => [n.id, projectWorld(n, c)]))
      const isolatedIds = new Set(state.nodes.filter((n) => n.isolated).map((n) => n.id))
      state.links.forEach(([a, b]) => {
        const start = proj.get(a)
        const end = proj.get(b)
        if (!start || !end) return
        const compromised = isolatedIds.has(a) || isolatedIds.has(b)
        const route = isPathSegment(state.payloadPath, a, b)
        ctx.beginPath()
        ctx.moveTo(start.x, start.y)
        ctx.lineTo(end.x, end.y)
        ctx.lineWidth = route ? 1.7 : 0.9
        ctx.setLineDash(compromised ? [4, 7] : route ? [] : [1, 9])
        ctx.strokeStyle = compromised
          ? 'rgba(255, 122, 107, 0.7)'
          : route
            ? 'rgba(79, 227, 199, 0.62)'
            : 'rgba(110, 134, 180, 0.26)'
        ctx.stroke()
      })
      ctx.setLineDash([])
      return proj
    }

    const drawFrame = (now) => {
      const dt = Math.min(64, now - last)
      last = now
      const v = viewRef.current
      const state = dataRef.current

      // Idle auto-rotation: resumes after interaction stops.
      if (!reduceMotion && !v.pointer) {
        v.idle += dt
        if (v.idle > 2600) v.autoYaw += dt * 0.00006
      }

      drawBackdrop(now)
      const c = center()
      drawRings(c)
      const proj = drawLinks(c, state)

      // Build a single depth-sorted draw list across every model.
      const drawList = []
      const overlays = []
      state.nodes.forEach((node) => {
        const isolated = Boolean(node.isolated)
        const accent = isolated ? '#ff7a6b' : node.color
        const model = getModel(node.type, accent)
        const spin = reduceMotion ? 0 : (model.spin || 0) * now
        const items = collectFaces(model, node, typeScale[node.type] || 0.4, spin, {
          yaw: v.yaw + v.autoYaw,
          pitch: v.pitch,
        })
        const centerVP = rotate(node, v.yaw + v.autoYaw, v.pitch)
        items.forEach((item) => drawList.push({ ...item, node, accent, isolated }))
        // Core glow + optional ring + label handled as overlays, depth-keyed.
        drawList.push({
          type: 'glow',
          node,
          accent,
          isolated,
          z: centerVP.z + 0.05,
          core: model.core,
        })
        overlays.push({ node, accent, isolated, z: centerVP.z, point: proj.get(node.id) })
      })

      drawList.sort((a, b) => a.z - b.z)

      drawList.forEach((item) => {
        if (item.type === 'line') {
          const c2 = center()
          const pa = projectView(item.viewPts[0], c2)
          const pb = projectView(item.viewPts[1], c2)
          const rgb = item.line.color
          ctx.strokeStyle = item.isolated
            ? 'rgba(255,122,107,0.6)'
            : `rgba(${rgb[0]},${rgb[1]},${rgb[2]},0.85)`
          ctx.lineWidth = Math.max(0.6, item.line.width * (pa.scale / 150))
          ctx.beginPath()
          ctx.moveTo(pa.x, pa.y)
          ctx.lineTo(pb.x, pb.y)
          ctx.stroke()
          return
        }
        if (item.type === 'glow') {
          const c2 = center()
          const core = item.core
          const p = projectView(rotate({ x: item.node.x + core.x, y: item.node.y + core.y, z: item.node.z + core.z }, v.yaw + v.autoYaw, v.pitch), c2)
          const rgb = hexToRgb(item.accent)
          const radius = Math.max(6, core.size * p.scale)
          const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, radius)
          g.addColorStop(0, `rgba(${rgb[0]},${rgb[1]},${rgb[2]},${item.isolated ? 0.5 : 0.85})`)
          g.addColorStop(0.5, `rgba(${rgb[0]},${rgb[1]},${rgb[2]},0.28)`)
          g.addColorStop(1, `rgba(${rgb[0]},${rgb[1]},${rgb[2]},0)`)
          ctx.save()
          ctx.globalCompositeOperation = 'lighter'
          ctx.fillStyle = g
          ctx.beginPath()
          ctx.arc(p.x, p.y, radius, 0, Math.PI * 2)
          ctx.fill()
          ctx.restore()
          return
        }

        // face
        const c2 = center()
        const screen = item.viewPts.map((vp) => projectView(vp, c2))
        const normal = faceNormal(item.viewPts)
        const face = item.face
        let color = face.color
        if (item.isolated) color = [210, 110, 100]
        const depthFade = Math.min(1, Math.max(0.55, (item.z + 1.6) / 3))
        const alpha = (item.isolated ? 0.6 : 0.96) * depthFade
        ctx.beginPath()
        ctx.moveTo(screen[0].x, screen[0].y)
        for (let i = 1; i < screen.length; i += 1) ctx.lineTo(screen[i].x, screen[i].y)
        ctx.closePath()
        ctx.fillStyle = shadeToCss(color, normal, alpha, {
          ambient: face.ambient,
          gain: face.gain,
          rim: face.rim,
        })
        ctx.fill()
        // Edge definition + solar-cell grid.
        if (face.kind === 'panel') {
          ctx.strokeStyle = `rgba(150,180,255,${0.22 * depthFade})`
          ctx.lineWidth = 0.5
          for (let g = 1; g < 5; g += 1) {
            const t = g / 5
            ctx.beginPath()
            ctx.moveTo(screen[0].x + (screen[1].x - screen[0].x) * t, screen[0].y + (screen[1].y - screen[0].y) * t)
            ctx.lineTo(screen[3].x + (screen[2].x - screen[3].x) * t, screen[3].y + (screen[2].y - screen[3].y) * t)
            ctx.stroke()
          }
        } else if (screen.length <= 4) {
          ctx.strokeStyle = `rgba(10,14,26,${0.4 * depthFade})`
          ctx.lineWidth = 0.6
          ctx.stroke()
        }
      })

      // Labels + reticles on top, nearest last.
      overlays.sort((a, b) => a.z - b.z)
      overlays.forEach((ov) => {
        const p = ov.point
        const selected = state.selectedId === ov.node.id
        const hovered = v.hover === ov.node.id
        const rgb = hexToRgb(ov.accent)
        if (selected || hovered) {
          const r = 26 + Math.sin(now * 0.004) * 2
          ctx.strokeStyle = `rgba(${rgb[0]},${rgb[1]},${rgb[2]},${selected ? 0.85 : 0.5})`
          ctx.lineWidth = 1
          // corner brackets
          const b = r * 0.5
          ;[[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(([sx, sy]) => {
            ctx.beginPath()
            ctx.moveTo(p.x + sx * r, p.y + sy * r - sy * b)
            ctx.lineTo(p.x + sx * r, p.y + sy * r)
            ctx.lineTo(p.x + sx * r - sx * b, p.y + sy * r)
            ctx.stroke()
          })
        }
        ctx.font = '600 11px "IBM Plex Mono", monospace'
        ctx.fillStyle = selected ? `rgb(${rgb[0]},${rgb[1]},${rgb[2]})` : 'rgba(232,238,251,0.92)'
        ctx.fillText(ov.node.name, p.x + 20, p.y - 7)
        ctx.font = '10px "Space Grotesk", sans-serif'
        ctx.fillStyle = 'rgba(138,150,184,0.9)'
        ctx.fillText(ov.node.role, p.x + 20, p.y + 7)
      })

      // Packet in flight.
      if (state.packet) {
        const c2 = center()
        const from = state.nodes.find((n) => n.id === state.payloadPath[state.packet.edge])
        const to = state.nodes.find((n) => n.id === state.payloadPath[state.packet.edge + 1])
        const start = from && projectWorld(from, c2)
        const end = to && projectWorld(to, c2)
        if (start && end) {
          const x = start.x + (end.x - start.x) * state.packet.progress
          const y = start.y + (end.y - start.y) * state.packet.progress
          const warm = state.packet.phase === 'encrypt'
          const col = warm ? [255, 177, 92] : [79, 227, 199]
          ctx.save()
          ctx.globalCompositeOperation = 'lighter'
          const g = ctx.createRadialGradient(x, y, 0, x, y, 22)
          g.addColorStop(0, `rgba(${col[0]},${col[1]},${col[2]},0.9)`)
          g.addColorStop(1, `rgba(${col[0]},${col[1]},${col[2]},0)`)
          ctx.fillStyle = g
          ctx.beginPath()
          ctx.arc(x, y, 22, 0, Math.PI * 2)
          ctx.fill()
          ctx.restore()
          ctx.fillStyle = `rgb(${col[0]},${col[1]},${col[2]})`
          ctx.save()
          ctx.translate(x, y)
          ctx.rotate(reduceMotion ? 0.785 : now * 0.006)
          ctx.fillRect(-4, -4, 8, 8)
          ctx.restore()
        }
      }

      frame = requestAnimationFrame(drawFrame)
    }

    const onPointerDown = (event) => {
      canvas.setPointerCapture(event.pointerId)
      const v = viewRef.current
      v.pointer = { x: event.clientX, y: event.clientY, yaw: v.yaw, pitch: v.pitch }
      v.idle = 0
      canvas.classList.add('is-dragging')
    }

    const onPointerMove = (event) => {
      const rect = canvas.getBoundingClientRect()
      const v = viewRef.current
      if (v.pointer) {
        v.yaw = v.pointer.yaw + (event.clientX - v.pointer.x) * 0.005
        v.pitch = Math.max(-0.9, Math.min(0.9, v.pointer.pitch + (event.clientY - v.pointer.y) * 0.004))
        v.idle = 0
      } else {
        const hit = hitTest(event.clientX - rect.left, event.clientY - rect.top)
        v.hover = hit?.id || null
        canvas.style.cursor = hit ? 'pointer' : 'grab'
      }
    }

    const onPointerUp = (event) => {
      const v = viewRef.current
      const pointer = v.pointer
      v.pointer = null
      v.idle = 0
      canvas.classList.remove('is-dragging')
      if (!pointer || Math.abs(event.clientX - pointer.x) > 5 || Math.abs(event.clientY - pointer.y) > 5) return
      const rect = canvas.getBoundingClientRect()
      const hit = hitTest(event.clientX - rect.left, event.clientY - rect.top)
      if (hit) callbackRef.current(hit.id)
    }

    const onWheel = (event) => {
      event.preventDefault()
      const v = viewRef.current
      v.zoom = Math.max(0.68, Math.min(1.5, v.zoom - event.deltaY * 0.0008))
      v.idle = 0
    }

    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        const v = viewRef.current
        v.yaw = -0.5
        v.pitch = -0.16
        v.zoom = 1
        v.autoYaw = 0
      }
    }

    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(canvas)
    canvas.addEventListener('pointerdown', onPointerDown)
    canvas.addEventListener('pointermove', onPointerMove)
    canvas.addEventListener('pointerup', onPointerUp)
    canvas.addEventListener('pointerleave', () => {
      viewRef.current.hover = null
    })
    canvas.addEventListener('wheel', onWheel, { passive: false })
    canvas.addEventListener('keydown', onKeyDown)
    frame = requestAnimationFrame(drawFrame)

    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
      canvas.removeEventListener('pointerdown', onPointerDown)
      canvas.removeEventListener('pointermove', onPointerMove)
      canvas.removeEventListener('pointerup', onPointerUp)
      canvas.removeEventListener('wheel', onWheel)
      canvas.removeEventListener('keydown', onKeyDown)
    }
  }, [])

  return (
    <canvas
      ref={canvasRef}
      className="space-canvas"
      tabIndex={0}
      role="img"
      aria-label="Interactive 3D space network. Drag to rotate, scroll to zoom, click a device to inspect it."
      title="Drag to rotate · scroll to zoom · click a device"
    />
  )
}
