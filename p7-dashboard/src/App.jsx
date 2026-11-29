import { useEffect, useState } from 'react'
import { usePlatform } from './platform/usePlatform'
import { useEuSpaceData } from './platform/useEuSpaceData'
import { ErrorBoundary } from './platform/ui'
import { OverviewPage } from './platform/OverviewPage'
import { InfrastructurePage } from './platform/InfrastructurePage'
import { TopologyPage } from './platform/TopologyPage'
import { ImportPage } from './platform/ImportPage'
import { AssessmentsPage } from './platform/AssessmentsPage'
import { EncryptionPage } from './platform/EncryptionPage'
import { JobsPage } from './platform/JobsPage'
import { MonitoringPage } from './platform/MonitoringPage'
import { BenchmarksPage } from './platform/BenchmarksPage'
import { ReportsPage } from './platform/ReportsPage'

const PAGES = [
  ['overview', 'Overview'],
  ['infrastructure', 'Infrastructure'],
  ['topology', 'Network topology'],
  ['assessments', 'Assessments'],
  ['encryption', 'Encryption'],
  ['jobs', 'Jobs'],
  ['monitoring', 'Monitoring & events'],
  ['benchmarks', 'Benchmarks'],
  ['reports', 'Reports'],
]
const PAGE_IDS = new Set([...PAGES.map(([id]) => id), 'import'])
const PAGE_ALIASES = {}

function Mark() {
  return (
    <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
      <circle cx="13" cy="13" r="11" fill="none" stroke="#FFC85C" strokeWidth="1.6" />
      <circle cx="13" cy="13" r="4" fill="#FF653F" />
    </svg>
  )
}

function readPage() {
  const raw = window.location.hash.replace(/^#\/?/, '')
  return PAGE_IDS.has(raw) ? raw : 'overview'
}

export default function App() {
  const platform = usePlatform()
  const euSpace = useEuSpaceData()
  const [page, setPage] = useState(readPage)

  useEffect(() => {
    const onHash = () => setPage(readPage())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  useEffect(() => {
    if ('scrollRestoration' in window.history) window.history.scrollRestoration = 'manual'
    window.scrollTo({ top: 0, behavior: 'auto' })
  }, [])

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => window.scrollTo({ top: 0, behavior: 'auto' }))
    return () => window.cancelAnimationFrame(frame)
  }, [page, platform.session?.run?.run_id])

  const navigate = (id) => {
    const next = PAGE_ALIASES[id] || id
    if (!PAGE_IDS.has(next)) return
    if (window.location.hash !== `#${next}`) window.location.hash = next
    setPage(next)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const selectRoute = (id) => {
    platform.setSelection({ kind: 'route', id })
    navigate('topology')
  }
  const selectDevice = (id) => {
    platform.setSelection({ kind: 'device', id })
    navigate('topology')
  }

  const offline = platform.connection === 'offline'
  const busy = platform.busy
  const statusLabel = offline ? 'Offline' : platform.connection === 'idle' ? 'Connecting' : busy ? 'Working' : 'Connected'
  const statusTone = offline ? '#FF653F' : busy ? '#FF9C6E' : '#FFC85C'

  return (
    <div className="relative min-h-screen text-space-text">
      <header className="sticky top-0 z-20 border-b border-space-line bg-space-abyss">
        <div className="mx-auto flex max-w-[1480px] flex-wrap items-center gap-x-5 gap-y-2 px-5 py-2.5 sm:px-8">
          <a href="/" className="flex shrink-0 items-center gap-2.5 text-[15px] font-semibold text-space-text">
            <Mark />OrbitalShield<span className="font-normal text-space-dim">Operations</span>
          </a>
          <nav className="order-3 min-w-0 w-full overflow-x-auto lg:order-none lg:w-auto" aria-label="Primary">
            <ul className="flex items-center gap-1 whitespace-nowrap">
              {PAGES.map(([id, label]) => (
                <li key={id}>
                  <a href={`#${id}`} aria-current={page === id ? 'page' : undefined}
                    onClick={(event) => { event.preventDefault(); navigate(id) }}
                    className={`inline-flex rounded-full px-2.5 py-1 text-[12px] transition-colors ${page === id ? 'bg-space-raised text-space-text' : 'text-space-muted hover:bg-space-raised/60 hover:text-space-text'}`}>
                    {label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
          <div className="ml-auto flex shrink-0 items-center gap-3">
            {platform.isDemo && <span className="rounded-full border border-space-gold/50 px-2 py-0.5 text-[10px] uppercase tracking-[0.12em] text-space-gold">Demo</span>}
            <span className="inline-flex items-center gap-2 text-[12px] text-space-muted">
              <span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ background: statusTone }} />
              {statusLabel}
            </span>
          </div>
        </div>
      </header>

      {(platform.error || offline) && (
        <div className="mx-auto max-w-[1480px] px-5 pt-4 sm:px-8" role="alert">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-space-coral/60 bg-space-coral/10 px-4 py-3">
            <p className="text-[13px] leading-relaxed text-space-text">
              <b className="font-semibold text-space-coral">{offline ? 'Backend unreachable.' : 'That operation failed.'}</b>{' '}
              {offline ? 'Start the FastAPI backend on 127.0.0.1:8000 and retry.' : platform.error}
            </p>
            <button type="button" className="btn" disabled={busy} onClick={() => platform.connect()}>{offline ? 'Retry connection' : 'Dismiss and retry'}</button>
          </div>
        </div>
      )}

      <main className="mx-auto max-w-[1480px] px-5 py-6 sm:px-8">
        <ErrorBoundary key={page}>
          {page === 'overview' && <OverviewPage platform={platform} navigate={navigate} selectRoute={selectRoute} euSpace={euSpace} />}
          {page === 'import' && <ImportPage platform={platform} navigate={navigate} />}
          {page === 'infrastructure' && <InfrastructurePage platform={platform} navigate={navigate} selectDevice={selectDevice} euSpace={euSpace} />}
          {page === 'topology' && <TopologyPage platform={platform} navigate={navigate} euSpace={euSpace} />}
          {page === 'assessments' && <AssessmentsPage platform={platform} navigate={navigate} selectRoute={selectRoute} />}
          {page === 'encryption' && <EncryptionPage platform={platform} navigate={navigate} selectRoute={selectRoute} />}
          {page === 'jobs' && <JobsPage platform={platform} navigate={navigate} selectRoute={selectRoute} />}
          {page === 'monitoring' && <MonitoringPage platform={platform} navigate={navigate} selectRoute={selectRoute} />}
          {page === 'benchmarks' && <BenchmarksPage />}
          {page === 'reports' && <ReportsPage platform={platform} navigate={navigate} euSpace={euSpace} />}
        </ErrorBoundary>
      </main>

      <footer className="mx-auto max-w-[1480px] px-5 pb-8 sm:px-8">
        <p className="border-t border-space-line pt-4 text-[11px] leading-relaxed text-space-dim">
          OrbitalShield lab · simulations are explicitly labeled. QKD is emulated in software; PQC uses ML-KEM-768 in the
          backend. Security states are shown only from backend evidence.
        </p>
      </footer>
    </div>
  )
}
