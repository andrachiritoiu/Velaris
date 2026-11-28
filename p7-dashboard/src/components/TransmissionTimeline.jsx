import { phaseDefinitions } from '../data/topology'

export function TransmissionTimeline({ phase }) {
  const activeIndex = phaseDefinitions.findIndex((item) => item.id === phase)
  const active = phaseDefinitions[activeIndex] || phaseDefinitions[0]

  return (
    <section className="relative z-10 border-t border-white/[0.09] px-5 py-5 sm:px-8 lg:px-10" aria-label="Transmission status">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-[220px]">
          <p className="eyebrow">Message status</p>
          <p className="mt-2 font-display text-[15px] text-space-text">{active.label}</p>
          <p className="mt-1 text-[11px] text-space-muted">HELLO / 24 bytes · AES-GCM session</p>
        </div>
        <ol className="grid flex-1 grid-cols-5 gap-1 sm:gap-3 lg:max-w-[760px]" aria-label="Message phases">
          {phaseDefinitions.map((item, index) => {
            const done = index < activeIndex
            const current = item.id === phase
            return (
              <li key={item.id} className={`phase-step ${done ? 'phase-step--done' : ''} ${current ? 'phase-step--current' : ''}`}>
                <div className="flex items-center gap-2">
                  <span className="phase-number">{item.number}</span>
                  <span className="hidden text-[11px] sm:inline">{item.shortLabel}</span>
                </div>
                <div className="mt-2 h-px w-full bg-white/[0.12]">
                  <div className="phase-fill" style={{ width: done ? '100%' : current ? '48%' : '0%' }} />
                </div>
              </li>
            )
          })}
        </ol>
        <div className="flex items-center gap-3 text-[11px] text-space-muted lg:min-w-[170px] lg:justify-end">
          <span className="h-1.5 w-1.5 rounded-full bg-space-cyan" />
          <span>{phase === 'ack' ? 'Integrity confirmed' : 'Awaiting delivery'}</span>
        </div>
      </div>
    </section>
  )
}
