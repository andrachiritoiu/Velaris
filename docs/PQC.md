# P4 — Post-Quantum Cryptography (PQC)

> **Status:** P4-01 through P4-04 and P4-06 through P4-12 are complete
> on Windows. P4-05 was folded into P4-06 (`authentication.py`). P4-08
> implements P5's real `KeyProvider` contract; P4-10 validates authorized
> QKD-to-PQC fallback through P5's KeyManager/bridge and P6's real
> AES-256-GCM; P4-11 adds security regression coverage; P4-11.1 binds
> sessions/keys to `link_id`; P4-12 benchmarks the subsystem and finalizes
> this documentation. Section 26 records the 2026-11-28 cross-team
> integration status reported by P1. Network transport remains out of
> scope for P4.

## 1. Purpose of the P4 module

P4 owns the post-quantum cryptography layer of **OrbitalShield — C3-ORBIT**,
a Quantum-Safe Satellite Security & Continuity Platform built for the
CASSINI Hackathon.

Planned scope:

- ML-KEM-768 key encapsulation (FIPS 203).
- ML-DSA-65 digital signatures (FIPS 204).
- HKDF-SHA256 session key derivation (RFC 5869).
- Authenticated key establishment.
- PQC session management.
- Integration with the P5 QKD and key-management module.
- Integration with the P6 AES-256-GCM communication module.
- Cryptographic testing, benchmarking, and documentation.

This is a hackathon proof of concept, not a production-certified
cryptographic system. QKD is emulated by P5; this environment does not
provide physical quantum key distribution.

## 2. Current repository structure

After P4-12:

```text
fmi-space-project/
├── .gitignore
├── README.md
├── requirements.txt
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   └── security/
│   │       ├── __init__.py
│   │       ├── pqc.py                # reusable ML-KEM-768 provider
│   │       ├── key_derivation.py     # HKDF-SHA256 session keys
│   │       ├── authentication.py     # ML-DSA-65 + trust store
│   │       ├── handshake.py          # authenticated key establishment
│   │       ├── session.py            # session lifecycle manager
│   │       ├── pqc_provider.py       # P5 KeyProvider integration
│   │       └── communication_adapter.py  # P4-side TX/RX key access
│   └── tests/
│       ├── conftest.py               # backend import path for pytest
│       ├── test_ml_kem_smoke.py      # P4-02 library-level tests
│       ├── test_pqc.py               # P4-03 provider tests
│       ├── test_key_derivation.py    # P4-04 HKDF tests
│       ├── test_handshake.py         # P4-06 handshake tests
│       ├── test_session.py           # P4-07 session tests
│       ├── test_pqc_provider.py      # P4-08 P5 integration tests
│       ├── test_pqc_communication.py # P4-09 communication tests
│       ├── test_pqc_fallback.py      # P4-10 QKD-to-PQC fallback tests
│       ├── test_authentication.py    # P4-11 ML-DSA-65 security tests
│       └── test_pqc_benchmark.py     # P4-12 benchmark schema tests
├── benchmarks/
│   ├── pqc_benchmark.py              # reproducible benchmark harness
│   └── results/
│       └── pqc_benchmark.json        # machine-readable results
├── docs/
│   └── PQC.md                        # this document
└── scripts/
    ├── check_pqc_environment.py      # environment verification
    └── ml_kem_smoke_test.py          # provider-based demonstration
```

No PQC implementation existed in the repository before P4-01. No team
module outside the P4 workstream was modified.

## 3. Supported operating systems

| OS | Status |
| --- | --- |
| Windows 11 Pro x64 (10.0.26300) | **Verified** with PowerShell 5.1 and Git Bash |
| Linux / macOS | Expected to work with the same Python packages and a C toolchain, but **not verified** by P4-01 |

## 4. Required Python version

- **Recommended:** CPython **3.12**, 64-bit (verified with **3.12.8**).
- **Minimum:** Python **3.10** (declared requirement of `liboqs-python` 0.16.0.2).
- Python 3.13 was not verified for this workstream.

On this Windows machine, a bare `python` can resolve to the MSYS2
interpreter (`C:\msys64\mingw64\bin\python.exe`), which has no `pip`.
Always use the virtual environment's interpreter or the `py -3.12`
launcher.

## 5. Selected cryptographic libraries and versions

| Component | Version | Origin |
| --- | --- | --- |
| `liboqs-python` | **0.16.0.2** | Official Open Quantum Safe Python bindings, PyPI package `liboqs-python` (Home-page: `https://github.com/open-quantum-safe/liboqs-python`) |
| `liboqs` (native library) | **0.16.0** | Built from the official Open Quantum Safe source tag `0.16.0` (`https://github.com/open-quantum-safe/liboqs`) |
| `cryptography` | **50.0.2** | PyCA, `https://github.com/pyca/cryptography` |
| `pytest` | **9.2.0** | `https://docs.pytest.org/` |

Transitive dependencies resolved by pip: `cffi` 2.1.1, `pycparser` 3.12,
`colorama` 0.4.6, `iniconfig` 2.3.1, `packaging` 26.4, `pluggy` 1.7.0,
`Pygments` 2.21.0.

Library split:

- **ML-KEM-768 and ML-DSA-65** come from the official liboqs bindings.
  The installed `cryptography` 50.0.2 build does not expose ML-KEM/ML-DSA
  primitives, so it is not used for PQC algorithms.
- **HKDF-SHA256 and AES-256-GCM** come from `cryptography`, which is the
  same library P6 uses for the AES-256-GCM communication module.

Do not implement cryptographic algorithms from scratch and do not install
unverified PyPI packages named `oqs`.

## 6. Native prerequisites

`liboqs-python` is a thin ctypes wrapper; it needs the native `liboqs`
shared library.

| Requirement | Verified value on the P4 development machine |
| --- | --- |
| Git | 2.47.1 (used by the wrapper's first-run build) |
| CMake | 4.0.1 |
| Ninja | 1.12.1 |
| C compiler | MSYS2 MinGW-w64 GCC 15.1.0 |
| Visual Studio 2022 | Installed but incomplete (`isComplete: false`); its CMake generator was unusable here |
| DLL dependencies of `liboqs.dll` | Only `ADVAPI32.dll`, `KERNEL32.dll`, `msvcrt.dll` |

The wrapper builds liboqs with
`-DBUILD_SHARED_LIBS=ON -DOQS_BUILD_ONLY_LIB=ON` and, on Windows, adds
`-DCMAKE_WINDOWS_EXPORT_ALL_SYMBOLS=TRUE` automatically.

The native library is installed into `%USERPROFILE%\_oqs` (default of the
wrapper) with `liboqs.dll` under `%USERPROFILE%\_oqs\bin`. It is a
per-machine artifact and is **not committed to the repository**.

## 7. Exact environment setup commands (Windows PowerShell)

```powershell
cd C:\Users\chiri\OneDrive\Desktop\Cassini\fmi-space-project
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

If script execution is blocked by policy:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

The virtual environment lives in `.venv\` and is excluded by `.gitignore`.
Nothing is installed globally.

## 8. Dependency installation commands

```powershell
python -m pip install -r requirements.txt
```

`requirements.txt` pins the direct P4 dependencies to the versions that
were actually verified. Do not loosen these pins without re-running the
verification script.

## 9. One-time native liboqs build

On the **first** `import oqs`, `liboqs-python` downloads and builds
liboqs 0.16.0 automatically. This requires network access, Git, CMake, and
a working C compiler.

On the P4 development machine the Visual Studio installation is
incomplete, and CMake's default generator failed (`nmake` not found).
The reproducible workaround is to force CMake's Ninja generator and the
MSYS2 GCC toolchain for that first import:

```powershell
$env:CMAKE_GENERATOR = "Ninja"
$env:CC  = "C:\msys64\mingw64\bin\gcc.exe"
$env:CXX = "C:\msys64\mingw64\bin\g++.exe"
python -c "import oqs; print(oqs.oqs_python_version(), oqs.oqs_version())"
Remove-Item Env:CMAKE_GENERATOR, Env:CC, Env:CXX
```

This is a one-time step per user/machine. It installs the native library
into `%USERPROFILE%\_oqs`; it does not require administrator rights and
does not modify system-wide environment variables.

Alternative on machines with a **complete** Visual Studio 2022
"Desktop development with C++" workload:

```powershell
$env:CMAKE_GENERATOR = "Visual Studio 17 2022"
$env:CMAKE_GENERATOR_PLATFORM = "x64"
python -c "import oqs"
Remove-Item Env:CMAKE_GENERATOR, Env:CMAKE_GENERATOR_PLATFORM
```

To relocate the native library, set `OQS_INSTALL_PATH` before building
and before every run, and ensure `%OQS_INSTALL_PATH%\bin` is reachable.
The default `%USERPROFILE%\_oqs` needs no configuration.

## 10. Environment verification commands

With the virtual environment active:

```powershell
python scripts\check_pqc_environment.py
```

Actual recorded output on the P4 development machine (2026-11-28):

```text
liboqs-python faulthandler is disabled
[PASS] Python environment: Python 3.12.8 on Windows AMD64 (venv); requires >= 3.10
[PASS] PQC library import: liboqs-python 0.16.0.2, native liboqs 0.16.0
[PASS] ML-KEM-768 available: listed by oqs.get_enabled_kem_mechanisms()
[PASS] ML-DSA-65 available: listed by oqs.get_enabled_sig_mechanisms()
[PASS] HKDF-SHA256 available: cryptography 50.0.2; RFC 5869 derivation returned 32 bytes
[PASS] AES-GCM available: cryptography 50.0.2; AES-256-GCM encrypt/decrypt roundtrip succeeded
[PASS] pytest available: pytest 9.2.0

P4 environment validation: READY
```

Exit code: `0`.

The `liboqs-python faulthandler is disabled` line is an informational
message from the wrapper, not an error.

Exit-code contract of the script:

| Exit code | Meaning |
| --- | --- |
| `0` | All checks pass — `READY` |
| `1` | A mandatory capability is unavailable — `NOT READY` |
| `2` | Only preferred capabilities are unavailable — `PARTIAL` |

Mandatory: Python, liboqs import, ML-KEM-768, HKDF-SHA256, AES-256-GCM,
pytest. Preferred: ML-DSA-65 (required by the P4 roadmap; its absence is
reported but does not produce exit code 1).

The script performs capability checks only; the full ML-KEM key
establishment smoke test belongs to P4-02. It does not print or persist
keys or secrets.

## 11. Actual algorithm availability

As measured by `scripts/check_pqc_environment.py`:

| Capability | Status | Source |
| --- | --- | --- |
| ML-KEM-768 (FIPS 203) | **Available** | liboqs 0.16.0, mechanism `ML-KEM-768` |
| ML-DSA-65 (FIPS 204) | **Available** | liboqs 0.16.0, mechanism `ML-DSA-65` |
| HKDF-SHA256 (RFC 5869) | **Available** | `cryptography` 50.0.2 |
| AES-256-GCM | **Available** | `cryptography` 50.0.2 |
| pytest | **Available** | pytest 9.2.0 |

## 12. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `No oqs shared libraries found` | Native liboqs is missing or the first-run build failed | Re-run the one-time build commands in section 9 and read the CMake output above the error |
| `'nmake' ... no such file or directory`, `CMAKE_C_COMPILER not set` | CMake selected the NMake generator without a Visual Studio environment | Set `CMAKE_GENERATOR=Ninja` plus `CC`/`CXX` as in section 9 |
| `could not find any instance of Visual Studio` | Visual Studio installation is incomplete (the case on this machine) | Use the Ninja + GCC route, or install the "Desktop development with C++" workload |
| `No module named pip` | `python` resolves to the MSYS2 interpreter | Use `py -3.12` or the `.venv\Scripts\python.exe` interpreter |
| `... cannot be loaded because running scripts is disabled` | PowerShell execution policy | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` |
| `ModuleNotFoundError: No module named 'oqs'` | Dependencies installed into a different interpreter | Activate `.venv` and confirm `python -c "import sys; print(sys.executable)"` points at `.venv` |
| Build succeeds but `liboqs.dll` is not found at run time | Custom `OQS_INSTALL_PATH` without `bin` on the DLL search path | Use the default `%USERPROFILE%\_oqs`, or add `%OQS_INSTALL_PATH%\bin` to `PATH` |
| First import hangs or fails while cloning | No network access to GitHub | Build liboqs manually from the official `0.16.0` tag and install it into `%USERPROFILE%\_oqs` |

Never disable pip dependency verification, signature checks, or security
controls to make an installation succeed.

## 13. Known limitations

- Verified on Windows 11 x64 only; Linux/macOS are unverified.
- The native liboqs build is per-machine and not reproducible from the
  repository alone without a C toolchain and network access on first run.
- liboqs is a research/prototype library; it is not a FIPS-certified
  cryptographic module. FIPS 203/204 describe the algorithms, not a
  certification of this build.
- liboqs 0.16.0 exposes many non-NIST algorithms (Classic McEliece, HQC,
  FrodoKEM, Falcon, SLH-DSA, etc.). OrbitalShield flows must use only the
  NIST-standardized ML-KEM and ML-DSA mechanisms.
- `cryptography` 50.0.2 does not expose ML-KEM/ML-DSA in this build; PQC
  operations therefore depend on liboqs.
- ML-DSA-65 signing/verification, an authenticated handshake, and the
  P4-07 session manager now exist. AES-GCM payload encryption, QKD
  integration, and network transport are still pending.
- QKD is emulated by P5. No physical quantum key distribution is present.
- The project is a hackathon proof of concept, not a production-certified
  cryptographic system.

## 14. Integration requirements for P1, P5, and P6

**P1 — Backend & Tech Lead**

- The P4 package is `backend/app/security/` with `__init__.py` markers.
  P1 owns the final backend architecture; if P1 adopts `pyproject.toml` or
  a different layout, `requirements.txt` and the import paths must be
  migrated together.
- `.venv/` is machine-local and must never be committed.
- P4 pins `cryptography==50.0.2`, `liboqs-python==0.16.0.2`, and
  `pytest==9.2.0`; coordinate before changing these shared versions.

**P5 — QKD & Key Management**

- P5 owns the QKD emulator, key pool, key availability, policies, and
  fallback orchestration. P4 must not duplicate that logic.
- P4's ML-KEM key establishment produces its own shared secret; any
  combination with P5-emulated QKD key material must go through an agreed
  HKDF input layout (IKM ordering, salt, `info`) defined jointly before
  implementation.
- P4 needs a stable interface for obtaining QKD key material and for
  reporting key availability/policy decisions.

**P6 — Cybersecurity & Simulation**

- P6 owns AES-256-GCM encryption, communication emulators, traffic
  analysis, anti-replay, and independent validation.
- P4 will hand P6 256-bit session keys derived with HKDF-SHA256; P4 does
  not perform bulk encryption.
- Agree on nonce construction/uniqueness, AAD contents, and key rotation
  rules. Never reuse a nonce with the same key.
- P6's `cryptography` version must stay compatible with the pinned 50.0.2.

## 15. P4-02 — ML-KEM-768 Smoke Test

**Status: complete (2026-11-28).** This section describes a functional
key-establishment smoke test. It is not an authenticated protocol.

### 15.1 What ML-KEM does

ML-KEM (Module-Lattice-Based Key-Encapsulation Mechanism, FIPS 203) lets
two parties agree on a 32-byte symmetric key over an insecure channel
without transmitting that key. ML-KEM-768 is the NIST security category 3
parameter set used by OrbitalShield.

### 15.2 Key establishment is not payload encryption

ML-KEM outputs a fixed-size shared secret plus a KEM ciphertext that
carries the encapsulated key material. It does **not** encrypt application
data, files, or messages. OrbitalShield uses the ML-KEM shared secret as
input to HKDF-SHA256 and then AES-256-GCM (P6) for payload confidentiality
and integrity. The 1088-byte KEM ciphertext must never be confused with
AES-GCM ciphertext.

### 15.3 Sender and receiver responsibilities

- **Receiver:** generates the key pair, keeps the decapsulation (private)
  key local, publishes only the encapsulation (public) key, and
  decapsulates the received KEM ciphertext.
- **Sender:** obtains the receiver's public key, encapsulates a fresh
  secret, keeps its copy of the shared secret, and transmits only the KEM
  ciphertext.

The smoke test uses two independent `oqs.KeyEncapsulation` contexts in one
local process. Separate network services are not required yet.

### 15.4 Workflow

```text
Receiver                                    Sender
   | generate_keypair()                        |
   | -> public_key (1184 B) -----------------> |
   |                                           | encap_secret(public_key)
   |                                           | -> ciphertext (1088 B)
   |                                           | -> sender_secret (32 B)
   | <----------------- ciphertext ----------- |
   | decap_secret(ciphertext)                  |
   | -> receiver_secret (32 B)                 |
   |                                           |
   | compare locally: sender_secret == receiver_secret
```

Only the public key and KEM ciphertext cross the endpoint boundary.
Neither party transmits its private key or shared secret. Exiting the
context manager calls liboqs `OQS_KEM_free`, which also cleanses the
private-key buffer.

### 15.5 Standardized object sizes (FIPS 203)

| Object | Expected | Observed |
| --- | ---: | ---: |
| Encapsulation key | 1184 bytes | 1184 bytes |
| Decapsulation key | 2400 bytes | 2400 bytes |
| KEM ciphertext | 1088 bytes | 1088 bytes |
| Shared secret | 32 bytes | 32 bytes |

The decapsulation-key size is read from liboqs algorithm metadata
(`details["length_secret_key"]`); the private key is never exported for
measurement.

### 15.6 Commands

```powershell
.\.venv\Scripts\python.exe scripts\ml_kem_smoke_test.py
.\.venv\Scripts\python.exe -m pytest backend\tests\test_ml_kem_smoke.py -v
```

### 15.7 Automated test cases

| Test | Scope |
| --- | --- |
| TC-01 | ML-KEM-768 is enabled in liboqs and initializes |
| TC-02 | Key generation succeeds; public key is 1184 bytes; metadata reports a 2400-byte private key |
| TC-03 | Encapsulation yields a 1088-byte ciphertext and a 32-byte sender secret |
| TC-04 | Decapsulation of a valid ciphertext yields a 32-byte receiver secret |
| TC-05 | Sender and receiver secrets are equal (constant-time `hmac.compare_digest`) |
| TC-06 | Three fresh sessions each match internally and produce three distinct secrets |
| TC-07 | Twenty complete round trips all establish matching secrets |

### 15.8 Actual execution results (2026-11-28)

Smoke-test output:

```text
[PASS] ML-KEM-768 availability
[PASS] Standardized object sizes (FIPS 203 metadata)
       Encapsulation key: 1184 bytes
       Decapsulation key: 2400 bytes
       KEM ciphertext: 1088 bytes
       Shared secret: 32 bytes
[PASS] Receiver key generation
       Public key size: 1184 bytes
[PASS] Sender encapsulation
       KEM ciphertext size: 1088 bytes
       Sender shared secret size: 32 bytes
[PASS] Receiver decapsulation
       Receiver shared secret size: 32 bytes
[PASS] Shared secrets match
[PASS] Independent session checks: 3/3 matching, 3/3 distinct secrets
[PASS] Repeated execution: 20/20

Final result: SUCCESS
```

Exit code: `0`.

pytest: `7 passed in 0.13s`, exit code `0`. No tests were skipped, and no
cryptographic operations were mocked. The `liboqs-python faulthandler is
disabled` line is informational.

### 15.9 Known limitations

This smoke test proves only that the installed liboqs performs genuine
ML-KEM-768 key establishment correctly in this environment. It does not
yet demonstrate:

- **Authenticated endpoint identities.** ML-KEM is unauthenticated: a
  successful decapsulation does not prove the sender's identity. ML-DSA-65
  signatures are planned for a later task.
- **Protection against public-key substitution.** An active attacker who
  substitutes its own public key could establish a secret with the
  receiver. Authentication must bind the public key to an endpoint.
- **A complete secure communication protocol.** No handshake transcript,
  key confirmation, downgrade protection, or replay defense exists yet.
- **HKDF-SHA256 session-key derivation.** The raw 32-byte KEM secret is
  used only for comparison in the test; production code must derive keys
  with HKDF (RFC 5869).
- **AES-256-GCM payload encryption.** P6 owns that layer; no application
  data is encrypted here.
- **Physical quantum key distribution.** QKD remains emulated by P5.
- **Production-level cryptographic assurance.** liboqs is not a
  FIPS-certified module, and the project is a hackathon proof of concept.
- **RNG quality.** Three independent sessions only catch obvious secret
  reuse; they say nothing about the quality of the system RNG.

Also note ML-KEM uses **implicit rejection**: decapsulating an invalid
ciphertext normally returns a different 32-byte value rather than raising
an exception. Negative-path behavior and key confirmation are deferred to
later tasks.

### 15.10 Next implementation task

P4-03 — ML-KEM Provider: implemented; see section 16.

## 16. P4-03 — ML-KEM Provider

**Status: complete (2026-11-28).** Reusable provider at
`backend/app/security/pqc.py`; ML-KEM key establishment only.

### 16.1 Purpose

The provider isolates the rest of OrbitalShield from liboqs. Application
code depends on a small, typed Python interface instead of ctypes
details, algorithm names, or native context handling. It is the
foundation for P4-04 (HKDF), P4-05/P4-06 (authentication), P4-07 (session
management), and the P5/P6 integrations.

### 16.2 Architecture

```text
Future session manager / P5 / P6
              |
              v
   MLKEMProvider  (backend/app/security/pqc.py)
     |         |
     |         +-- MLKEMReceiver  (owns the private key / native context)
     |         +-- SharedSecret   (opaque, redacted representation)
     |
     v
liboqs-python (oqs) -> native liboqs 0.16.0
```

The provider is stateless and holds no secrets. Each receiver owns one
independent native context. Sender-side encapsulation creates a
short-lived context internally and frees it immediately.

The dependency direction is one-way: application/session layers →
provider → liboqs. The provider does not import FastAPI, frontend,
recovery, topology, QKD policy, customer policy, or persistence code.

### 16.3 Supported algorithm

Only **ML-KEM-768** is supported. Any other identifier — including other
ML-KEM parameter sets — raises `UnsupportedAlgorithmError`; there is no
silent substitution or classical fallback.

### 16.4 Public interface

| Class / method | Input | Output | Responsibility | Failure conditions |
| --- | --- | --- | --- | --- |
| `MLKEMProvider(algorithm="ML-KEM-768")` | Algorithm name | Provider | Initialize and verify availability | `UnsupportedAlgorithmError`, `PQCUnavailableError` |
| `MLKEMProvider.is_available()` | — | `bool` | Check library + mechanism availability | Never raises |
| `provider.metadata()` | — | `AlgorithmMetadata` | Safe library/algorithm metadata | `PQCUnavailableError`, `ProviderInitializationError`, `UnexpectedOutputSizeError` |
| `provider.create_receiver()` | — | `MLKEMReceiver` | Create an independent receiver context | `PQCUnavailableError`, `ProviderInitializationError` |
| `receiver.generate_keypair()` | — | `bytes` public key | Generate a fresh ML-KEM-768 key pair | `ContextClosedError`, `KeyGenerationError`, `UnexpectedOutputSizeError` |
| `receiver.public_key` | — | `bytes` public key | Read the public key | `KeyPairNotGeneratedError` |
| `provider.encapsulate(public_key)` | `bytes` (1184) | `EncapsulationResult` | Sender-side encapsulation | `InvalidPublicKeyError`, `PQCUnavailableError`, `EncapsulationError`, `UnexpectedOutputSizeError` |
| `receiver.decapsulate(ciphertext)` | `bytes` (1088) | `SharedSecret` | Receiver-side decapsulation | `ContextClosedError`, `KeyPairNotGeneratedError`, `InvalidCiphertextError`, `DecapsulationError`, `UnexpectedOutputSizeError` |
| `receiver.close()` | — | `None` | Free native resources (idempotent) | — |
| `SharedSecret.reveal()` | — | `bytes` | Explicit access for authorized internal consumers | — |
| `SharedSecret.matches(other)` | `SharedSecret` | `bool` | Constant-time secret comparison | `TypeError` for other types |

`EncapsulationResult` is a frozen dataclass with `ciphertext: bytes` and
`shared_secret: SharedSecret`; its representation redacts the secret.
`AlgorithmMetadata` contains only algorithm/library names, availability,
NIST level, and object sizes.

### 16.5 Input and output types

- Public keys, KEM ciphertexts, and raw secrets are `bytes`.
- A public key is 1184 bytes; a KEM ciphertext is 1088 bytes; a shared
  secret is 32 bytes.
- The private key is never a Python-visible return value. Its length is
  reported from metadata only.
- `SharedSecret` hides its value behind `reveal()` and provides
  constant-time `matches()`. Equality (`==`) is intentionally not
  implemented.

### 16.6 Standardized sizes

| Object | Size | Source |
| --- | ---: | --- |
| Encapsulation (public) key | 1184 bytes | FIPS 203, liboqs metadata |
| Decapsulation (private) key | 2400 bytes | FIPS 203, liboqs metadata |
| KEM ciphertext | 1088 bytes | FIPS 203, liboqs metadata |
| Shared secret | 32 bytes | FIPS 203, liboqs metadata |
| NIST category | 3 | liboqs metadata |

### 16.7 Receiver context ownership

Each `MLKEMReceiver` owns exactly one native key pair. The private key is
retained inside the liboqs context and is never exported by the provider.
Independent receivers have independent key material, and closing one does
not affect another. Public keys remain readable after `close()` because
they are not secret.

### 16.8 Resource lifecycle

- `MLKEMReceiver` is a context manager; exiting calls `close()`.
- `close()` frees the native context and is idempotent.
- Any cryptographic operation after close raises `ContextClosedError`.
- Sender-side contexts are created and freed inside `encapsulate()`.
- No global or cached cryptographic contexts exist.
- liboqs cleanses the native private-key buffer on free. Python cannot
  guarantee zeroization of immutable `bytes` copies; this is documented,
  not solved.

### 16.9 Error handling

All provider errors derive from `PQCError`, with narrow subclasses:
`PQCUnavailableError`, `UnsupportedAlgorithmError`,
`ProviderInitializationError`, `ContextClosedError`,
`KeyPairNotGeneratedError`, `InvalidPublicKeyError`,
`InvalidCiphertextError`, `KeyGenerationError`, `EncapsulationError`,
`DecapsulationError`, and `UnexpectedOutputSizeError`. Invalid key and
ciphertext errors also subclass `ValueError`. Messages contain types,
lengths, and operation names only — never key or secret bytes. Failures
are never swallowed, and there is no plaintext or classical fallback.

### 16.10 Commands

```powershell
.\.venv\Scripts\python.exe scripts\check_pqc_environment.py
.\.venv\Scripts\python.exe scripts\ml_kem_smoke_test.py
.\.venv\Scripts\python.exe -m pytest backend\tests\test_pqc.py -v
.\.venv\Scripts\python.exe -m pytest backend\tests\test_ml_kem_smoke.py -v
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

### 16.11 Actual test results (2026-11-28)

- `scripts/ml_kem_smoke_test.py`: SUCCESS, exit code 0; provider-based
  round trip, 3/3 independent sessions, 20/20 repeated round trips.
- `backend/tests/test_pqc.py`: **28 passed**, 0 failed, 0 skipped, 0
  warnings (TC-01 through TC-15; TC-08 and TC-09 are parametrized).
- `backend/tests/test_ml_kem_smoke.py`: **7 passed**.
- Full backend suite: **35 passed in 0.13s**, exit code 0.
- `scripts/check_pqc_environment.py`: READY, exit code 0.

### 16.12 Minimal usage example

```python
from app.security.pqc import MLKEMProvider

provider = MLKEMProvider()
print(provider.metadata())  # safe: no keys or secrets

with provider.create_receiver() as receiver:
    public_key = receiver.generate_keypair()          # public, shareable
    encapsulated = provider.encapsulate(public_key)   # sender side
    receiver_secret = receiver.decapsulate(encapsulated.ciphertext)

    assert encapsulated.shared_secret.matches(receiver_secret)
    # Authorized internal consumers (future P4-04 HKDF) use:
    # session_key_material = receiver_secret.reveal()
```

Never print `reveal()` output or `EncapsulationResult.shared_secret`.

### 16.13 Integration boundaries

- **P4-04 (HKDF):** consumes `SharedSecret.reveal()` as IKM; must not log
  it or use the raw KEM secret directly as an AES key.
- **P4-05/P4-06 (authentication):** bind identities to public keys and
  the exchange transcript; the provider deliberately makes no identity
  claims.
- **P4-07 (session management):** owns session IDs, state transitions,
  and lifecycle above the provider; the provider keeps no session state.
- **P5:** owns QKD emulation, key sourcing, availability, and fallback
  policy. The provider only performs ML-KEM; P5 decides when to use it.
- **P6:** receives authorized session keys for AES-256-GCM; the provider
  does no payload encryption.
- **P1:** no API/models changed; provider errors are available for API
  mapping, but no endpoint is added in P4-03.

### 16.14 Distinguishing the three layers

- **liboqs / liboqs-python:** the native cryptographic implementation and
  its ctypes binding. Tested at library level by
  `backend/tests/test_ml_kem_smoke.py`.
- **Provider (`app.security.pqc`):** the reusable application-facing
  interface, validation, error model, metadata, and lifecycle. Tested by
  `backend/tests/test_pqc.py` and used by `scripts/ml_kem_smoke_test.py`.
- **Future session manager:** session identifiers, state transitions,
  HKDF-derived session keys, authentication binding, and policy. It does
  not exist yet and must not be added to the provider.

### 16.15 Security limitations

- ML-KEM is unauthenticated; successful decapsulation does not prove the
  sender's identity or prevent public-key substitution.
- No key confirmation: matching secrets are checked only inside tests.
- Implicit rejection: modified ciphertexts of valid length normally yield
  a different secret rather than an exception.
- Python-side secret copies are not guaranteed to be zeroized.
- liboqs is not a FIPS-certified module; this is a hackathon PoC.
- No HKDF, ML-DSA, session management, QKD integration, or AES-GCM yet.

### 16.16 Next task

P4-04 — Session Key Derivation: implemented; see section 17.

## 17. P4-04 — Session Key Derivation

**Status: complete (2026-11-28).** Module at
`backend/app/security/key_derivation.py`; HKDF-SHA256 only.

### 17.1 Purpose of HKDF

HKDF turns the 32-byte ML-KEM-768 shared secret into purpose-specific
symmetric keys. It provides domain separation, binds keys to an agreed
session context, and expands the secret to the exact key sizes needed by
AES-256-GCM. It does not add entropy and does not make the handshake
authenticated.

### 17.2 Key establishment versus key derivation

- **Establishment (ML-KEM):** two endpoints agree on one 32-byte secret.
- **Derivation (HKDF):** both endpoints turn that secret into multiple
  independent keys (for example one per direction).

The secret is never used directly as an AES key. HKDF adds no new
entropy: if the KEM secret is compromised, the derived keys are too.

### 17.3 HKDF-Extract and HKDF-Expand

- **Extract:** `PRK = HMAC-SHA256(salt, IKM)` condenses the input keying
  material into a fixed pseudorandom key.
- **Expand:** `OKM = T(1) || T(2) || ...` where each block is
  `HMAC-SHA256(PRK, T(i-1) || info || i)`; the requested length limits
  the output.

Only the maintained `cryptography` implementation is used; no HMAC or
HKDF internals are hand-written.

### 17.4 Selected hash algorithm and parameters

| Parameter | Value |
| --- | --- |
| KDF | HKDF (RFC 5869) |
| Hash | SHA-256 |
| Output key length | 32 bytes (AES-256) |
| Shared-secret input | 32 bytes (ML-KEM-768) |
| Salt length | 32 bytes |
| Library | `cryptography` 50.0.2 |
| HKDF object lifetime | New object per derivation |

### 17.5 Input and output contracts

| Item | Type | Contract |
| --- | --- | --- |
| Shared secret | `bytes` or `SharedSecret` | Exactly 32 bytes |
| Salt | `bytes` | Exactly 32 bytes, identical at both endpoints |
| Context | `SessionContext` | Valid, non-empty identifiers |
| Direction | `CommunicationDirection` or string | One of the two documented labels |
| Purpose | string | `aes-256-gcm` only in P4-04 |
| Output | `SessionKey` | Exactly 32 bytes, redacted representation |

`SessionKey` offers `reveal()` for authorized internal consumers and
`matches()` for constant-time comparison. It deliberately does not
implement `==`.

### 17.6 Salt strategy

The salt is **public**, must be identical at both endpoints, and is not
an AES-GCM nonce. The prototype contract requires exactly 32 bytes,
normally `SHA-256` of the agreed canonical session transcript
(`compute_transcript_salt(transcript)`). There is no hidden default and
no per-endpoint random salt. The future authenticated handshake must bind
the salt/transcript to the verified session; P4-04 only uses synthetic
agreed values in tests.

### 17.7 Session context and serialization

`SessionContext` contains:

| Field | Source |
| --- | --- |
| `application_id` | fixed `C3-ORBIT` |
| `protocol_version` | fixed `v1` |
| `session_id` | caller-provided |
| `initiator_id` | caller-provided, fixed role |
| `responder_id` | caller-provided, fixed role |
| `kem_algorithm` | fixed `ML-KEM-768` |
| `kdf_algorithm` | fixed `HKDF-SHA256` |
| `encryption_algorithm` | fixed `AES-256-GCM` |

Algorithm/application fields are `init=False`: callers cannot silently
change the domain-separation contract. Identifiers must be non-empty
strings without control characters, and initiator/responder must differ.

Serialization is **canonical JSON**: sorted keys, no whitespace,
`ensure_ascii=True`, UTF-8/ASCII bytes. Example:

```json
{"application_id":"C3-ORBIT","encryption_algorithm":"AES-256-GCM","initiator_id":"satellite-a","kdf_algorithm":"HKDF-SHA256","kem_algorithm":"ML-KEM-768","protocol_version":"v1","responder_id":"ground-station-b","session_id":"session-001"}
```

The HKDF `info` payload is also canonical JSON with fields `context`,
`direction`, `label`, and `purpose`. JSON escaping avoids the ambiguity
of concatenated strings.

### 17.8 Directional key separation

Two independent 32-byte keys are derived:

| Key | Initiator uses | Responder uses |
| --- | --- | --- |
| `initiator_to_responder` | TX | RX |
| `responder_to_initiator` | RX | TX |

Use `DirectionalSessionKeys.local_keys(is_initiator=...)` to map the
globally agreed directions to local TX/RX. This guarantees:

```text
Initiator TX = Responder RX
Initiator RX = Responder TX
Initiator TX != Initiator RX
```

### 17.9 Domain separation labels

The documented labels are:

```text
C3-ORBIT/v1/aes-256-gcm/initiator-to-responder
C3-ORBIT/v1/aes-256-gcm/responder-to-initiator
```

Each purpose must have its own label. P4-06 adds the separate purpose
`handshake-confirmation` for HMAC key confirmation:

```text
C3-ORBIT/v1/handshake-confirmation/initiator-to-responder
C3-ORBIT/v1/handshake-confirmation/responder-to-initiator
```

Future purposes must add a distinct label and must never reuse the AES
session keys. `derive_session_key` remains AES-only; confirmation keys
use `derive_confirmation_key`.

### 17.10 Public module interface

| Class / function | Input | Output | Responsibility | Failure conditions |
| --- | --- | --- | --- | --- |
| `SessionContext(session_id, initiator_id, responder_id)` | Three identifiers | Frozen context | Bind agreed metadata | `InvalidSessionContextError` |
| `context.serialize()` | — | `bytes` | Canonical context encoding | — |
| `compute_transcript_salt(transcript)` | `bytes` | 32-byte salt | Public SHA-256 transcript salt | `InvalidSaltError` |
| `build_hkdf_info(context, direction, purpose)` | Context, direction, purpose | `bytes` | Canonical HKDF info | — |
| `derive_session_key(secret, salt, context, direction, purpose="aes-256-gcm")` | See 17.5 | `SessionKey` | Derive one 32-byte key | `InvalidSharedSecretError`, `InvalidSaltError`, `InvalidSessionContextError`, `UnsupportedDirectionError`, `UnsupportedPurposeError`, `DerivationFailureError`, `UnexpectedKeyLengthError` |
| `derive_directional_session_keys(secret, salt, context, purpose="aes-256-gcm")` | See 17.5 | `DirectionalSessionKeys` | Derive both directional keys | Same as above |
| `derive_confirmation_key(secret, salt, context, direction)` | See 17.5 | `SessionKey` | Derive a 32-byte HMAC confirmation key (`handshake-confirmation` purpose) | `InvalidSharedSecretError`, `InvalidSaltError`, `InvalidSessionContextError`, `UnsupportedDirectionError`, `DerivationFailureError`, `UnexpectedKeyLengthError` |
| `DirectionalSessionKeys.local_keys(is_initiator=...)` | `bool` | `(tx_key, rx_key)` | Map global directions to local roles | `TypeError` |
| `SessionKey.reveal()` | — | `bytes` | Authorized internal key access | — |
| `SessionKey.matches(other)` | `SessionKey` | `bool` | Constant-time comparison | `TypeError` |

### 17.11 Minimal usage example

```python
from app.security.key_derivation import (
    SessionContext,
    compute_transcript_salt,
    derive_directional_session_keys,
)
from app.security.pqc import MLKEMProvider

provider = MLKEMProvider()
context = SessionContext("session-001", "satellite-a", "ground-station-b")
salt = compute_transcript_salt(context.serialize() + b"|agreed-transcript")

with provider.create_receiver() as receiver:
    public_key = receiver.generate_keypair()
    encapsulated = provider.encapsulate(public_key)
    receiver_secret = receiver.decapsulate(encapsulated.ciphertext)

initiator_keys = derive_directional_session_keys(
    encapsulated.shared_secret, salt, context
)
responder_keys = derive_directional_session_keys(
    receiver_secret, salt, context
)

initiator_tx, initiator_rx = initiator_keys.local_keys(is_initiator=True)
responder_tx, responder_rx = responder_keys.local_keys(is_initiator=False)
assert initiator_tx.matches(responder_rx)

# P6 consumes the key internally; never print or persist it:
# aes_key = initiator_tx.reveal()
```

### 17.12 Integration with the ML-KEM provider

`derive_session_key` and `derive_directional_session_keys` accept the
provider's `SharedSecret` directly (or raw 32-byte IKM). TC-15 performs a
real ML-KEM-768 exchange and verifies that both endpoints derive matching
directional keys; TC-16 runs five independent ML-KEM+HKDF sessions and
checks that each session matches internally and that session keys are not
reused. No secret or key crosses the simulated endpoint boundary, and the
provider was not modified.

### 17.13 Future integration requirements for P5 and P6

**P5 — QKD & Key Management**

P5 still owns the QKD emulator, key pool, source selection, availability,
policies, and fallback. If future QKD key material is used as IKM, a new
input contract must be agreed explicitly; do not assume it can be passed
through the ML-KEM-specific contract unchanged. No QKD integration or
fallback selection is implemented here.

**P6 — Secure Communication**

P6 owns AES-256-GCM encryption, transport, nonce management, AAD, and
anti-replay. P4 provides separate 32-byte directional keys. Both
endpoints must share the same `SessionContext` and salt, derive the same
pair, and map it with `local_keys`. P6 must use a unique nonce per key
and must never reuse an AES key for another cryptographic purpose.
P4-04 does not encrypt payloads.

**P1 — Backend & Orchestration**

Public responses may expose algorithm identifiers, session identifiers,
and status metadata, but never shared secrets or derived session keys.
No API or model changes were made in P4-04.

### 17.14 Error handling

All errors derive from `KeyDerivationError` (itself a `PQCError`):
`InvalidSharedSecretError`, `InvalidSaltError`,
`InvalidSessionContextError`, `UnsupportedDirectionError`,
`UnsupportedPurposeError`, `DerivationFailureError`, and
`UnexpectedKeyLengthError`. Type/length errors also subclass
`ValueError`. Messages contain types, lengths, and labels only — never
secret bytes. No fallback, zero-filled, random, or plaintext result is
ever returned.

### 17.15 Test execution commands and actual results (2026-11-28)

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_key_derivation.py -v
.\.venv\Scripts\python.exe -m pytest backend\tests -q
.\.venv\Scripts\python.exe scripts\ml_kem_smoke_test.py
```

Actual results:

- `test_key_derivation.py`: **38 passed**, 0 failed, 0 skipped, 0
  warnings (TC-01 through TC-16 plus the RFC 5869 and transcript-salt
  checks; TC-10/TC-11 are parametrized).
- Full backend suite: **73 passed in 0.18s**, exit code 0.
- ML-KEM smoke test: SUCCESS, exit code 0.
- RFC 5869 Appendix A.1 known-answer test: the 42-byte OKM matched the
  published vector exactly.
- ML-KEM-to-HKDF integration: matching directional keys on both
  endpoints; five independent sessions produced unique session keys.
- No unresolved failures.

### 17.16 Security limitations

- HKDF adds no entropy and cannot repair a weak or compromised KEM
  secret.
- HKDF does not authenticate endpoints; context binding is not identity
  verification.
- The salt/transcript is not authenticated until a later handshake binds
  it, so an active attacker could attempt context manipulation before
  authentication exists.
- P4-04 alone has no key confirmation; P4-06 adds HMAC confirmation in
  the authenticated handshake.
- Python cannot guarantee zeroization of immutable `bytes` copies, and
  `SessionKey.reveal()` returns a reference to the raw key.
- Only the AES-256-GCM and handshake-confirmation purposes are supported.
- No AES-GCM encryption, nonce management, AAD, anti-replay, session
  management, or QKD integration is implemented.
- Tests use synthetic identifiers and contexts; no production protocol
  exists.
- The project is a hackathon PoC; `cryptography` and the surrounding
  system are not certified for production use here.

### 17.17 Next implementation task

P4-06 — Authenticated Key Establishment: implemented; see section 18.
(ML-DSA-65, originally P4-05, is included in `authentication.py` as the
prerequisite for P4-06.)

## 18. P4-06 — Authenticated Key Establishment

**Status: complete (2026-11-28).** Module at
`backend/app/security/handshake.py`, with ML-DSA-65 in
`backend/app/security/authentication.py`.

### 18.1 Protocol flow

```text
Initiator                                   Responder
create_offer(session_id, peer_id)
  SignedOffer  ------------------------------>
                                        accept_offer(offer)
  <--------------------------  SignedResponse + confirmation
finalize_handshake(response)
  PendingSession (keys sealed)
  SessionConfirmation  ----------------------->
                                        confirm_session(confirmation)
                                        AuthenticatedSession
  PendingSession.activate()
  AuthenticatedSession
```

### 18.2 ML-DSA-65 prerequisite

P4-05 was absent, so `authentication.py` implements ML-DSA-65 (FIPS 204)
with liboqs: public key 1952 B, secret key 4032 B, signature 3309 B,
NIST level 3. `MLDSASigningKey` keeps the private key in the native
context. `TrustStore` maps identity → verification key and is provisioned
out of band; handshake messages never add trust.

### 18.3 Public interface

| Operation | Input | Output |
| --- | --- | --- |
| `HandshakeEndpoint(identity, signing_key, trust_store)` | Identity, ML-DSA key, preconfigured trust | Endpoint |
| `create_offer(session_id, peer_id)` | Session ID, trusted peer | `SignedOffer` |
| `accept_offer(offer)` | `SignedOffer` | `SignedResponse` (includes responder confirmation) |
| `finalize_handshake(response)` | `SignedResponse` | `PendingSession` (keys sealed) |
| `PendingSession.activate()` | — | `AuthenticatedSession` |
| `confirm_session(confirmation)` | Initiator confirmation | `AuthenticatedSession` |
| `AuthenticatedSession.local_keys()` | — | `(tx_key, rx_key)` |

`PendingSession.confirmation` is the initiator confirmation to deliver.
`AuthenticatedSession.keys` returns `DirectionalSessionKeys` with
redacted representations.

### 18.4 Transcript binding and key schedule

Both payloads are canonical JSON and ML-DSA-65 signed. The transcript
hash is `SHA-256(canonical JSON of both payloads and both signatures)`
and binds: protocol/version, message type, session ID, initiator and
responder identities, sender/receiver roles, both 32-byte nonces, the
algorithm suite, the ephemeral ML-KEM public key, the KEM ciphertext,
and the offer hash.

HKDF-SHA256 uses the transcript hash as the 32-byte salt and derives:

- directional AES keys (`aes-256-gcm` purpose);
- two separate HMAC keys (`handshake-confirmation` purpose, one per
  direction).

Confirmation MACs are HMAC-SHA256 over canonical JSON containing the
session ID, sender identity, direction, and transcript hash. Application
keys are released only after peer signature verification and confirmation.

### 18.5 Failure handling

The endpoint fails closed on malformed/non-canonical payloads, unknown
identities, untrusted or invalid signatures, modified transcript or
ciphertext, substituted public keys, algorithm downgrades, replayed
session IDs/nonces/messages, wrong roles/responders, and invalid or
replayed confirmations. Pending state is consumed on failure; there is no
retry with stale state and no plaintext/classical fallback.

### 18.6 Tests and validation

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_handshake.py -v
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

- `test_handshake.py`: **20 passed**, 0 failed/skipped/warnings.
- Full P4 regression: **93 passed**.
- Pyright 1.1.414 on the new/changed modules and test: **0 errors, 0
  warnings**.
- `scripts/check_pqc_environment.py`: READY, exit 0.

### 18.7 Security limitations

- Laboratory prototype, not a formally verified protocol or production
  system.
- TrustStore provisioning is out of band; revocation, rotation, and
  identity lifecycle are not implemented.
- Forward secrecy depends on the ephemeral ML-KEM key; its private key is
  cleansed by liboqs on release, but Python-side secret bytes cannot be
  guaranteed zeroized.
- Key confirmation proves possession of derived keys; it is not a
  substitute for formal protocol analysis.
- Session management is provided by P4-07; AES-GCM payload encryption,
  nonce management, anti-replay window, QKD integration, DoS resistance,
  and wall-clock handling remain out of scope.
- QKD remains emulated by P5; no physical QKD is present.

## 19. P4-07 — PQC Session Manager

**Status: complete (2026-11-28).** Module at
`backend/app/security/session.py`.

### 19.1 Purpose

Provides reusable lifecycle management above the P4-06 authenticated
handshake: unique session identifiers, activation only after mutual
authentication and key confirmation, TTL expiry, directional key access,
rotation, and invalidation. It does not implement transport, QKD policy,
or AES-GCM.

### 19.2 State model

```text
PENDING -> ACTIVE -> EXPIRED
   |         |  \----> CLOSED
   |         \-------> CLOSED
   \------------------> FAILED / EXPIRED / CLOSED
```

| State | Meaning |
| --- | --- |
| `PENDING` | Handshake started; no keys are released |
| `ACTIVE` | Mutual authentication and confirmation verified |
| `EXPIRED` | TTL elapsed; keys dropped |
| `CLOSED` | Locally closed or rotated out; keys dropped |
| `FAILED` | Handshake/confirmation failed; keys dropped |

### 19.3 Public interface

| Operation | Input | Output |
| --- | --- | --- |
| `SessionManager(endpoint, transport, ttl_seconds=300, clock=time.monotonic)` | Handshake endpoint, transport, TTL, injectable clock | Manager |
| `establish(peer_id)` | Trusted peer ID | `SessionMetadata` (ACTIVE) |
| `accept_offer(offer)` | Incoming `SignedOffer` | `SignedResponse` |
| `receive_confirmation(confirmation)` | Initiator confirmation | `SessionMetadata` (ACTIVE) |
| `get_session(session_id)` | Session ID | `SessionMetadata` |
| `list_sessions()` | — | Tuple of `SessionMetadata` |
| `get_key(session_id, direction)` | Session ID, global direction | 32-byte key (ACTIVE only) |
| `rotate(session_id)` | ACTIVE session ID | New `SessionMetadata` |
| `close(session_id)` | Session ID | `None` (idempotent) |
| `expire_sessions()` | — | Number of sessions expired |

`SessionMetadata` exposes only session ID, peer ID, state, monotonic
timestamps, and local role; it never contains keys or secrets.

### 19.4 Transport abstraction

`SessionTransport` is a two-method protocol:

- `request_handshake(peer_id, offer) -> SignedResponse`
- `deliver_confirmation(peer_id, confirmation) -> None`

P4-07 provides no network transport. Tests use an in-memory router to
connect two managers; a future transport can implement the protocol
without changing session logic.

### 19.5 TTL and clock

TTL is configurable and must be a positive finite number; the default is
300 seconds. Expiry uses an injectable clock (`time.monotonic` by
default), so metadata timestamps are monotonic values, not wall-clock
times. `get_session`, `get_key`, `list_sessions`, `rotate`, and
`expire_sessions` lazily refresh TTL state. `expire_sessions()` returns
the number of PENDING/ACTIVE sessions transitioned to EXPIRED.

### 19.6 Rotation

`rotate()` first establishes a fresh authenticated session with the same
peer, then closes the old session and drops its keys. If the new
handshake fails, the old ACTIVE session remains usable. Rotation never
rewraps or copies old key material.

### 19.7 Concurrency and cleanup

Session records are guarded by an RLock. Handshake operations are
serialized by a separate non-blocking lock: concurrent handshake attempts
raise `SessionBusyError` instead of corrupting endpoint state. Closing or
expiring a PENDING session cancels its handshake state and releases the
pending ML-KEM receiver when the handshake lock is available. Terminal
states drop key references; Python cannot guarantee secure zeroization.

### 19.8 Security rules

- Keys are released only for ACTIVE sessions and only via `get_key()`.
- Expired, closed, failed, pending, unknown, and invalid-direction
  requests are rejected with explicit exceptions.
- Metadata/repr/logs never include key bytes; tests assert this.
- No secrets are persisted; all session state is in memory.
- No QKD policy, AES-GCM, or transport logic is included.

### 19.9 Tests and validation

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_session.py -v
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

- `test_session.py`: **11 passed**, 0 failed/skipped/warnings.
- Full P4 regression: **104 passed**.
- Pyright 1.1.414 on `session.py`, `handshake.py`, and the test module:
  **0 errors, 0 warnings**.
- `scripts/check_pqc_environment.py`: READY, exit 0.

### 19.10 Limitations

- No network transport, remote-close notification, or session resumption.
- `close()`/rotation retire local state only; the peer is not notified.
- Rotation does not implement rekey-in-place; it performs a new handshake.
- Monotonic timestamps are not portable across process restarts, and no
  persistence is provided.
- Handshake concurrency is serialized; simultaneous attempts may raise
  `SessionBusyError`.
- Python cannot guarantee zeroization of secret bytes.
- No AES-GCM payload encryption, nonce management, QKD policy, or DoS
  resistance.

## 20. P4-08 — P5 Key Provider Integration

**Status: complete (2026-11-28).** Module at
`backend/app/security/pqc_provider.py`, implementing the real contract in
`security/key_provider.py`.

### 20.1 Purpose

Expose authenticated PQC sessions through P5's common key-provider
contract so the Key Management Service can use PQC as one key source
alongside emulated QKD, without P5 or P6 depending on P4 internals.

### 20.2 P5 contract implemented

| Contract element | Implementation |
| --- | --- |
| `source` | Always `KeySource.PQC` |
| `is_available(link_id)` | Advisory; true for a configured link containing this endpoint |
| `get_key(link_id, requester_id)` | Runs a fresh authenticated handshake and returns the initiator-to-responder key as `KeyMaterial` |
| `get_key_by_id(link_id, key_id, requester_id, handshake)` | Designated peer retrieves the same key once |

`KeyMaterial` retains P5's one-time, non-copyable, non-picklable
semantics; its key is excluded from dumps and repr. `KeyMetadata` exposes
only key ID, source, link, size, timestamps, and public handshake data.

### 20.3 P4 extensions

P5's `KeyMaterial` is single-key, so directional access needs explicit
extensions that are **not** part of the P5 protocol:

| Extension | Purpose |
| --- | --- |
| `get_directional_key(link_id, key_id, requester_id, direction)` | Retrieve either directional key once per requester/direction |
| `get_session_metadata(...)` | Safe `SessionMetadata` for a participant |
| `rotate_session(...)` | Fresh authenticated handshake; retire the old local session |
| `invalidate_session(...)` | Close the local session (idempotent) |
| `provider_metadata()` | Source, endpoint, TTL, link list (no secrets) |

`get_key` and `get_key_by_id` both expose the initiator-to-responder key;
the reverse direction is available through `get_directional_key`. The
single-key P5 contract cannot represent both directions.

### 20.4 Compatibility and one-time delivery

`isinstance(provider, KeyProvider)` is true. Delivery is tracked per
`(link_id, key_id, requester_id, direction)`; repeated peer retrieval or
repeated extension access raises `KeyNotFound`. Raw keys are never cached
in the provider; each `KeyMaterial` is built from an ACTIVE session at
call time.

### 20.5 Error mapping

| Situation | P5 error |
| --- | --- |
| Unknown/non-participating link | `KeyUnavailable` |
| Wrong requester, unknown/expired/closed/failed session, duplicate delivery | `KeyNotFound` |
| Handshake/session-manager failure | `KeyUnavailable` |
| Invalid direction (extension) | `ValueError` |

No error message contains key bytes. No fallback or downgrade is
implemented; the provider is PQC-only.

### 20.6 Endpoint locality

One provider instance serves one endpoint; `requester_id` must equal the
provider's `endpoint_id`. P5 should instantiate one provider per endpoint,
each with its own `SessionManager` and handshake transport. The in-process
lab transport connects two endpoints; the public `handshake` field is
`None` because the exchange is already complete.

### 20.7 Dependency note

P5's contract imports `pydantic`. After the P5 integration merge,
`requirements.txt` pins `pydantic==2.14.4` (plus `fastapi`/`httpx` for
P5), so the earlier local-only install gap is resolved. P5 also provides
`security/pqc_bridge.py`, which routes one P5 `KeyManager` to multiple
endpoint-local P4 providers via `build_lab_pqc`; its bridge/integration
tests pass.

### 20.8 Actual results (2026-11-28)

- `backend/tests/test_pqc_provider.py`: **13 passed**.
- P5 `tests/security/test_qkd_contracts.py` + `test_qkd_key_manager.py`:
  **48 passed**.
- Full P4 regression: **117 passed**.
- Pyright 1.1.414 on `pqc_provider.py` and its tests: **0 errors, 0
  warnings**.
- `scripts/check_pqc_environment.py`: READY, exit 0.
- The P5 `KeyManager` test uses the real `KeyManager` with our provider:
  policy fallback to PQC issues a key, and `peer_key` retrieves the same
  key through `get_key_by_id`.

### 20.9 Limitations

- P5's single-key contract cannot express both directions; P4 extensions
  fill the gap and P6 must use them.
- Rotation/invalidation retire local sessions only; the peer is not
  notified (no session-close transport exists).
- The provider is endpoint-local; P5's `security/pqc_bridge.py` provides
  the lab-level router for a single `KeyManager`.
- `handshake` is `None` because the lab exchange is in-process; a future
  network transport must carry the public handshake data.
- No QKD policy, fallback selection, AES-GCM, nonce/AAD, or transport in
  the provider itself.

## 21. P4-09 — P6 Secure Communication Integration

**Status: P4 side complete; P6 has since merged.**
Adapter at `backend/app/security/communication_adapter.py`.

### 21.1 P6 availability

At P4-09 implementation time P6 was absent. It has since been merged:
`security/encryption.py` provides real AES-256-GCM frames with a replay
window, and `backend/app/security/p6_transport.py` adapts P4 handshake
keys into P6 `Traffic`. The P4-09 tests remain stub-based for isolation;
P4-10 validates the same adapter keys through real P6 encryption.

### 21.2 Adapter interface

| Class / method | Purpose |
| --- | --- |
| `CommunicationKeyAdapter(session_manager)` | Endpoint-local factory |
| `adapter.for_session(session_id)` | `SessionCommunicationKeys` view for a known session |
| `adapter.tx_key(session_id)` / `rx_key(session_id)` | Convenience local key access |
| `view.tx_key()` / `view.rx_key()` | 32-byte local directional keys, ACTIVE only |
| `view.local_keys()` | `(tx_key, rx_key)` |
| `view.metadata` | Safe `SessionMetadata` (no keys) |

Views store only session ID and role; keys are re-read from the session
manager on every access. Raw keys are returned only to the local caller
and must never be transmitted, logged, or persisted.

### 21.3 Role mapping

| Local role | TX key | RX key |
| --- | --- | --- |
| Initiator | initiator-to-responder | responder-to-initiator |
| Responder | responder-to-initiator | initiator-to-responder |

This guarantees initiator TX = responder RX and initiator RX = responder
TX. Keys exist only for ACTIVE sessions, so encryption is possible only
after ML-DSA authentication and HMAC key confirmation.

### 21.4 P6 stub validation

The test-only `StubAESGCMChannel` in `test_pqc_communication.py` remains
for isolated adapter tests. P4-10 additionally validates adapter TX/RX
keys through P6's real `security.encryption.Traffic`:

- AES-256-GCM with sequence-derived 12-byte nonces;
- AAD built by P6 `frame_header`;
- P6's 64-frame replay window rejecting replayed/out-of-order frames.

Real nonce/AAD/anti-replay and transport ownership remains with P6. The
P4-09 stub is not production code.

### 21.5 Tests and validation

- Session establishment, both-direction encryption/decryption, key
  cross-match, tampered ciphertext/nonce, wrong key, pending/expired/
  closed/unknown sessions, rotation, replay/out-of-order rejection, and
  metadata/log secrecy.
- `test_pqc_communication.py`: **7 passed**.
- Full P4 regression: **124 passed**.
- Pyright 1.1.414 on `communication_adapter.py` and its tests: **0
  errors, 0 warnings**.
- `scripts/check_pqc_environment.py`: READY, exit 0.

### 21.6 Limitations

- The P4-09 tests remain stub-based; P4-10 covers real P6 integration.
- P4 does not implement AES-GCM or transport; P6 owns frame construction,
  nonce allocation, AAD, replay checks, and delivery evidence.
- Rotation/invalidation retire local sessions only; the peer is not
  notified.
- Keys are raw `bytes` at the adapter boundary; P6 must keep them
  endpoint-local and never log/serialize them.
- P6's production network transport and persistence are not implemented;
  the current P6 integration is in-process lab code.

## 22. P4-10 — QKD-to-PQC Fallback

**Status: complete on the P4/P5/P6 lab side.** Provider event recording
added in `backend/app/security/pqc_provider.py`; tests in
`backend/tests/test_pqc_fallback.py`; post-fallback communication uses
P6's real AES-256-GCM `security.encryption.Traffic`.

### 22.1 Fallback orchestration

P5 remains the source of truth:

- `KeyManager.request_key` measures QKD availability and applies
  `SecurityPolicy` (`QKD_PREFERRED` permits PQC, `QKD_ONLY` blocks).
- P4 supplies a real `PQCKeyProvider` (`KeySource.PQC`) that runs a fresh
  authenticated ML-KEM-768 + ML-DSA-65 + HKDF handshake with mutual key
  confirmation before issuing a key.
- P4 never selects sources, overrides policy, downgrades algorithms, or
  falls back to plaintext.

### 22.2 Validated scenarios

| Scenario | Result |
| --- | --- |
| QKD unavailable + `QKD_PREFERRED` | PQC key issued (`is_fallback=True`) |
| QKD pool exhausted after a QKD key | Authorized switch to PQC, `requires_new_session=True`, audit marks downgrade |
| `QKD_ONLY` | `PolicyViolation`; no PQC session or key |
| PQC authentication failure | `KeyUnavailable`; session FAILED, no ACTIVE communication |
| Rotation/replacement | New session/key; old sessions closed on both endpoints |
| Repeated fallback | Unique session IDs/keys; each new session communicates |

### 22.3 Session replacement coordination

A fallback/rekey establishes a fresh P4 session; the test orchestrator
retires the previous session through **both** endpoint providers
(`invalidate_session` on initiator and responder). Stale adapters then
raise `SessionClosedError` and stale peer retrieval raises `KeyNotFound`.
There is no automatic remote-close protocol; coordinated retirement is
the caller's responsibility in this lab prototype.

### 22.4 Communication after fallback

Adapter TX/RX keys feed P6's real `security.encryption.Traffic`:

- AES-256-GCM encryption/decryption both directions;
- sequence-derived 12-byte nonces;
- P6 `frame_header` AAD bound to route/probe/session/sequence;
- P6's 64-frame replay window rejecting replays and out-of-order frames.

Directional keys match across endpoints (initiator TX = responder RX).
P6 retains frame construction, nonce allocation, AAD, replay checks, and
transport; P4 does not reimplement AES-GCM.

### 22.5 Evidence and recovery duration

`PQCKeyProvider.events()` records non-sensitive `PQCKeyEvent` entries:
event type, link ID, session ID, source (`PQC`), monotonic timestamp, and
operation duration. P5's audit log records `key_issued` (source,
`is_fallback`), `session_source_changed` (downgrade), and counters.

Measured locally (5 fallback requests, `perf_counter`, in-process lab):

- median end-to-end recovery: **2.13 ms**
- maximum end-to-end recovery: **3.86 ms**

These timings include the PQC handshake, peer key retrieval, and one
P6-encrypted/decrypted frame; they are synthetic lab measurements, not
production latency guarantees.

### 22.6 Tests and validation

- `test_pqc_fallback.py`: **9 passed** (including real P6 AES-GCM and
  replay/tamper checks).
- Full P4 regression: **134 passed**.
- P5 bridge + P4 integration + demo tests: **18 passed**
  (`security/pqc_bridge.py` routes P5's KeyManager to endpoint-local P4
  providers).
- P4↔P6 lab test (`backend/tests/test_p4_p6_lab.py`): **1 passed**.
- P5 contract + KeyManager: **50 passed**.
- Pyright 1.1.414 on `pqc_provider.py` and fallback tests: **0 errors,
  0 warnings**.
- `scripts/check_pqc_environment.py`: READY, exit 0.

### 22.7 Limitations

- P6 integration is in-process lab code; no production network transport,
  persistence, or remote-close message exists.
- Session retirement is coordinated by the test/orchestrator across both
  endpoint providers.
- P5's bridge is lab-only (`build_lab_pqc`); production deployment must
  provision endpoint identities, trust, and transport separately.
- Recovery durations are local synthetic measurements; no network or
  production timing is represented.
- QKD remains emulated by P5; no physical QKD or certified hardware.

## 23. P4-11 — Cryptographic Security Testing

**Status: complete.** No new production module was required; targeted
security tests were added to the existing P4 suites.

### 23.1 Added security coverage

| File | Added tests |
| --- | --- |
| `test_authentication.py` | **New, 10 tests:** ML-DSA-65 keygen/sign/verify, tampered message/signature, wrong key, malformed inputs, trust store, closed contexts, unavailable library, secret hygiene, identity validation |
| `test_handshake.py` | **+1:** ciphertext encapsulated for the wrong KEM receiver fails transcript/confirmation binding |
| `test_session.py` | **+1:** concurrent rotation + invalidation preserves state and key access |
| `test_pqc_communication.py` | **+2:** real P6 AES-GCM rejects wrong key, bad AAD, modified payload; FAILED sessions reject adapter keys |
| `test_pqc_fallback.py` | **+1:** QKD-only session cannot downgrade to PQC after QKD exhaustion |

Existing tests were reused; no duplicate coverage was added for handshake
replay, directional separation, secret-disclosure, or expired/closed
session handling.

### 23.2 Acceptance coverage

| # | Acceptance | Evidence |
| --- | --- | --- |
| 1 | Valid handshake + encrypted communication | `test_handshake`, `test_pqc_communication`, `test_pqc_fallback` (real P6) |
| 2 | Invalid ML-DSA signature rejected | `test_authentication`, `test_handshake` |
| 3 | Modified transcript rejected | `test_handshake` (payload/signature/ciphertext/confirmation) |
| 4 | Unauthorized identity / substituted key rejected | `test_handshake`, `test_authentication` TrustStore |
| 5 | Wrong KEM receiver / modified ciphertext | new handshake wrong-receiver test; P4-02 wrong-receiver test |
| 6 | Wrong AES key / payload / AAD rejected | new P6 AAD test; P4-09/10 tamper tests |
| 7 | Directional key separation | `test_session`, `test_pqc_provider`, `test_pqc_communication` |
| 8 | Handshake and application replays rejected | `test_handshake` replay; P6 replay in `test_pqc_fallback` |
| 9 | Expired/closed/unauthorized sessions denied | `test_session`, `test_pqc_communication` (PENDING/FAILED/EXPIRED/CLOSED/unknown) |
| 10 | Concurrent rotation + invalidation | new `test_session` concurrency test |
| 11 | Unauthorized QKD→PQC fallback blocked | new `DowngradeBlocked` test + existing `QKD_ONLY` test |
| 12 | No plaintext fallback or secret disclosure | fail-closed tests; secret-hygiene tests across auth/provider/session/fallback |
| 13 | Existing P4 regression passes | **149 passed** |

### 23.3 Results

- Targeted security tests: **62 passed**.
- Full P4 regression: **149 passed**.
- P5 bridge + P4 integration + demo: **18 passed**.
- P4↔P6 lab test: **1 passed**.
- P5 contract + KeyManager: **50 passed**.
- Pyright 1.1.414 on the changed tests: **0 errors, 0 warnings**.
- `scripts/check_pqc_environment.py`: READY, exit 0.
- **Coverage: NOT COLLECTED** — `pytest-cov` is not installed and was not
  added to the shared environment. No coverage percentage is claimed.

### 23.4 Defects

No confirmed P4 production defects were found. One test assertion was
corrected: ML-DSA metadata intentionally exposes the private-key *length*
(`secret_key_bytes`), not private-key bytes.

### 23.5 Real integration versus stubs

P4-10 and the new P6 AAD/key tests use real P5 `pqc_bridge`/KeyManager and
real P6 `security.encryption.Traffic`. The P4-09 `StubAESGCMChannel`
remains only in its isolated historical tests. No custom cryptography is
used; all functional tests perform genuine ML-KEM-768, ML-DSA-65,
HKDF-SHA256, and AES-256-GCM operations.

### 23.6 Limitations

- Coverage percentage unavailable (no `pytest-cov`).
- Lab in-process integration; no production network transport,
  persistence, or remote session-close.
- QKD remains emulated by P5; no physical QKD or certified hardware.
- Tests use synthetic identities/data only and are not a formal
  cryptographic protocol proof.

## 24. P4-11.1 — P5 Integration Review & Security Fix

**Status: complete.** Sessions, handshake transcripts, derived keys, and
delivery records are now bound to `link_id`.

### 24.1 Documentation correction

Verified PR #21 (P4-08 provider) and PR #27 (P5 bridge). The obsolete
integration-gap note is absent from the current documentation. The record
now states:

- P5's `security/pqc_bridge.py` routes one central `KeyManager` to
  endpoint-local P4 `PQCKeyProvider` instances via `build_lab_pqc`.
- P4's provider remains endpoint-local; the bridge is the lab adapter.
- liboqs **0.16.0** / liboqs-python **0.16.0.2** is the verified native
  stack.
- Real integration results: P5 bridge/integration/demo 18 passed; P4↔P6
  lab 1 passed; P5 contract/KeyManager 50 passed.

**PR #27's 368-test claim independently verified:** running
`pytest backend/tests tests/security` at PR #27's head commit `437cdc7`
produced **368 passed, 1 warning, 0 skipped**. At the merge commit
`5875e36` the same command produced 376 passed (merge brought additional
tests); the current branch produces **409 passed** (156 P4 + 253 P5
security tests), 1 Starlette deprecation warning, 0 skipped.

### 24.2 Vulnerability and reproduction

`PQCKeyProvider._session_for_link` checked only the session's `peer_id`.
Links sharing the same unordered endpoint pair (normal or reversed) could
therefore retrieve a key/session established for a different link, because
the session carried no link binding.

Reproduction tests were added before the fix and **failed on unfixed code
with `DID NOT RAISE KeyNotFound`** for both same-orientation and reversed
pairs. The cross-link retrieval returned the key; the vulnerability was
real.

### 24.3 Fix

- `link_id` is now optionally included in the signed offer/response
  payloads, covered by both ML-DSA signatures and the transcript hash.
- Because HKDF salt = transcript hash, directional and confirmation keys
  are cryptographically bound to the link.
- `SessionMetadata` and internal session records carry `link_id`;
  establishment, peer acceptance, and rotation preserve it.
- `PQCKeyProvider.get_key` establishes with the requested link and checks
  the returned binding; `_session_for_link` requires
  `metadata.link_id == link.link_id`; rotation verifies the new session.
- Missing/unbound or mismatched bindings fail closed (`KeyNotFound` /
  `KeyUnavailable`).
- Delivery records were already keyed by link; they remain link-scoped.
- Duplicate unordered endpoint pairs are now supported with independent,
  link-bound sessions. P5's bridge still rejects such configurations as
  defense in depth (read-only P5 behavior).

### 24.4 Tests and validation

- Reproduction tests: same-link succeeds; cross-link and reversed-pair
  retrieval rejected; links sharing endpoints get distinct sessions/keys;
  unbound sessions rejected; rotation preserves link binding.
- Full P4 regression: **156 passed**.
- P5 bridge + integration + demo: **18 passed**.
- P4↔P6 lab: **1 passed**.
- P5 contract + KeyManager: **50 passed**.
- Combined P4 + P5 security suite: **409 passed**, 0 skipped.
- Pyright 1.1.414 on `handshake.py`, `session.py`, `pqc_provider.py`,
  and provider tests: **0 errors, 0 warnings**.
- Environment: READY.

### 24.5 Compatibility and limitations

- `link_id` is optional at the handshake layer, so P6's handshake adapter
  and existing non-link tests remain compatible; the P5 provider always
  supplies and enforces it.
- P5 modules remain read-only; its duplicate-pair guard remains active.
- No production network transport, persistence, or remote session-close.
- QKD remains emulated by P5; no physical QKD or certified hardware.

## 25. P4-12 — Benchmark & Final Documentation

**Status: complete.** Harness at `benchmarks/pqc_benchmark.py`; results at
`benchmarks/results/pqc_benchmark.json`; schema tests at
`backend/tests/test_pqc_benchmark.py`.

### 25.1 Reproduction

```powershell
.\.venv\Scripts\python.exe benchmarks\pqc_benchmark.py
.\.venv\Scripts\python.exe -m pytest backend\tests\test_pqc_benchmark.py -v
```

Defaults: 5 warm-up iterations, 100 measured iterations, results written
to `benchmarks/results/pqc_benchmark.json`. Options: `--iterations`,
`--warmup`, `--output`.

The later P4-15 comparison runs an isolated X25519/Ed25519 profile against
ML-KEM-768/ML-DSA-65 with the same HKDF-SHA256 and AES-256-GCM path, and adds
API, SQLite, JSON/CSV export, dashboard charts, and a security-evidence
summary. See [Classical vs post-quantum performance benchmark](CRYPTOGRAPHIC_PERFORMANCE_BENCHMARK.md).

### 25.2 Measurements and method

`time.perf_counter_ns`; statistics are median, mean, p95 (nearest-rank),
minimum, maximum, sample count, unit `ns`. Object sizes are checked
against standardized values and the run aborts on mismatch. No key,
ciphertext, or secret is recorded. Crypto primitives are measured
separately from the full handshake; handshake/session/fallback timings
use direct in-process transport, so transport overhead is Python method
dispatch, not simulated network latency.

**Environment (this run):** Windows 11 build 10.0.26300; Intel64 Family 6
Model 154 Stepping 4; 12 logical CPUs; Python 3.12.8; liboqs-python
0.16.0.2; native liboqs 0.16.0; cryptography 50.0.2.

### 25.3 Benchmark results

100 samples each, nanoseconds (median / mean / p95 / min / max):

| Operation | Median | Mean | p95 | Min | Max |
| --- | ---: | ---: | ---: | ---: | ---: |
| ML-KEM-768 key generation | 89,600 | 99,995 | 127,100 | 80,000 | 422,900 |
| ML-KEM-768 encapsulation | 90,050 | 133,615 | 200,600 | 83,900 | 1,802,100 |
| ML-KEM-768 decapsulation | 36,500 | 38,537 | 41,800 | 35,700 | 102,200 |
| ML-DSA-65 key generation | 146,100 | 157,663 | 199,800 | 142,400 | 368,300 |
| ML-DSA-65 signing | 299,250 | 372,270 | 794,400 | 165,800 | 1,445,800 |
| ML-DSA-65 verification | 93,400 | 96,915 | 105,500 | 92,300 | 206,900 |
| HKDF-SHA256 derivation | 8,600 | 8,608 | 9,000 | 8,300 | 9,200 |
| Complete authenticated handshake | 1,602,100 | 1,761,066 | 2,673,900 | 1,120,200 | 4,560,700 |
| Session establishment | 1,674,100 | 1,813,065 | 2,325,300 | 1,307,900 | 5,119,900 |
| Session rotation | 1,621,700 | 1,740,651 | 2,594,600 | 1,200,600 | 4,559,200 |
| QKD-to-PQC fallback recovery | 1,860,950 | 1,982,110 | 2,981,600 | 1,270,000 | 4,185,600 |

Fallback phases (median ns): key issue/decision 1,805,800; peer key
retrieval 31,650; P6 AES-GCM delivery 23,200. Fallback is measured from
QKD availability detection through P6 AES-GCM authentication and
payload validation (100/100 verified). The emulated QKD pool was
unavailable, so P5 selected authorized PQC fallback each time.

### 25.4 Standardized object sizes (verified)

| Object | Bytes |
| --- | ---: |
| ML-KEM-768 encapsulation (public) key | 1184 |
| ML-KEM-768 decapsulation (private) key | 2400 |
| ML-KEM-768 KEM ciphertext | 1088 |
| ML-KEM-768 shared secret | 32 |
| ML-DSA-65 public key | 1952 |
| ML-DSA-65 private key | 4032 |
| ML-DSA-65 signature | 3309 |
| HKDF-SHA256 salt / output | 32 / 32 |

### 25.5 Handshake transmission sizes (measured)

| Component | Bytes |
| --- | ---: |
| Offer payload | 2805 |
| Offer ML-DSA-65 signature | 3309 |
| Response payload | 2696 |
| Response ML-DSA-65 signature | 3309 |
| Confirmation MAC | 32 |
| Transcript hash | 32 |
| **Total handshake bytes** | **12151** |

Payload sizes depend on identifier/session lengths; the KEM public key
(1184 B) and ciphertext (1088 B) are carried inside the offer/response.

### 25.6 Architecture and API summary

| Layer | Responsibility |
| --- | --- |
| `app.security.pqc` | `MLKEMProvider.metadata()`, `create_receiver()`, `encapsulate(pk)`; `MLKEMReceiver.generate_keypair()`, `public_key`, `decapsulate(ct)`, `close()` |
| `app.security.authentication` | `MLDSASigningKey.generate()`, `public_key`, `sign(msg)`, `metadata()`; `verify_signature(pk, msg, sig)`; out-of-band `TrustStore` |
| `app.security.key_derivation` | `SessionContext`; `derive_session_key`, `derive_directional_session_keys`, `derive_confirmation_key` |
| `app.security.handshake` | `HandshakeEndpoint.create_offer(session_id, peer_id, link_id=None)`, `accept_offer`, `finalize_handshake`, `confirm_session`, `close` |
| `app.security.session` | `SessionManager.establish(peer_id, link_id=...)`, `accept_offer`, `receive_confirmation`, `get_key`, `rotate`, `close`, `expire_sessions` |
| `app.security.pqc_provider` | P5 `KeyProvider` (`source=PQC`, `get_key`, `get_key_by_id`, `is_available`) plus directional/rotate/invalidate extensions and link-bound sessions |
| `app.security.communication_adapter` | Endpoint-local TX/RX key views for P6 |

Setup/environment commands remain in sections 6–10. Integration contracts:
P5 `security/pqc_bridge.py` routes a central `KeyManager` to endpoint-local
providers; P6 consumes adapter keys through `security.encryption.Traffic`.
All sessions/keys are bound to `link_id` (section 24).

### 25.7 Security guarantees and honest distinctions

- Genuine ML-KEM-768 (FIPS 203), ML-DSA-65 (FIPS 204), HKDF-SHA256
  (RFC 5869), and P6 AES-256-GCM; no custom cryptography.
- ML-DSA signatures, canonical transcript binding, HKDF salt = transcript
  hash, and HMAC mutual confirmation precede key release.
- Directional key separation and `link_id` binding prevent cross-direction
  and cross-link reuse; duplicate/reversed endpoint pairs are link-bound.
- Fail closed: invalid signatures/transcripts, wrong receiver/ciphertext,
  bad AAD/keys, replay, expired/closed/unbound sessions, and unauthorized
  fallback are rejected. No plaintext fallback.
- **Real integration:** P5 KeyManager/bridge and P6 AES-GCM/replay for
  fallback and post-fallback traffic. The P4-09 stub remains only in its
  isolated historical tests.
- **Emulated, not physical:** QKD is P5's BB84 emulator with synthetic
  data; no photons, certified hardware, or physical QKD.
- **Lab, not operational:** single Windows machine, in-process transport,
  synthetic identities; timings are not satellite link latency.

### 25.8 Known limitations

- liboqs is not a FIPS-certified cryptographic module; this is a hackathon
  proof of concept, not a production-certified system.
- Python cannot guarantee zeroization of immutable secret bytes.
- No production network transport, persistence, remote session-close,
  nonce/AAD ownership in P4, or QKD key-pool policy.
- Benchmark results are one machine/run; use them for relative laboratory
  comparison, not operational SLAs.
- pytest-cov is not installed, so coverage percentage is unavailable.
- Not a formal cryptographic protocol proof.

### 25.9 Validation summary

- Benchmark: **100/100** fallback deliveries validated; JSON schema and
  all standardized sizes verified.
- Full P4 regression: **160 passed**.
- Combined P4 + P5 security: **413 passed**, 0 skipped (1 Starlette
  deprecation warning from FastAPI TestClient/httpx).
- P5 bridge + integration + demo: **18 passed**.
- P4↔P6 lab: **1 passed**.
- P5 contract + KeyManager: **50 passed**.
- Pyright 1.1.414 on benchmark/tests: **0 errors, 0 warnings**.
- Environment: READY.

## 26. Cross-team integration status (2026-11-28)

**Status: P4 complete; cross-team wiring remains with the owning
workstreams.** This section records P1's integration update and the
repository state on this branch. Test totals in sections 24–25 remain the
P4 checkpoints from those tasks.

### 26.1 P1 platform checkpoint

P1 reports that the backend/API/SQLite/orchestration/Docker stack is
operational, and that Import → Detect → Protect → Retest runs with P6's
real AES-256-GCM data plane and P4's authenticated PQC exchange when
native liboqs is available. P2's graph/Galileo evidence is integrated, and
issue #29 (live QKD metadata and the emulated lab outage) is resolved.
P1's checkpoint reported **603/603 tests**.

Verified on this Windows host at master `183dbe4`, after the P4 and P3
optimizer merges (PR #45 and PR #46):

| Scope | Result |
| --- | ---: |
| P4 suite | **160 passed** |
| `backend/tests` + `tests/security` | **417 passed** |
| Full repository | **673 passed, 1 skipped** |

The single skip is
`tests/backend/test_lab_integration.py::test_real_civilian_plaintext_to_secure_delivery[pqc]`.
P1's `native_liboqs_present()` probe checks `find_library("oqs")` and
`liboqs.so`; it does not detect the Windows native liboqs build that P4
uses through `liboqs-python`. P4's own ML-KEM/ML-DSA tests pass on the same
host. On P1's Linux environment the probe resolves and the P1 PQC lab test
runs. P1's 603-test checkpoint predates the latest optimizer/frontend
merges; current master collects 674 tests.

### 26.2 P4 handoff available to the integration

- **P5:** `PQCKeyProvider` implements `KeyProvider` with
  `source=KeySource.PQC`, one-time key delivery, directional keys, and
  link-bound sessions. `security/pqc_bridge.py` routes P5's central
  `KeyManager` to endpoint-local P4 providers and already carries link
  IDs.
- **P6:** `CommunicationKeyAdapter` exposes endpoint-local TX/RX keys only
  for ACTIVE sessions; `backend/app/security/p6_transport.py` feeds
  AES-256-GCM. P4 never owns nonce construction, AAD, replay state, or
  bulk encryption.
- **P1:** `orchestration/adapters/lab.py` uses P4's authenticated exchange
  for Detect → Protect → Retest. The P5 provider path enforces `link_id`;
  P1's `P4LabExchange` path currently calls `create_offer(session_id,
  receiver)` without a link ID.
- **P2/P8 evidence:** P4/P6 lab observations expose `delivery_id`,
  `receiver_outcome`, `payload_matches`, and evidence reference
  `lab:<delivery_id>`.

### 26.3 Open cross-team dependencies

| Owner | Dependency | Current state and P4 note |
| --- | --- | --- |
| P1 + P3 | Recovery optimizer | P3's optimizer is on master (PR #46), but the demo `Integrations` bind only `graph_risks`, `scan`, `protect`, and `retest`. `Integrations.optimize` remains unbound, and `api/WORKFLOW.md` still lists real graph eligibility and P5 policy constraints as pending. |
| P1 + P5 + P6 | Route → link → key mapping | Agree on one topology-route `link_id` passed consistently to P4. P4 exposes `PQCLink(link_id, endpoint_a, endpoint_b)`, `PQCKeyProvider`, and `CommunicationKeyAdapter`; P5's bridge already routes by link. P1's `P4LabExchange` path does not pass `link_id`, so link binding is not enforced on that path. |
| P1 + P7 | Topology demo endpoint | P7 currently imports a local fixture and consumes the existing `/api/topology` routes. `main.py` has no `/api/topology/demo` route yet. P4 has no UI scope. |
| P1 + P8 | Receiver-evidence reporting | `Integrations.report` is unbound in the demo. P8 needs to carry the existing receiver outcome, payload-match, and `lab:<delivery_id>` evidence into the report and certificate. |
| P1 | Windows native-liboqs detection | P1 owns `orchestration/adapters/pqc.py`. Extending `native_liboqs_present()` to recognize the Windows `liboqs.dll` and `OQS_INSTALL_PATH` would let P1's PQC lab integration test run on this host. P4 does not modify P1 code. |

### 26.4 Unchanged P4 boundaries

- QKD remains emulated by P5; no physical QKD or certified hardware.
- Laboratory, in-process transport only; no production network
  transport, persistence, remote session-close, or operational latency
  claims.
- No plaintext fallback. P4 derives 256-bit keys and hands them to P6;
  P4 does not perform bulk encryption.

## 27. Next task: P4-13

P4-13 is not started. The PQC subsystem, integrations, security regression
suite, benchmark, and documentation are complete for the current
laboratory architecture; production network/transport work remains out of
scope. The open items in section 26.3 belong to P1, P3, P5, P6, P7, and
P8.
