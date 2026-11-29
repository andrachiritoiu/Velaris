import * as THREE from 'three'

const PLANET = 0.998
const fromCamera = new THREE.Vector3()
const closest = new THREE.Vector3()
const projected = new THREE.Vector3()

export function projectVisible(point, camera, width, height) {
  fromCamera.subVectors(point, camera.position)
  const closestAlongRay = -camera.position.dot(fromCamera) / fromCamera.lengthSq()
  if (closestAlongRay > 0 && closestAlongRay < 1) {
    closest.copy(camera.position).addScaledVector(fromCamera, closestAlongRay)
    if (closest.lengthSq() < PLANET * PLANET) return null
  }
  projected.copy(point).project(camera)
  if (projected.z < -1 || projected.z > 1 || Math.abs(projected.x) > 1.12 || Math.abs(projected.y) > 1.12) return null
  return { x: (projected.x + 1) * width / 2, y: (1 - projected.y) * height / 2, z: projected.z }
}

function distanceToSegment(x, y, a, b) {
  const dx = b.x - a.x
  const dy = b.y - a.y
  const lengthSquared = dx * dx + dy * dy
  const along = lengthSquared ? THREE.MathUtils.clamp(((x - a.x) * dx + (y - a.y) * dy) / lengthSquared, 0, 1) : 0
  return Math.hypot(x - a.x - along * dx, y - a.y - along * dy)
}

export function pickNetwork(x, y, nodes, edges) {
  let best = null
  for (const [id, point] of nodes) {
    if (!point) continue
    const d = Math.hypot(point.x - x, point.y - y)
    if (d <= point.radius && (!best || d < best.distance)) best = { id, kind: 'node', distance: d }
  }
  if (best) return best
  for (const [id, { points, priority }] of edges) {
    for (let index = 1; index < points.length; index += 1) {
      if (!points[index - 1] || !points[index]) continue
      const distance = distanceToSegment(x, y, points[index - 1], points[index])
      if (distance <= 10 && (!best || distance < best.distance - 0.4 || (Math.abs(distance - best.distance) <= 0.4 && priority > best.priority))) {
        best = { id, kind: 'link', distance, priority }
      }
    }
  }
  return best
}

function overlaps(a, b) {
  return a.x < b.x + b.width + 4 && a.x + a.width + 4 > b.x && a.y < b.y + b.height + 4 && a.y + a.height + 4 > b.y
}

export function createLabels(overlay) {
  const labels = new Map()

  return {
    update(items, nodePoints, width, height) {
      const used = []
      const active = new Set()
      const footer = width < 410 ? 101 : 62
      for (const item of items) {
        if (!item.point) continue
        let label = labels.get(item.id)
        if (!label) {
          label = document.createElement('span')
          label.className = 'globe-label'
          overlay.append(label)
          labels.set(item.id, label)
        }
        label.className = `globe-label${item.emphasis ? ' globe-label--focus' : ''}${item.alert ? ' globe-label--alert' : ''}${item.hover ? ' globe-label--hover' : ''}`
        label.style.boxShadow = item.accent ? `inset 2px 0 0 ${item.accent}` : ''
        if (label.textContent !== item.text) label.textContent = item.text
        label.hidden = false
        const { x, y } = item.point
        label.dataset[item.link ? 'linkId' : 'nodeId'] = item.id
        label.dataset.anchorX = Math.round(x)
        label.dataset.anchorY = Math.round(y)
        const w = label.offsetWidth
        const h = label.offsetHeight
        const gap = item.offset || 12
        const candidates = [
          [x - w / 2, y - gap - h], [x - w / 2, y + gap],
          [x + gap, y - h / 2], [x - gap - w, y - h / 2],
          [x + gap * 0.8, y - gap - h], [x - gap * 0.8 - w, y - gap - h],
        ]
        const box = candidates.map(([left, top]) => ({ x: left, y: top, width: w, height: h }))
          .find((candidate) => candidate.x >= 8 && candidate.y >= 8
            && candidate.x + w <= width - 8 && candidate.y + h <= height - footer
            && !used.some((other) => overlaps(candidate, other))
            && !nodePoints.some((marker) => Math.abs(marker.x - x) + Math.abs(marker.y - y) > 3
              && overlaps(candidate, { x: marker.x - 6, y: marker.y - 6, width: 12, height: 12 })))
        if (!box) {
          label.hidden = true
          continue
        }
        label.style.transform = `translate(${Math.round(box.x)}px, ${Math.round(box.y)}px)`
        active.add(item.id)
        used.push(box)
      }
      for (const [id, label] of labels) if (!active.has(id)) label.hidden = true
    },
    clear() {
      for (const label of labels.values()) label.remove()
      labels.clear()
    },
  }
}
