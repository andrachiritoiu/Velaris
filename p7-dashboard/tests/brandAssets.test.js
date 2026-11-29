import assert from 'node:assert/strict'
import { existsSync, readFileSync, statSync } from 'node:fs'
import test from 'node:test'

const dir = new URL('../public/brand/', import.meta.url)
const SVGS = [
  'velaris-horizontal-light-bg.svg',
  'velaris-horizontal-dark-bg.svg',
  'velaris-vertical-slogan.svg',
  'velaris-mark-black.svg',
  'velaris-mark-white.svg',
  'velaris-app-icon.svg',
  'favicon.svg',
]
const PNGS = ['favicon-16.png', 'favicon-32.png', 'favicon-48.png', 'apple-touch-icon.png']

for (const name of SVGS) {
  test(`brand asset ${name} exists and is an svg with a viewBox`, () => {
    const file = new URL(name, dir)
    assert.ok(existsSync(file), `${name} is missing`)
    const text = readFileSync(file, 'utf8')
    assert.match(text, /^<svg[^>]*xmlns="http:\/\/www\.w3\.org\/2000\/svg"/)
    assert.match(text, /<svg[^>]*viewBox="[\d.\s-]+"/)
    assert.match(text, /<\/svg>\s*$/)
  })
}

for (const name of PNGS) {
  test(`brand asset ${name} exists and is a png`, () => {
    const file = new URL(name, dir)
    assert.ok(existsSync(file), `${name} is missing`)
    assert.ok(statSync(file).size > 0)
    assert.deepEqual([...readFileSync(file).subarray(0, 4)], [0x89, 0x50, 0x4e, 0x47])
  })
}

test('wordmark svgs use the brand font stack, weight and letter-spacing', () => {
  for (const name of SVGS.slice(0, 3)) {
    const text = readFileSync(new URL(name, dir), 'utf8')
    assert.match(text, /font-family="Inter, 'Helvetica Neue', Arial, sans-serif"/)
    assert.match(text, /font-weight="700"/)
    assert.match(text, /letter-spacing="[\d.]+"/)
  }
  const vertical = readFileSync(new URL('velaris-vertical-slogan.svg', dir), 'utf8')
  assert.match(vertical, /Redundancy is a claim\. Continuity is[\s\S]*evidence\./)
})
