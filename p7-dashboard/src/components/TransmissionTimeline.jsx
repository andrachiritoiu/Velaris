// Bottom bar: the backend run's workflow stage (GET /api/runs/{run_id}).
export function TransmissionTimeline({ stages, stage, status, online }) {
  const activeIndex = stages.findIndex((item) => item.id === stage)
  const active = stages[activeIndex]
  const finished = stage === stages[stages.length - 1].id

  return (
    <section
      className="relative z-10 border-t border-space-line/80 bg-space-void/50 px-5 py-5 backdrop-blur-sm sm:px-8 lg:px-10"
      aria-label="Workflow status"
    >
      <div className="mx-auto flex max-w-[1680px] flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-[210px]">
          <span className="kicker">Workflow stage</span>
          <p className="mt-2 font-display text-[16px] font-medium text-space-text">{online && active ? active.label : 'No live run'}</p>
          <p className="mt-1 font-mono text-[10px] tracking-[0.06em] text-space-dim">DETECT → PROTECT → RECOVER → VALIDATE</p>
        </div>

        <ol className="grid flex-1 gap-2 sm:gap-3 lg:max-w-[980px]" style={{ gridTemplateColumns: `repeat(${stages.length}, minmax(0, 1fr))` }} aria-label="Workflow stages">
          {stages.map((item, index) => {
            const done = online && index <= activeIndex
            const current = online && index === activeIndex + 1 && status !== 'failed'
            return (
              <li key={item.id} className={`phase-node ${done ? 'phase-node--done' : ''} ${current ? 'phase-node--current' : ''}`}>
                <div className="flex items-center gap-2">
                  <span className="phase-node__dot">{item.number}</span>
                  <span className="hidden font-mono text-[10px] tracking-[0.06em] xl:inline">{item.shortLabel}</span>
                </div>
                <div className="phase-track mt-2.5">
                  <div className="phase-track__fill" style={{ width: done ? '100%' : current ? '20%' : '0%' }} />
                </div>
              </li>
            )
          })}
        </ol>

        <div className="flex items-center gap-2.5 font-mono text-[10px] tracking-[0.08em] lg:min-w-[170px] lg:justify-end">
          <span className="status-dot" style={{ color: !online ? '#ff7a6b' : finished ? '#7fe0a6' : '#4fe3c7' }} />
          <span className="text-space-muted">{!online ? 'BACKEND OFFLINE' : finished ? 'REPORT READY' : `STATUS ${String(status || 'pending').toUpperCase()}`}</span>
        </div>
      </div>
    </section>
  )
}
