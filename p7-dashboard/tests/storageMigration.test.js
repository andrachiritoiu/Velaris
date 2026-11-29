import assert from 'node:assert/strict'
import test from 'node:test'
import { migrateStoredKeys } from '../src/lib/storageMigration.js'

function fakeStorage(entries) {
  const data = new Map(Object.entries(entries))
  return {
    get length() { return data.size },
    key: (index) => [...data.keys()][index] ?? null,
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => { data.set(key, String(value)) },
    removeItem: (key) => { data.delete(key) },
    dump: () => Object.fromEntries(data),
  }
}

test('moves saved keys to the velaris prefix and keeps unrelated keys', () => {
  const storage = fakeStorage({ 'orbitalshield.run': '{"id":1}', 'orbitalshield.platform.jobs': '[]', other: 'x' })
  migrateStoredKeys([storage])
  assert.deepEqual(storage.dump(), { other: 'x', 'velaris.run': '{"id":1}', 'velaris.platform.jobs': '[]' })
})

test('never overwrites a value already saved under the new key', () => {
  const storage = fakeStorage({ 'orbitalshield.view': 'graph', 'velaris.view': 'globe' })
  migrateStoredKeys([storage])
  assert.deepEqual(storage.dump(), { 'velaris.view': 'globe' })
})

test('ignores storage that throws', () => {
  const broken = { get length() { throw new Error('blocked') } }
  assert.doesNotThrow(() => migrateStoredKeys([broken]))
})
