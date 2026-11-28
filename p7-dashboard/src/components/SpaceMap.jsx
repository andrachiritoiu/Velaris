import { useEffect, useRef } from 'react'
import { links, nodes, payloadPath } from '../data/topology'

const palette = {
  space: '#071018',
  text: '#e5eef2',
  muted: '#8ca0ab',
  dim: '#5c707b',
  line: '#30424e',
  cyan: '#9ce7df',
  blue: '#83a8e8',
  amber: '#efbf79',
  red: '#e68283',
}

const stars = Array.from({ length: 120 }, (_, index) => {
  const value = (Math.sin(index * 17.371) + 1) / 2
  const second = (Math.sin(index * 41.927 + 1.7) + 1) / 2
  return {
    x: value * 2 - 1,
    y: second * 2 - 1,
    z: (Math.sin(index * 7.11 + 2) + 1) / 2,
    size: 0.25 + value * 1.2,
    opacity: 0.12 + second * 0.4,
  }
})

function rotate(point, yaw, pitch) {
  const cy = Math.cos(yaw)
  const sy = Math.sin(yaw)
  const cp = Math.cos(pitch)
  const sp = Math.sin(pitch)
  const x = point.x * cy - point.z * sy
  const z = point.x * sy + point.z * cy
  return { x, y: point.y * cp - z * sp, z: point.y * sp + z * cp }
}

export function SpaceMap({ selectedId, failure, packet, onSelect }) {
  const canvasRef = useRef(null)
  const dataRef = useRef({ selectedId, failure, packet })
  const callbackRef = useRef(onSelect)
  const viewRef = useRef({ yaw: -0.35, pitch: -0.12, zoom: 1, pointer: null, hover: null })

  useEffect(() => {
    dataRef.current = { selectedId, failure, packet }
    callbackRef.current = onSelect
  }, [selectedId, failure, packet, onSelect])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const ctx = canvas.getContext('2d')
    let frame = 0
    let width = 0
    let height = 0
    let dpr = 1

    const resize = () => {
      const rect = canvas.getBoundingClientRect()
      dpr = Math.min(window.devicePixelRatio || 1, 2)
      width = rect.width
      height = rect.height
      canvas.width = Math.floor(width * dpr)
      canvas.height = Math.floor(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }

    const project = (point) => {
      const view = viewRef.current
      const rotated = rotate(point, view.yaw, view.pitch)
      const depth = Math.max(0.35, rotated.z + 2.65)
      const scale = (Math.min(width, height) * 0.37 * view.zoom) / depth
      return {
        x: width * 0.4 + rotated.x * scale,
        y: height * 0.52 + rotated.y * scale,
        z: rotated.z,
        scale,
      }
    }

    const hitTest = (x, y) => {
      let closest = null
      let distance = 22
      nodes.forEach((node) => {
        const point = project(node)
        const candidate = Math.hypot(point.x - x, point.y - y)
        if (candidate < distance) {
          closest = node
          distance = candidate
        }
      })
      return closest
    }

    const isPathSegment = (a, b) => payloadPath.includes(a) && payloadPath.includes(b) && Math.abs(payloadPath.indexOf(a) - payloadPath.indexOf(b)) === 1

    const drawAmbient = (time) => {
      ctx.fillStyle = palette.space
      ctx.fillRect(0, 0, width, height)

      const nebula = ctx.createRadialGradient(width * 0.26, height * 0.18, 4, width * 0.26, height * 0.18, width * 0.46)
      nebula.addColorStop(0, 'rgba(89, 143, 160, 0.11)')
      nebula.addColorStop(0.52, 'rgba(60, 89, 112, 0.035)')
      nebula.addColorStop(1, 'rgba(7, 16, 24, 0)')
      ctx.fillStyle = nebula
      ctx.fillRect(0, 0, width, height)

      const warmCloud = ctx.createRadialGradient(width * 0.56, height * 0.85, 0, width * 0.56, height * 0.85, width * 0.36)
      warmCloud.addColorStop(0, 'rgba(140, 96, 54, 0.055)')
      warmCloud.addColorStop(0.64, 'rgba(83, 66, 52, 0.018)')
      warmCloud.addColorStop(1, 'rgba(7, 16, 24, 0)')
      ctx.fillStyle = warmCloud
      ctx.fillRect(0, 0, width, height)

      stars.forEach((star) => {
        const twinkle = 0.72 + Math.sin(time * 0.0012 + star.z * 20) * 0.16
        const x = width * (0.08 + (star.x + 1) * 0.42) + viewRef.current.yaw * star.z * 9
        const y = height * (0.08 + (star.y + 1) * 0.43) + viewRef.current.pitch * star.z * 6
        ctx.fillStyle = `rgba(193, 224, 230, ${star.opacity * twinkle})`
        ctx.fillRect(x, y, star.size, star.size)
      })
    }

    const drawFrame = (time) => {
      drawAmbient(time)
      const view = viewRef.current
      const state = dataRef.current
      const projections = new Map(nodes.map((node) => [node.id, project(node)]))

      ctx.save()
      ctx.strokeStyle = 'rgba(134, 174, 185, 0.11)'
      ctx.lineWidth = 1
      ctx.setLineDash([2, 8])
      ctx.beginPath()
      ctx.ellipse(width * 0.4, height * 0.52, Math.min(width, height) * 0.28 * view.zoom, Math.min(width, height) * 0.11 * view.zoom, -0.1, 0, Math.PI * 2)
      ctx.stroke()
      ctx.beginPath()
      ctx.ellipse(width * 0.4, height * 0.52, Math.min(width, height) * 0.22 * view.zoom, Math.min(width, height) * 0.32 * view.zoom, 0.3, 0, Math.PI * 2)
      ctx.stroke()
      ctx.restore()

      links.forEach(([a, b]) => {
        const start = projections.get(a)
        const end = projections.get(b)
        const compromised = state.failure && (a === 'west' || b === 'west')
        const route = isPathSegment(a, b)
        ctx.beginPath()
        ctx.moveTo(start.x, start.y)
        ctx.lineTo(end.x, end.y)
        ctx.lineWidth = route ? 1.6 : 0.85
        ctx.setLineDash(compromised ? [4, 7] : route ? [] : [1, 8])
        ctx.strokeStyle = compromised ? 'rgba(230, 130, 131, 0.72)' : route ? 'rgba(156, 231, 223, 0.68)' : 'rgba(81, 103, 117, 0.38)'
        ctx.stroke()
      })
      ctx.setLineDash([])

      const ordered = [...nodes].sort((a, b) => projections.get(a.id).z - projections.get(b.id).z)
      ordered.forEach((node) => {
        const point = projections.get(node.id)
        const selected = state.selectedId === node.id
        const hovered = view.hover === node.id
        const isolated = state.failure && node.id === 'west'
        const depthScale = Math.max(0.65, Math.min(1.36, point.scale / 132))
        const radius = (node.kind === 'Destination' ? 4.2 : 5.2) * depthScale
        const color = isolated ? palette.red : node.color

        ctx.save()
        ctx.globalAlpha = isolated ? 0.48 : 1
        ctx.shadowColor = color
        ctx.shadowBlur = selected || hovered ? 20 : 9
        ctx.fillStyle = color
        ctx.beginPath()
        ctx.arc(point.x, point.y, radius, 0, Math.PI * 2)
        ctx.fill()
        ctx.shadowBlur = 0
        if (selected || hovered) {
          ctx.strokeStyle = color
          ctx.globalAlpha = isolated ? 0.52 : 0.74
          ctx.lineWidth = 1
          ctx.beginPath()
          ctx.arc(point.x, point.y, radius + 9 + Math.sin(time * 0.003) * 1.5, 0, Math.PI * 2)
          ctx.stroke()
        }
        ctx.globalAlpha = isolated ? 0.58 : node.kind === 'Destination' && !selected ? 0.72 : 1
        ctx.fillStyle = palette.text
        ctx.font = '500 11px IBM Plex Mono, monospace'
        ctx.fillText(node.name, point.x + 12, point.y - 6)
        ctx.fillStyle = palette.muted
        ctx.font = '10px DM Sans, sans-serif'
        ctx.fillText(node.role, point.x + 12, point.y + 9)
        ctx.restore()
      })

      if (state.packet) {
        const packet = state.packet
        const start = projections.get(payloadPath[packet.edge])
        const end = projections.get(payloadPath[packet.edge + 1])
        if (start && end) {
          const x = start.x + (end.x - start.x) * packet.progress
          const y = start.y + (end.y - start.y) * packet.progress
          const color = packet.phase === 'encrypt' ? palette.amber : palette.cyan
          ctx.save()
          ctx.fillStyle = color
          ctx.shadowColor = color
          ctx.shadowBlur = 18
          ctx.translate(x, y)
          ctx.rotate(Math.PI / 4)
          ctx.fillRect(-5, -5, 10, 10)
          ctx.restore()
          ctx.strokeStyle = packet.phase === 'encrypt' ? 'rgba(239, 191, 121, .56)' : 'rgba(156, 231, 223, .44)'
          ctx.lineWidth = 1
          ctx.beginPath()
          ctx.arc(x, y, 14 + Math.sin(time * 0.01) * 2, 0, Math.PI * 2)
          ctx.stroke()
        }
      }

      frame = requestAnimationFrame(drawFrame)
    }

    const onPointerDown = (event) => {
      canvas.setPointerCapture(event.pointerId)
      viewRef.current.pointer = { x: event.clientX, y: event.clientY, yaw: viewRef.current.yaw, pitch: viewRef.current.pitch }
      canvas.classList.add('is-dragging')
    }

    const onPointerMove = (event) => {
      const rect = canvas.getBoundingClientRect()
      const pointer = viewRef.current.pointer
      if (pointer) {
        const deltaX = event.clientX - pointer.x
        const deltaY = event.clientY - pointer.y
        viewRef.current.yaw = pointer.yaw + deltaX * 0.004
        viewRef.current.pitch = Math.max(-0.85, Math.min(0.85, pointer.pitch + deltaY * 0.003))
      } else {
        const hit = hitTest(event.clientX - rect.left, event.clientY - rect.top)
        viewRef.current.hover = hit?.id || null
        canvas.style.cursor = hit ? 'pointer' : 'grab'
      }
    }

    const onPointerUp = (event) => {
      const pointer = viewRef.current.pointer
      viewRef.current.pointer = null
      canvas.classList.remove('is-dragging')
      if (!pointer || Math.abs(event.clientX - pointer.x) > 5 || Math.abs(event.clientY - pointer.y) > 5) return
      const rect = canvas.getBoundingClientRect()
      const hit = hitTest(event.clientX - rect.left, event.clientY - rect.top)
      if (hit) callbackRef.current(hit.id)
    }

    const onWheel = (event) => {
      event.preventDefault()
      viewRef.current.zoom = Math.max(0.72, Math.min(1.35, viewRef.current.zoom - event.deltaY * 0.0007))
    }

    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        viewRef.current.yaw = -0.35
        viewRef.current.pitch = -0.12
        viewRef.current.zoom = 1
      }
    }

    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(canvas)
    canvas.addEventListener('pointerdown', onPointerDown)
    canvas.addEventListener('pointermove', onPointerMove)
    canvas.addEventListener('pointerup', onPointerUp)
    canvas.addEventListener('pointerleave', () => { viewRef.current.hover = null })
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
      aria-label="Interactive space network. Drag to rotate, scroll to zoom, click a device to inspect it."
      title="Drag to rotate · scroll to zoom · click a device"
    />
  )
}
