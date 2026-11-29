import { STAGES } from './mission'

// Six-stage progress rail. Done stages are gold, the current one is ringed, later ones are quiet.
export function Stepper({ index }) {
  return (
    <ol className="relative flex min-w-0 items-center gap-1 overflow-x-auto py-1" aria-label="Mission progress">
      {STAGES.map((stage, i) => {
        const state = index < 0 ? 'todo' : i < index ? 'done' : i === index ? 'current' : 'todo'
        return (
          <li key={stage.id} className="flex shrink-0 items-center gap-1" aria-current={state === 'current' ? 'step' : undefined}>
            {i > 0 && <span aria-hidden="true" className={`h-px w-4 sm:w-8 ${i <= index ? 'bg-space-teal' : 'bg-space-edge'}`} />}
            <span className={`inline-flex items-center gap-2 rounded-full px-2.5 py-1 text-[13px] transition-colors duration-200 ${
              state === 'current' ? 'bg-space-edge text-space-text' : state === 'done' ? 'text-space-teal' : 'text-space-dim'}`}>
              <span aria-hidden="true" className={`grid h-[18px] w-[18px] place-items-center rounded-full border text-[10px] ${
                state === 'done' ? 'border-space-teal bg-space-teal text-space-abyss'
                  : state === 'current' ? 'border-space-coral' : 'border-space-edge'}`}>
                {state === 'done' ? (
                  <svg width="10" height="10" viewBox="0 0 10 10"><path d="M2 5.2 4.2 7.4 8 3" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
                ) : state === 'current' ? <span className="h-2 w-2 rounded-full bg-space-coral" /> : null}
              </span>
              {stage.label}
              <span className="sr-only">{state === 'done' ? ' (done)' : state === 'current' ? ' (current)' : ''}</span>
            </span>
          </li>
        )
      })}
    </ol>
  )
}
