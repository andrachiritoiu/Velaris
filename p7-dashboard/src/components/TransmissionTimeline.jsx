import { phaseDefinitions } from '../data/topology'

export function TransmissionTimeline({ phase }) {
  const activeIndex = phaseDefinitions.findIndex((item) => item.id === phase)
  const active = phaseDefinitions[activeIndex] || phaseDefinitions[0]
  const delivered = phase === 'ack'

  return (
    <section
      className="relative z-10 border-t border-space-line/80 bg-space-void/50 px-5 py-5 backdrop-blur-sm sm:px-8 lg:px-10"
      aria-label="Transmission status"
    >
      <div className="mx-auto flex max-w-[1680px] flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-[210px]">
          <span className="kicker">Message status</span>
          <p className="mt-2 font-display text-[16px] font-medium text-space-text">{active.label}</p>
          <p className="mt-1 font-mono text-[10px] tracking-[0.06em] text-space-dim">HELLO · 24 BYTES · AES-GCM SESSION</p>
        </div>

        <ol className="grid flex-1 grid-cols-5 gap-2 sm:gap-4 lg:max-w-[780px]" aria-label="Message phases">
          {phaseDefinitions.map((item, index) => {
            const done = index < activeIndex
            const current = item.id === phase
            return (
              <li key={item.id} className={`phase-node ${done ? 'phase-node--done' : ''} ${current ? 'phase-node--current' : ''}`}>
                <div className="flex items-center gap-2">
                  <span className="phase-node__dot">{item.number}</span>
                  <span className="hidden font-mono text-[10px] tracking-[0.06em] sm:inline">{item.shortLabel}</span>
                </div>
                <div className="phase-track mt-2.5">
                  <div className="phase-track__fill" style={{ width: done ? '100%' : current ? '52%' : '0%' }} />
                </div>
              </li>
            )
          })}
        </ol>

        <div className="flex items-center gap-2.5 font-mono text-[10px] tracking-[0.08em] lg:min-w-[170px] lg:justify-end">
          <span className="status-dot" style={{ color: delivered ? '#7fe0a6' : '#4fe3c7' }} />
          <span className="text-space-muted">{delivered ? 'INTEGRITY CONFIRMED' : 'AWAITING DELIVERY'}</span>
        </div>
      </div>
    </section>
  )
}
