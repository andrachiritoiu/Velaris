import { StrictMode, lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import { migrateStoredKeys } from './lib/storageMigration'

migrateStoredKeys()

// Two surfaces share one Vite app: the marketing landing page at `/` and the lab console at `/console`.
const App = lazy(() => import('./App'))
const Landing = lazy(() => import('./landing/Landing'))
const isConsole = window.location.pathname.replace(/\/+$/, '').startsWith('/console')

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Suspense fallback={null}>{isConsole ? <App /> : <Landing />}</Suspense>
  </StrictMode>,
)
