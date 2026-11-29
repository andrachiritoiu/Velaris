import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { LineBasicMaterial, PerspectiveCamera, Vector3 } from 'three'
import { latLonToVector3 } from '../src/data/geoSites.js'
import { drawOrbits, layOutNetwork } from '../src/globe/network.js'
import { pickNetwork, projectVisible } from '../src/globe/overlay.js'
import { buildScene } from '../src/lib/topologyLayout.js'

const readJson = (relative) => JSON.parse(readFileSync(new URL(relative, import.meta.url), 'utf8'))

test('the demo places gateways at model coordinates and GEO slots on one equatorial orbit', () => {
  const topology = readJson('../../fixtures/topology_p1_demo.json')
  const display = readJson('../src/data/demoPositions.json')
  assert.equal(display.topology_version, topology.topology_version)
  const scene = buildScene(topology)
  const nodes = scene.nodes.map((node) => ({ ...node, modelPosition: display.positions[node.id] }))
  const schematic = layOutNetwork(nodes, scene.links)
  const modeled = layOutNetwork(nodes, scene.links, true)
  for (const [id, { lat, lon, orbit }] of Object.entries(display.positions)) {
    const expected = latLonToVector3(lat, lon, 1, new Vector3())
    assert.ok(modeled.get(id).position.clone().normalize().distanceTo(expected) < 1e-7)
    if (!orbit) assert.deepEqual(modeled.get(id).position, schematic.get(id).position)
  }
  const material = new LineBasicMaterial()
  const orbits = drawOrbits(modeled, material)
  assert.equal(orbits.children.length, 1)
  for (const orbit of orbits.children) orbit.geometry.dispose()
  material.dispose()
})

test('a far-side ground device cannot be picked through Earth and a foreground link has a usable hit area', () => {
  const camera = new PerspectiveCamera(36, 1, .025, 80)
  camera.position.set(0, 0, 5)
  camera.lookAt(0, 0, 0)
  camera.updateMatrixWorld()
  assert.equal(projectVisible(new Vector3(0, 0, -1.024), camera, 320, 320), null)
  const near = projectVisible(new Vector3(0, 0, 1.024), camera, 320, 320)
  const nodes = new Map([['near', { ...near, radius: 12 }]])
  const edges = new Map([['link', { points: [near, { x: 240, y: 160 }], priority: 0 }]])
  assert.equal(pickNetwork(160, 160, nodes, edges).id, 'near')
  assert.equal(pickNetwork(210, 166, nodes, edges).id, 'link')
  assert.equal(pickNetwork(210, 200, nodes, edges), null)
})
