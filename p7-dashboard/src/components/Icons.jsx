export function ArrowUpRight({ size = 15 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M4 12 12 4M6 4h6v6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function RotateIcon({ size = 15 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M3.1 6.1A5 5 0 0 1 12.4 4L13 5.7M12.9 9.9A5 5 0 0 1 3.6 12L3 10.3" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
      <path d="m10.8 5.8 2.3-.1-.1-2.3M5.2 10.2l-2.3.1.1 2.3" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function AlertIcon({ size = 15 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M8 2.1 14 13H2L8 2.1Z" stroke="currentColor" strokeWidth="1.25" strokeLinejoin="round" />
      <path d="M8 5.6v3.2M8 11.3v.1" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  )
}

// OrbitalShield mark: a shield cut with an orbital ring and a guarded core.
export function OrbitMark({ size = 28 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <path
        d="M14 2.5 23.5 6v7.2c0 5.4-3.9 9.4-9.5 11.8C8.4 22.6 4.5 18.6 4.5 13.2V6L14 2.5Z"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
        opacity="0.9"
      />
      <ellipse cx="14" cy="13" rx="7.4" ry="3.1" stroke="currentColor" strokeWidth="1" opacity="0.5" transform="rotate(-22 14 13)" />
      <circle cx="14" cy="13" r="2.4" fill="currentColor" />
      <circle cx="20.4" cy="8.3" r="1" fill="currentColor" opacity="0.8" />
    </svg>
  )
}

export function SignalIcon({ size = 14 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M3 10.9a7.1 7.1 0 0 1 10 0M5.2 8.7a4 4 0 0 1 5.6 0M7.3 6.6a1.1 1.1 0 0 1 1.4 0" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
      <circle cx="8" cy="12.5" r="1" fill="currentColor" />
    </svg>
  )
}

export function CursorIcon({ size = 14 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="m4 2.8 7.3 5-3.7.8 1.9 3.2-1.4.8-1.8-3.3-2.3 2.9V2.8Z" stroke="currentColor" strokeWidth="1.15" strokeLinejoin="round" />
    </svg>
  )
}
