import { useEffect, useRef } from 'react'
import { collectFaces, faceNormal, getModel, rotate, shadeToCss } from '../lib/models'

function hexToRgb(hex) {
  const v = hex.replace('#', '')
  return [parseInt(v.slice(0, 2), 16), parseInt(v.slice(2, 4), 16), parseInt(v.slice(4, 6), 16)]
}

// A small self-contained render of one device model, slowly rotating.
// Shares the scene's geometry + shading so the inspector matches the map.
export function DeviceHologram({ type, accent }) {
  const ref = useRef(null)
  const propsRef = useRef({ type, accent })

  useEffect(() => {
    propsRef.current = { type, accent }
  }, [type, accent])

  useEffect(() => {
    const canvas = ref.current
    if (!canvas) return undefined
    const ctx = canvas.getContext('2d')
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let frame = 0
    let w = 0
    let h = 0

    const resize = () => {
      const rect = canvas.getBoundingClientRect()
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      w = rect.width
      h = rect.height
      canvas.width = Math.floor(w * dpr)
      canvas.height = Math.floor(h * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }

    const draw = (now) => {
      const { type: t, accent: a } = propsRef.current
      const model = getModel(t, a)
      ctx.clearRect(0, 0, w, h)

      // Faint grid floor for a holographic bay feel.
      ctx.strokeStyle = `${a}18`
      ctx.lineWidth = 1
      for (let i = 0; i <= 6; i += 1) {
        const y = h * 0.62 + i * 5
        ctx.globalAlpha = 0.12 - i * 0.015
        ctx.beginPath()
        ctx.moveTo(w * 0.2 - i * 6, y)
        ctx.lineTo(w * 0.8 + i * 6, y)
        ctx.stroke()
      }
      ctx.globalAlpha = 1

      const yaw = reduceMotion ? 0.7 : now * 0.0005
      const pitch = -0.35 + (reduceMotion ? 0 : Math.sin(now * 0.0004) * 0.12)
      const cx = w * 0.5
      const cy = h * 0.52
      const f = Math.min(w, h) * 0.78
      const CAM = 3.4
      const spin = reduceMotion ? 0 : (model.spin || 0) * now

      const project = (vp) => {
        const depth = Math.max(0.4, CAM - vp.z)
        const scale = f / depth
        return { x: cx + vp.x * scale, y: cy + vp.y * scale, scale }
      }

      const items = collectFaces(model, { x: 0, y: 0, z: 0 }, 1.05, spin, { yaw, pitch })

      // Core glow behind geometry.
      const rgb = hexToRgb(a)
      const gp = project(rotate({ x: model.core.x, y: model.core.y, z: model.core.z }, yaw, pitch))
      const glow = ctx.createRadialGradient(gp.x, gp.y, 0, gp.x, gp.y, 48)
      glow.addColorStop(0, `rgba(${rgb[0]},${rgb[1]},${rgb[2]},0.45)`)
      glow.addColorStop(1, `rgba(${rgb[0]},${rgb[1]},${rgb[2]},0)`)
      ctx.save()
      ctx.globalCompositeOperation = 'lighter'
      ctx.fillStyle = glow
      ctx.beginPath()
      ctx.arc(gp.x, gp.y, 48, 0, Math.PI * 2)
      ctx.fill()
      ctx.restore()

      items.sort((p, q) => p.z - q.z)
      items.forEach((item) => {
        if (item.type === 'line') {
          const pa = project(item.viewPts[0])
          const pb = project(item.viewPts[1])
          const lc = item.line.color
          ctx.strokeStyle = `rgba(${lc[0]},${lc[1]},${lc[2]},0.9)`
          ctx.lineWidth = Math.max(0.6, item.line.width)
          ctx.beginPath()
          ctx.moveTo(pa.x, pa.y)
          ctx.lineTo(pb.x, pb.y)
          ctx.stroke()
          return
        }
        const screen = item.viewPts.map(project)
        const normal = faceNormal(item.viewPts)
        ctx.beginPath()
        ctx.moveTo(screen[0].x, screen[0].y)
        for (let i = 1; i < screen.length; i += 1) ctx.lineTo(screen[i].x, screen[i].y)
        ctx.closePath()
        ctx.fillStyle = shadeToCss(item.face.color, normal, 0.97, {
          ambient: item.face.ambient,
          gain: item.face.gain,
          rim: item.face.rim,
        })
        ctx.fill()
        if (screen.length <= 4 && item.face.kind !== 'panel') {
          ctx.strokeStyle = 'rgba(10,14,26,0.45)'
          ctx.lineWidth = 0.6
          ctx.stroke()
        }
      })

      frame = requestAnimationFrame(draw)
    }

    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(canvas)
    frame = requestAnimationFrame(draw)
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
    }
  }, [])

  return <canvas ref={ref} className="hologram-canvas" aria-hidden="true" />
}
