import assert from 'node:assert/strict'
import test from 'node:test'
import { Group, PerspectiveCamera } from 'three'
import { PROGRAMME_SATELLITES, createProgrammeSatellites } from '../src/globe/programmeSatellites.js'

test('Copernicus and Galileo are distinct representative satellites in illustrative orbits', () => {
  assert.deepEqual(PROGRAMME_SATELLITES.map((item) => item.id).sort(), ['copernicus', 'galileo'])
  for (const item of PROGRAMME_SATELLITES) {
    assert.ok(item.name)
    assert.ok(item.subtitle)
    assert.ok(item.badge)
    assert.ok(item.position.length() > 1.4)
  }
  assert.notDeepEqual(PROGRAMME_SATELLITES[0].position, PROGRAMME_SATELLITES[1].position)

  const scene = new Group()
  const programmes = createProgrammeSatellites(scene)
  assert.equal(programmes.items.size, 2)
  assert.equal(scene.children.length, 2)

  const camera = new PerspectiveCamera(36, 1, 0.025, 80)
  camera.position.set(0, 0, 5)
  camera.updateMatrixWorld()
  programmes.update(camera, 'copernicus')
  assert.equal(programmes.items.get('copernicus').ring.visible, true)
  assert.equal(programmes.items.get('galileo').ring.visible, false)

  programmes.setOrbitsVisible(false)
  assert.equal(scene.children[1].visible, false)

  programmes.dispose()
  assert.equal(scene.children.length, 0)
})
