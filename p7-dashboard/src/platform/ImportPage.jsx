import { useRef, useState } from 'react'
import { parseTopologyJson, validateTopology } from './topologyValidation'
import { EmptyState, Section } from './ui'
import demoTopology from '../../../fixtures/topology_p1_demo.json'

function downloadDemo() {
  const blob = new Blob([JSON.stringify(demoTopology, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = 'orbitalshield-demo-topology.json'
  anchor.click()
  URL.revokeObjectURL(url)
}

export function ImportPage({ platform, navigate }) {
  const [mode, setMode] = useState('upload')
  const [text, setText] = useState('')
  const [fileName, setFileName] = useState('')
  const [result, setResult] = useState(null)
  const [parseError, setParseError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [importing, setImporting] = useState(false)
  const [importError, setImportError] = useState('')
  const fileRef = useRef(null)

  const inspect = (rawText) => {
    setImportError('')
    setParseError('')
    const parsed = parseTopologyJson(rawText)
    if (parsed.error) {
      setResult(null)
      setParseError(parsed.error)
      return
    }
    setResult(validateTopology(parsed.value))
  }

  const readFile = async (file) => {
    if (!file) return
    setFileName(file.name)
    setMode('paste')
    try {
      const content = await file.text()
      setText(content)
      inspect(content)
    } catch (problem) {
      setParseError(`Could not read the file: ${problem.message}`)
    }
  }

  const onDrop = (event) => {
    event.preventDefault()
    setDragging(false)
    const file = event.dataTransfer.files?.[0]
    if (file) readFile(file)
  }

  const confirm = async () => {
    if (!result?.ok || !result.topology) return
    setImporting(true)
    setImportError('')
    const imported = await platform.importTopology(result.topology)
    setImporting(false)
    if (imported) {
      navigate('topology')
    } else {
      setImportError(platform.operationError || 'The backend did not accept this infrastructure.')
    }
  }

  const loadDemo = async () => {
    setImporting(true)
    setImportError('')
    const imported = await platform.loadDemo()
    setImporting(false)
    if (imported) navigate('topology')
    else setImportError(platform.operationError || 'The demo network could not be loaded.')
  }

  return (
    <div className="space-y-5">
      <header className="max-w-3xl">
        <h1 className="text-[30px] font-semibold leading-tight text-space-text">Import your satellite network</h1>
        <p className="mt-2 text-[14px] leading-relaxed text-space-muted">
          The platform imports an infrastructure document using the existing P1 topology contract: satellites,
          gateways, terminals, clients, routes, failure domains, key providers and security policies. Nothing is
          assessed until you run a security assessment on the network topology.
        </p>
      </header>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        <Section
          title="Configuration source"
          hint="Upload a JSON file, drop one here, or paste the document. The backend contract is validated before anything is stored."
          actions={<button type="button" className="btn" onClick={downloadDemo}>Download example JSON</button>}
        >
          <div className="mb-4 inline-flex rounded-full border border-space-edge p-0.5" role="group" aria-label="Import method">
            {[['upload', 'Upload file'], ['paste', 'Paste JSON']].map(([id, label]) => (
              <button key={id} type="button" aria-pressed={mode === id} onClick={() => setMode(id)}
                className={`rounded-full px-3.5 py-1 text-[13px] transition-colors duration-150 ${mode === id ? 'bg-space-teal text-space-abyss' : 'text-space-muted hover:text-space-text'}`}>
                {label}
              </button>
            ))}
          </div>

          {mode === 'upload' ? (
            <div
              onDragOver={(event) => { event.preventDefault(); setDragging(true) }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              className={`rounded-xl border border-dashed px-5 py-10 text-center transition-colors ${dragging ? 'border-space-sky bg-space-sky/10' : 'border-space-edge bg-space-panel/50'}`}
            >
              <p className="text-[15px] text-space-text">Drop an infrastructure JSON file here</p>
              <p className="mt-1 text-[12px] text-space-dim">or choose a file from your machine. The file is read locally and only the validated topology is sent to the backend.</p>
              <input ref={fileRef} type="file" accept="application/json,.json" className="sr-only"
                onChange={(event) => readFile(event.target.files?.[0])} />
              <button type="button" className="btn btn--primary mt-4" onClick={() => fileRef.current?.click()}>Choose JSON file</button>
              {fileName && <p className="mt-3 text-[12px] text-space-muted">Selected: {fileName}</p>}
            </div>
          ) : (
            <div>
              <label htmlFor="topology-json" className="block text-[12px] text-space-dim">Paste the infrastructure JSON document</label>
              <textarea id="topology-json" value={text} rows={16} spellCheck={false}
                onChange={(event) => { setText(event.target.value); if (event.target.value.trim()) inspect(event.target.value); else { setResult(null); setParseError('') } }}
                placeholder={'{\n  "topology_version": "custom-001",\n  "satellites": [...],\n  "gateways": [...],\n  "terminals": [...],\n  "clients": [...],\n  "routes": [...],\n  "failure_domains": [...],\n  "key_providers": [...],\n  "security_policies": [...]\n}'}
                className="mt-2 w-full rounded-xl border border-space-edge bg-space-void px-3 py-2 font-mono text-[12px] leading-5 text-space-text placeholder:text-space-dim focus:border-space-sky focus:outline-none" />
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button type="button" className="btn" onClick={() => { setText(''); setResult(null); setParseError(''); setFileName('') }}>Clear</button>
                <button type="button" className="btn" disabled={!text.trim()} onClick={() => inspect(text)}>Validate</button>
              </div>
            </div>
          )}

          <div className="mt-5 flex flex-wrap items-center gap-2.5 border-t border-space-line pt-4">
            <button type="button" className="btn" disabled={importing} onClick={loadDemo}>
              {importing ? 'Working…' : 'Load demo infrastructure'}
            </button>
            <p className="text-[11px] text-space-dim">The demo is a fictional CASSINI lab network. It is labeled as demo everywhere it appears.</p>
          </div>

          {(parseError || result) && (
            <div className="mt-5 space-y-4" aria-live="polite">
              {parseError && <p className="rounded-lg border border-space-coral/60 bg-space-coral/10 px-3 py-2 text-[12px] text-space-coral">{parseError}</p>}
              {result?.errors?.length > 0 && (
                <div className="rounded-lg border border-space-coral/60 bg-space-coral/10 px-3 py-2">
                  <p className="text-[12px] font-medium text-space-coral">This document cannot be imported ({result.errors.length} error{result.errors.length === 1 ? '' : 's'}).</p>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[12px] leading-relaxed text-space-muted">
                    {result.errors.slice(0, 12).map((error) => <li key={error}>{error}</li>)}
                  </ul>
                </div>
              )}
              {result?.warnings?.length > 0 && (
                <div className="rounded-lg border border-space-gold/50 bg-space-gold/10 px-3 py-2">
                  <p className="text-[12px] font-medium text-space-gold">Warnings</p>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[12px] leading-relaxed text-space-muted">
                    {result.warnings.slice(0, 8).map((warning) => <li key={warning}>{warning}</li>)}
                  </ul>
                </div>
              )}
              {result?.ok && (
                <div className="rounded-xl border border-space-edge bg-space-panel p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[14px] font-medium text-space-text">Ready to import</p>
                    <span className="font-mono text-[11px] text-space-dim">{result.preview.version}</span>
                  </div>
                  <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-1 border-y border-space-line py-2 text-[12px] sm:grid-cols-4">
                    {[['Satellites', result.preview.satellites], ['Gateways', result.preview.gateways], ['Terminals', result.preview.terminals], ['Clients', result.preview.clients], ['Routes', result.preview.routes], ['Failure domains', result.preview.failureDomains], ['Key providers', result.preview.keyProviders], ['Policies', result.preview.policies]].map(([label, value]) => (
                      <div key={label} className="flex items-baseline justify-between gap-3 border-b border-space-line/60 py-1.5">
                        <dt className="text-space-dim">{label}</dt>
                        <dd className="font-medium text-space-text">{value}</dd>
                      </div>
                    ))}
                  </dl>
                  <div className="mt-4 flex flex-wrap items-center gap-2.5">
                    <button type="button" className="btn btn--primary" disabled={importing} onClick={confirm}>
                      {importing ? 'Importing…' : 'Confirm import'}
                    </button>
                    <p className="text-[11px] text-space-dim">Importing replaces the active run and starts a new topology version.</p>
                  </div>
                  {importError && <p className="mt-3 text-[12px] text-space-coral">{importError}</p>}
                </div>
              )}
            </div>
          )}
        </Section>

        <div className="space-y-5">
          <Section title="Contract" hint="The importer uses the backend's existing topology schema, not a new format.">
            <div className="space-y-2 text-[12px] leading-relaxed text-space-muted">
              <p><b className="text-space-text">Required top-level keys</b></p>
              <p className="font-mono text-[11px] leading-5 text-space-dim">topology_version · satellites · gateways · terminals · clients · routes · failure_domains · key_providers · security_policies</p>
              <p>Routes reference existing satellite, gateway, terminal and client identifiers. Unknown references are rejected before import.</p>
              <p>Declared encryption and key material are configuration claims. They remain <b className="text-space-text">unverified</b> until the assessment observes them.</p>
            </div>
            <details className="mt-4 border-t border-space-line pt-3 text-[12px] text-space-muted">
              <summary className="cursor-pointer text-space-text">Supported values</summary>
              <ul className="mt-2 space-y-1 leading-5">
                <li>status: available · unavailable · quarantined · unknown</li>
                <li>encryption: plaintext · aes_256_gcm · unknown</li>
                <li>security_status: UNVERIFIED · VERIFIED · FAILED</li>
                <li>key source: qkd_emulated · pqc</li>
              </ul>
            </details>
          </Section>
          {platform.session ? (
            <Section title="Active network" hint="A confirmed import replaces the run used by every workspace.">
              <p className="text-[12px] leading-relaxed text-space-muted">
                {platform.isDemo ? 'Demo network' : 'Imported infrastructure'} · {platform.session.topology.satellites.length} satellites · {platform.session.topology.gateways.length} gateways · {platform.session.topology.routes.length} connections
              </p>
              <p className="mt-1 break-words font-mono text-[10px] text-space-dim">{platform.session.topology.topology_version}</p>
              <p className="mt-2 text-[12px] leading-relaxed text-space-muted">Current stage: {platform.session.run.stage}. Importing a new document starts a new run; earlier assessments and sessions remain in the backend but are no longer on screen.</p>
              <button type="button" className="btn mt-3" onClick={() => navigate('topology')}>Open current topology</button>
            </Section>
          ) : (
            <EmptyState
              title="No infrastructure imported"
              body="The overview, topology, assessment and encryption pages stay empty until an infrastructure document is confirmed."
              action={<button type="button" className="btn" onClick={downloadDemo}>Download example</button>}
            />
          )}
        </div>
      </div>
    </div>
  )
}
