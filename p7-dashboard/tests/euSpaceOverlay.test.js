import assert from 'node:assert/strict'
import test from 'node:test'
import { Group, Vector3 } from 'three'
import { latLonToVector3 } from '../src/data/geoSites.js'
import { createEuSpaceOverlay } from '../src/globe/euSpace.js'

test('EU overlay builds only the reported site rings and footprint geometry', () => {
  const scene = new Group()
  const overlay = createEuSpaceOverlay(scene)

  overlay.update({
    galileo: [
      { id: 'TS-BUC', lat: 44.43, lon: 26.1, status: 'VERIFIED' },
      { id: 'TS-LUX', lat: 49.69, lon: 6.33, status: 'DEGRADED' },
    ],
    copernicus: {
      footprint: {
        type: 'Polygon',
        coordinates: [[[1, 46], [2, 46], [2, 48], [1, 48], [1, 46]]],
      },
      bbox: [1, 46, 2, 48],
    },
  })

  const root = scene.children[0]
  assert.ok(root)
  const [galileo, copernicus] = root.children
  assert.equal(galileo.children.length, 2)
  assert.equal(galileo.children.filter((object) => object.isMesh).length, 2)
  assert.equal(copernicus.children.filter((object) => object.isLine).length, 1)
  assert.equal(copernicus.children.filter((object) => object.isMesh).length, 1)

  const expected = latLonToVector3(44.43, 26.1, 1.035, new Vector3())
  assert.ok(galileo.children[0].position.distanceTo(expected) < 1e-6)

  overlay.setVisible(false, true)
  assert.equal(galileo.visible, false)
  assert.equal(copernicus.visible, true)

  overlay.update(null)
  assert.equal(galileo.children.length, 0)
  assert.equal(copernicus.children.length, 0)

  overlay.dispose()
  assert.equal(scene.children.length, 0)
})
