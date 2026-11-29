import './globeInspector.css'

// These are presentation tokens. The evidence projection owns the state of each segment.
const tones = {
  unassessed: ['#9BA9BA', 'Unassessed'],
  scanned: ['#B6C4D0', 'Scanned'],
  assessing: ['#83BCFF', 'Assessing'],
  vulnerable: ['#FA817D', 'Vulnerable'],
  warning: ['#F3BC68', 'Warning'],
  remediating: ['#83BCFF', 'Applying protection'],
  encrypted: ['#AEBFEB', 'Awaiting verification'],
  validating: ['#83BCFF', 'Validating'],
  secured: ['#73D8A6', 'Verified'],
  planned: ['#ABB4DE', 'Planned route', true],
  degraded: ['#F3BC68', 'Degraded', true],
  unavailable: ['#CB8C91', 'Unavailable', true],
}

export function linkAppearance(segment) {
  const [color, , dashed = false] = tones[segment.state] || tones.unassessed
  return { color, dashed, label: segment.label, state: segment.state, active: ['assessing', 'remediating', 'validating'].includes(segment.state) }
}

export function GlobeLegend({ segments, selected }) {
  const present = new Set([...segments.values()].map((edge) => edge.state))
  const entries = Object.entries(tones).filter(([state]) => present.has(state))
  if (selected) entries.push(['selection', ['#83BCFF', 'Selection']])
  return (
    <div className="globe-key" aria-label="Connection legend">
      {entries.map(([state, [color, label, dashed]]) => (
        <span key={state}><i aria-hidden="true" style={{ borderColor: color, borderTopStyle: dashed ? 'dashed' : 'solid' }} />{label}</span>
      ))}
    </div>
  )
}
