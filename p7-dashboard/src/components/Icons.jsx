export function ArrowUpRight({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M4 12 12 4M6 4h6v6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function RotateIcon({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M3.1 6.1A5 5 0 0 1 12.4 4L13 5.7M12.9 9.9A5 5 0 0 1 3.6 12L3 10.3" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
      <path d="m10.8 5.8 2.3-.1-.1-2.3M5.2 10.2l-2.3.1.1 2.3" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function AlertIcon({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M8 2.1 14 13H2L8 2.1Z" stroke="currentColor" strokeWidth="1.25" strokeLinejoin="round" />
      <path d="M8 5.6v3.2M8 11.3v.1" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  )
}

export function OrbitMark({ size = 26 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 26 26" fill="none" aria-hidden="true">
      <circle cx="13" cy="13" r="4.1" stroke="currentColor" strokeWidth="1.4" />
      <path d="M3.8 10.2C5.9 4 12.3 1.1 18.5 3.4c3.3 1.2 4.4 4.6 2.3 7.6-2.3 3.2-7.8 5.7-12.1 4.8-3.9-.8-5.9-3.9-4.9-5.6Z" stroke="currentColor" strokeWidth="1.1" opacity=".72" />
      <circle cx="20.1" cy="5.6" r="1.3" fill="currentColor" />
    </svg>
  )
}

export function SignalIcon({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M3 10.9a7.1 7.1 0 0 1 10 0M5.2 8.7a4 4 0 0 1 5.6 0M7.3 6.6a1.1 1.1 0 0 1 1.4 0" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
      <circle cx="8" cy="12.5" r="1" fill="currentColor" />
    </svg>
  )
}

export function CursorIcon({ size = 15 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="m4 2.8 7.3 5-3.7.8 1.9 3.2-1.4.8-1.8-3.3-2.3 2.9V2.8Z" stroke="currentColor" strokeWidth="1.15" strokeLinejoin="round" />
    </svg>
  )
}
