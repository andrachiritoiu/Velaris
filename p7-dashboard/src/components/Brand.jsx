// VELARIS brand marks: a V drawn as two rounded strokes, the left one starting at a gold dot,
// crossed by a thin tilted orbit. Geometry matches public/brand/*.svg.
const INK_LIGHT = '#E4E7EF'
const INK_DARK = '#0B1530'
const GOLD = '#C9A24B'
const VIEW = { x: 12, y: 18, w: 192, h: 180 }

const TONES = {
  color: { ink: INK_LIGHT, dot: GOLD, orbit: 0.4 }, // for the dark console and landing page
  'mono-dark': { ink: INK_DARK, dot: INK_DARK, orbit: 0.35 },
  'mono-light': { ink: '#FFFFFF', dot: '#FFFFFF', orbit: 0.35 },
}

// `size` is the rendered height in px; the width follows the mark's proportions.
export function BrandMark({ size = 26, tone = 'color' }) {
  const t = TONES[tone] || TONES.color
  return (
    <svg
      viewBox={`${VIEW.x} ${VIEW.y} ${VIEW.w} ${VIEW.h}`}
      width={(size * VIEW.w) / VIEW.h}
      height={size}
      fill="none"
      aria-hidden="true"
      focusable="false"
      style={{ flexShrink: 0 }}
    >
      <ellipse cx="107" cy="115" rx="95" ry="44" transform="rotate(-22 107 115)" stroke={t.ink} strokeOpacity={t.orbit} strokeWidth="1.7" />
      <path d="M37.5 38C70 85 98 135 107 186" stroke={t.ink} strokeWidth="15" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M177 38C150 75 118 130 107 186" stroke={t.ink} strokeWidth="12.5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="37.5" cy="38" r="14.5" fill={t.dot} />
    </svg>
  )
}

// Mark + wordmark. The text takes the surrounding font and colour.
export function BrandLogo({ size = 26, onDark = true }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.65em' }}>
      <BrandMark size={size} tone={onDark ? 'color' : 'mono-dark'} />
      <span style={{ fontWeight: 700, letterSpacing: '0.2em' }}>VELARIS</span>
    </span>
  )
}
