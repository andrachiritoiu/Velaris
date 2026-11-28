const stages = [
  ['imported', 'Import'], ['detected', 'Scan'], ['protected', 'Protect'], ['retested', 'Retest'],
  ['incident', 'Incident'], ['planned', 'Plan'], ['recovered', 'Recover'],
  ['validated', 'Verify'], ['reported', 'Report'],
]

export function TransmissionTimeline({ busy, result }) {
  const stage = result?.run.stage
  const activeIndex = stages.findIndex(([id]) => id === stage)
  const status = stage === 'reported' ? 'Report generated' : activeIndex >= 0 ? `${stages[activeIndex][1]} complete` : 'Ready to run'

  return (
    <section
      className="relative z-10 border-t border-space-line/80 bg-space-void/50 px-5 py-5 backdrop-blur-sm sm:px-8 lg:px-10"
      aria-label="Lab workflow status"
    >
      <div className="mx-auto flex max-w-[1680px] flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-[210px]">
          <span className="kicker">Lab workflow</span>
          <p className="mt-2 font-display text-[16px] font-medium text-space-text" role="status">
            {busy ? 'Running on the backend' : status}
          </p>
          {result && <p className="mt-1 break-all font-mono text-[10px] text-space-dim">Run {result.run.run_id}</p>}
        </div>

        <ol className="grid flex-1 grid-cols-3 gap-2 sm:gap-4 lg:max-w-[780px] lg:grid-cols-9" aria-label="Workflow stages">
          {stages.map(([id, name], index) => {
            const done = index <= activeIndex
            const current = id === stage
            return (
              <li key={id} aria-current={current ? 'step' : undefined} className={`phase-node ${done ? 'phase-node--done' : ''} ${current ? 'phase-node--current' : ''}`}>
                <span className="font-mono text-[10px] tracking-[0.06em]">{name}</span>
                <div className="phase-track mt-2.5">
                  <div className="phase-track__fill" style={{ width: done ? '100%' : '0%' }} />
                </div>
              </li>
            )
          })}
        </ol>

      </div>
    </section>
  )
}
