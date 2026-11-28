# P4 — Post-Quantum Cryptography (PQC)

> **Status:** P4-01 (environment setup) and P4-02 (ML-KEM-768 smoke test)
> are complete on Windows. The reusable PQC provider, authentication, key
> derivation, and session modules are **not implemented yet**; they are
> added incrementally from P4-03 onward.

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

After P4-01:

```text
fmi-space-project/
├── .gitignore
├── README.md
├── requirements.txt
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   └── security/
│   │       └── __init__.py          # package marker only
│   └── tests/
│       └── test_ml_kem_smoke.py     # P4-02 automated tests
├── docs/
│   └── PQC.md                       # this document
└── scripts/
    ├── check_pqc_environment.py     # environment verification
    └── ml_kem_smoke_test.py         # P4-02 demonstration script
```

Planned for later P4 tasks (not created yet):

```text
backend/app/security/pqc.py              # P4-03 provider abstraction
backend/app/security/authentication.py   # later task
backend/app/security/key_derivation.py   # later task
backend/app/security/session.py          # later task
backend/tests/test_pqc.py                # P4-03 provider tests
benchmarks/pqc_benchmark.py              # later task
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
- No PQC provider, authentication, key-derivation, or session code exists
  yet. The `backend/app/security` package contains only a marker file;
  P4-02 adds a standalone smoke-test script and test module, not a
  reusable provider.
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

P4-03 — ML-KEM Provider: wrap these verified operations in a reusable
provider abstraction under `backend/app/security/pqc.py`, with a stable
interface for P5/P6, explicit error types, and provider-level tests.

## 16. Next task: P4-03 — ML-KEM Provider

P4-03 will implement the reusable provider abstraction on top of the
verified liboqs operations. It must not turn the raw KEM secret into
session keys without the agreed HKDF layout, and it must not add
authentication claims until ML-DSA is implemented. Session management,
QKD integration, and AES-GCM integration remain out of scope until their
respective tasks.
