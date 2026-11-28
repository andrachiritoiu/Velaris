import { CryptoBenchmark } from '../components/CryptoBenchmark'

export function BenchmarksPage() {
  return (
    <div className="space-y-5">
      <header className="max-w-3xl">
        <h1 className="text-[28px] font-semibold leading-tight text-space-text">Measured cryptographic performance</h1>
        <p className="mt-1 text-[13px] leading-relaxed text-space-muted">
          Real local X25519/Ed25519 and ML-KEM-768/ML-DSA-65 operations through the same HKDF-SHA256 and AES-256-GCM
          path. Network figures are illustrative models, not measured satellite links. A benchmark is not a
          production-readiness or security claim.
        </p>
      </header>
      <CryptoBenchmark />
    </div>
  )
}
