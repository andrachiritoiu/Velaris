import { useMemo, useState } from 'react'
import { EmptyState, JobPanel, SearchField, Section, SelectField, useElapsed } from './ui'

const TYPE_LABEL = {
  assessment: 'Assessment', protection: 'Protection', incident: 'Incident', recovery: 'Recovery',
  validation: 'Validation', report: 'Report',
}

const fmtTime = (value) => (value ? new Date(value).toLocaleString() : '—')
const duration = (job) => {
  if (!job.completedAt) return '—'
  const seconds = (new Date(job.completedAt).getTime() - new Date(job.startedAt).getTime()) / 1000
  return seconds < 60 ? `${seconds.toFixed(seconds < 10 ? 1 : 0)}s` : `${Math.floor(seconds / 60)}m ${String(Math.floor(seconds % 60)).padStart(2, '0')}s`
}

function RunningElapsed({ job }) {
  const elapsed = useElapsed(job.startedAt, job.status === 'running')
  return <span>{elapsed || '—'}</span>
}

export function JobsPage({ platform, navigate, selectRoute }) {
  const { allJobs } = platform
  const [query, setQuery] = useState('')
  const [type, setType] = useState('all')
  const [status, setStatus] = useState('all')
  const [selected, setSelected] = useState(null)

  const filtered = useMemo(() => allJobs.filter((job) => {
    if (type !== 'all' && job.type !== type) return false
    if (status !== 'all' && job.status !== status) return false
    const text = `${job.label} ${job.connectionId || ''} ${job.runId || ''} ${job.type}`.toLowerCase()
    return !query || text.includes(query.toLowerCase())
  }), [allJobs, type, status, query])

  const selectedJob = selected ? allJobs.find((job) => job.id === selected) : null
  const currentRun = platform.runId

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight text-space-text">Assessment, remediation and recovery executions</h1>
          <p className="mt-1 text-[13px] text-space-muted">Operations run synchronously on the existing backend. Each job below is a real request tracked by the platform; the backend does not expose a separate job queue.</p>
        </div>
        <button type="button" className="btn" onClick={() => navigate('topology')}>Open topology</button>
      </header>

      {!allJobs.length ? (
        <EmptyState
          title="No jobs yet"
          body="Run an assessment, protection or recovery operation from the network topology. Each execution is tracked here with its real phases and status."
          action={<button type="button" className="btn btn--primary" onClick={() => navigate('topology')}>Open topology</button>}
        />
      ) : (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_400px]">
          <Section title="Execution history" hint="Browser-tracked history across imported runs. Backend evidence remains the source of truth.">
            <div className="mb-3 grid gap-2 sm:grid-cols-4">
              <div className="sm:col-span-2"><SearchField value={query} onChange={setQuery} placeholder="Search job, connection or run" label="Search jobs" /></div>
              <SelectField label="Job type" value={type} onChange={setType} options={[['all', 'All types'], ...Object.entries(TYPE_LABEL)]} />
              <SelectField label="Job status" value={status} onChange={setStatus} options={[['all', 'All statuses'], ['running', 'Running'], ['completed', 'Completed'], ['failed', 'Failed']]} />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] border-collapse text-left text-[12px]">
                <thead>
                  <tr className="border-b border-space-line text-[10px] uppercase tracking-[0.08em] text-space-dim">
                    <th scope="col" className="py-2 pr-3 font-medium">Job</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Type</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Connection</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Run</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Status</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Started</th>
                    <th scope="col" className="py-2 font-medium">Duration</th>
                  </tr>
                </thead>
                <tbody className="text-space-muted">
                  {filtered.map((job) => (
                    <tr key={`${job.runId}-${job.id}`} className={`cursor-pointer border-b border-space-line/60 hover:bg-space-raised/60 ${selected === job.id ? 'bg-space-raised' : ''}`}
                      onClick={() => setSelected(job.id)}>
                      <td className="py-2.5 pr-3 text-space-text">{job.label}</td>
                      <td className="py-2.5 pr-3">{TYPE_LABEL[job.type] || job.type}</td>
                      <td className="py-2.5 pr-3 font-mono text-[10px]">{job.connectionId || '—'}</td>
                      <td className="py-2.5 pr-3 font-mono text-[10px]">{job.runId === currentRun ? 'current' : job.runId?.slice(0, 8) || '—'}</td>
                      <td className="py-2.5 pr-3"><span className={job.status === 'failed' ? 'text-space-coral' : job.status === 'running' ? 'text-space-sky' : 'text-space-teal'}>{job.status}</span></td>
                      <td className="py-2.5 pr-3">{fmtTime(job.startedAt)}</td>
                      <td className="py-2.5">{job.status === 'running' ? <RunningElapsed job={job} /> : duration(job)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!filtered.length && <p className="mt-3 text-[13px] text-space-dim">No jobs match these filters.</p>}
          </Section>

          <aside className="panel p-5" aria-label="Job details">
            {!selectedJob ? (
              <div>
                <h2 className="text-[17px] font-semibold text-space-text">Select a job</h2>
                <p className="mt-2 text-[13px] leading-relaxed text-space-muted">Inspect the phases that actually executed, the run it belongs to and any error returned by the backend.</p>
              </div>
            ) : (
              <div className="space-y-3">
                <JobPanel job={selectedJob} />
                <div className="rounded-lg border border-space-line bg-space-panel px-3 py-2.5 text-[12px] text-space-muted">
                  <p><span className="text-space-dim">Run</span> <span className="font-mono text-[11px] text-space-text">{selectedJob.runId}</span></p>
                  {selectedJob.connectionId && <p className="mt-1"><span className="text-space-dim">Connection</span> <span className="font-mono text-[11px] text-space-text">{selectedJob.connectionId}</span></p>}
                </div>
                {selectedJob.connectionId && selectedJob.runId === currentRun && (
                  <button type="button" className="btn w-full" onClick={() => selectRoute(selectedJob.connectionId)}>Open connection in topology</button>
                )}
                {selectedJob.runId !== currentRun && <p className="text-[11px] leading-relaxed text-space-dim">This job belongs to a run that is not loaded in the current session. Its summary is retained; the backend still holds the run evidence.</p>}
              </div>
            )}
          </aside>
        </div>
      )}
    </div>
  )
}
