# RagbaarHCI Security Audit Report

**Assessment date:** 2026-12-27  
**Scope:** Repository source, tracked assets, local Python environment metadata, native build configuration, tests, and available repository release configuration.  
**Assessment type:** Initial source/configuration audit was read-only. Phase 1 remediation changes and evidence are recorded below; no EXE was built or packaged.

## Executive summary

**Release readiness: BLOCKED.** The initial audit confirmed file-controlled TinySoundFont table/reference indexing risks. Phase 1 now validates RIFF/table bounds, cross-table references, sample ranges and parser resource limits, and rejects malformed fixture files. The standalone unsanitized harness also loads both bundled SoundFonts. This substantially reduces the parser risk, but does not close the native memory-safety gate: ASan/UBSan, fuzzing and Windows PageHeap/Application Verifier have not been run.

Global input events now omit typed text and physical/VK identifiers from emitted records; the Settings UI discloses system-wide monitoring and Stop disables callback processing before hook shutdown. Simulated tests cover startup failure, duplicate starts, timeout/retry and shutdown failure reporting. Real Windows hook behavior and disclosure comprehension remain unverified.

Other material release gaps remain:

- There is no Python lockfile, C++ dependency commit pin, PyInstaller configuration, GitHub Actions workflow, signing process, release checksum, or provenance process in the tracked tree. The audited local environment cannot establish what a future EXE will contain.
- Bandit, pip-audit, cppcheck, clang-tidy and OSV-Scanner are unavailable in the local environment. `pip check` passed during the initial audit. A malformed-SF2 fuzz run and clean Windows package test were not performed.

The application code reviewed has no apparent application-layer network client, subprocess launch, persistence mechanism, registry modification, credential storage, or typed-text retrieval. JUCE disables CURL and its browser module in `audio/CMakeLists.txt`. These are source-review observations, not runtime network-monitoring results or a claim that dependencies are safe.

## Scope, method, and limitations

Reviewed tracked files include `main.py`, all `ragbaarhci/*.py`, tests, `requirements.txt`, `audio/CMakeLists.txt`, all native headers/sources/tests/demo code, `audio/third_party/tinysoundfont/tsf.h`, notices, and bundled `.sf2`, `.onnx`, `.npz`, and JSON assets. The repository tree has no `.github/workflows/`, PyInstaller spec, installer definition, requirements lockfile, or release script. Generated `.venv`, cache, and build directories were not treated as authoritative release inputs.

The review traced the actual path:

1. Windows `pynput` hooks call `InputCapture` only after the user activates Start.
2. Python creates `CapturedInput` records and emits them to the Qt UI and `MusicPlayback` queue.
3. `MusicPlayback` runs ONNX inference in a non-daemon worker and uses `ctypes.CDLL` to load the JUCE bridge DLL.
4. `ragbaar_audio_create` constructs `AudioEngine`, which loads the two SF2 files using `SoundFontPiano` and TinySoundFont.
5. Music commands enter a bounded MPSC queue and are consumed on the JUCE audio callback thread.

No potentially malicious sample was executed; no EXE was built; no destructive tests were run. The bundled ONNX model was not run as an audit test. Exact remote GitHub repository settings cannot be inspected from this checkout. Findings below distinguish source-confirmed behavior from constrained or unverified attack paths.

## Architecture and attack surface

### Assets and security properties

- User privacy: keyboard identifiers/event timing and coarse mouse events; no need to protect a password or typed text from app-side storage because none is intentionally stored, but captured identifiers can reveal sequences.
- Integrity and availability: Python package, JUCE bridge, TinySoundFont parser, model/config/seed bank, and bundled SoundFonts.
- Release integrity: source revision, dependency resolution, native build, EXE/installer, signature, checksum, SBOM, and provenance.
- User session: app runs as the launching user; no administrator manifest/request was found.

### Trust boundaries

| Boundary | Data crossing it | Relevant controls / gaps |
|---|---|---|
| Windows desktop -> `pynput` -> Python | global key press/release, mouse button, scroll, sampled direction | Starts by user action; emitted keyboard records use opaque tokens and coarse classes; temporary key IDs are only used for release pairing; password fields are not excluded. |
| Python assets -> NumPy / ONNX Runtime | bundled JSON, compressed NPZ, ONNX graph | NPZ uses `allow_pickle=False`; asset shape is partially validated; bundled-only paths in current app; no authenticity/size validation. |
| Python -> `ctypes` -> C ABI -> JUCE | paths, MIDI-like integers/floats, opaque engine pointer | Python sets `argtypes`; bridge checks null pointers and clamps some values; non-null pointer validity is caller contract; floats are not explicitly finite-checked. |
| SF2 bytes -> TinySoundFont C++ | RIFF chunk sizes, hydra indices, sample offsets, metadata | Phase 1 validates RIFF/table/reference/sample ranges and enforces parser resource limits; sanitizer/fuzz verification remains open. |
| Build host -> PyPI/GitHub/CMake FetchContent | package downloads and JUCE source | Python requirements are ranges without hashes; JUCE is a tag rather than a commit hash; no CI workflow or dependency lock. |
| Publisher -> GitHub Releases -> recipient | executable, dependencies, assets, license notices | No release automation, signature, checksum, SBOM publication, or attestation configuration exists in tracked source. |

### Threat model (STRIDE)

| Threat / STRIDE | Credible scenario | Assessment |
|---|---|---|
| Spoofing | A substituted bridge DLL or release binary impersonates RagbaarHCI. | No signature/provenance procedure is present. The main bridge path is absolute relative to the source tree, which is preferable to CWD lookup, but no packaged DLL was available to inspect. |
| Tampering | A compromised PyPI dependency or changed JUCE tag enters a build; an SF2/model is replaced in a mutable distribution directory. | Credible supply-chain and local-integrity risks. Dependencies are not hash-locked; parser references are now validated, but asset authenticity and package integrity are not established. |
| Repudiation | Publisher cannot prove which source/dependencies produced an EXE. | No build provenance, attestation, signed tag policy, or release artifact process was found. |
| Information disclosure | During listening, global input categories are processed in memory; a public checkout exposes a developer-specific absolute path in VS Code settings. | Emitted keyboard events no longer include key IDs or text. No disk/network event capture was found; `.vscode/settings.json` still discloses a local path. |
| Denial of service | Malformed/oversized SF2 causes excessive allocation, native parser failure, or a crash; event floods fill the bounded playback queue. | Parser now enforces size, table, sample, region and work limits and validates references; sanitizer/fuzz verification remains outstanding. Playback queue is bounded at 256; overflow drops events, which bounds memory. |
| Elevation of privilege | A parser memory error or planted DLL leads to code execution as the app user; local attacker attempts to gain admin. | Native memory-safety risk is real when crafted input reaches the parser, but no exploit or privilege escalation was demonstrated. App does not request admin. The described path grants at most the current process's privileges absent a separate elevation mechanism. |

### Attacker assumptions

1. A malicious input provider can cause keys/mouse events while the user has opted into listening.
2. A local attacker may be able to modify files in a user-writable application directory or supply a modified build/artifact; that does not automatically grant elevation.
3. A compromised dependency source, dependency maintainer, tag, build runner, or release credential may influence the published artifact.
4. Current UI has no user-selected SF2 loader; normal app paths are the two bundled SoundFonts. Arbitrary user file loading is not a demonstrated UI feature.

## Findings

### RAG-001 — SF2 parser trusts file-controlled hydra indices

- **Severity:** High (native memory-safety; malformed-file reachability is constrained but credible)
- **Status:** Original unsafe indexing was confirmed. Phase 1 hardening is implemented in `audio/third_party/tinysoundfont/tsf.h`; malformed regression cases and both bundled SF2 compatibility loads pass in the focused native harness. ASan/UBSan and Windows-specific verification remain unavailable, so do not treat this as release-verified.
- **Affected code:** `audio/third_party/tinysoundfont/tsf.h:276-277` (limits), `372-419` (bounded streams), `447-507` (table/reference validation), `575-600` (RIFF boundaries), `817-980` (preset traversal and sample range checks), `1120-1150` (sample allocation), `1492-1597` (load/cleanup), `1419-1465` (interpolation). Call path remains `audio/src/SoundFontPiano.cpp:25-30` and `audio/src/AudioBridge.cpp:32-41`.
- **Evidence:** Before remediation, hydra indices were unvalidated and table reads ignored short reads. The loader now enforces a 128 MiB file/chunk ceiling, 32M sample ceiling, 65,536-record table ceiling, 4,097 preset/instrument ceiling, a 250k total region cap and bounded parser-work budget. It requires exact reads/skips, RIFF child boundaries and padding, unique/complete hydra tables, monotonic in-range terminal indices, valid instrument/sample references, and sample/loop ranges before preset traversal. Partial state uses one cleanup path; `tsf_close` accepts partially initialized objects. Voice interpolation clamps its neighbor at the sample-buffer end.
- **Original attack scenario (before remediation):** A crafted or substituted SF2 was supplied to the bridge's path argument or replaced a bundled SoundFont in a modifiable distribution location. TinySoundFont processed it during audio-engine initialization. The ordinary Python app uses fixed repository-relative bundled paths and has no SF2 picker, reducing exposure; that reachability constraint remains.
- **Impact:** At minimum, a crash/denial of service. Out-of-range references can read outside heap-allocated tables; malformed zone counts can also desynchronize allocation and writes. No arbitrary code execution has been proven here. If memory corruption is exploitable, it would run with the app user's rights.
- **Exploitability:** Requires the malformed asset to reach native parsing; no remote/network delivery path exists in the app source. The exported `ragbaar_audio_create` accepts caller-supplied paths. No crafted file was executed.
- **External corroboration:** Upstream TinySoundFont issue reports include [#123](https://github.com/schellingb/TinySoundFont/issues/123), [#128](https://github.com/schellingb/TinySoundFont/issues/128), and [#129](https://github.com/schellingb/TinySoundFont/issues/129), describing unchecked hydra/sample indices and out-of-bounds access. They are issue reports, not assigned CVEs or an independent exploit validation. The vendored code has the corresponding unchecked accesses.
- **Remediation status:** Implemented strict file/table/reference/sample validation and failure cleanup; see `audio/engine-tests/TinySoundFontParserSecurity.cpp`. Phase 2 added explicit malformed LIST/table/sample-boundary cases and 10,000 deterministic targeted mutations. The unsanitized harness rejected malformed fixtures and loaded both bundled SoundFonts; the bounded mutation run completed without a crash or timeout. It is not coverage-guided fuzzing. ASan/UBSan could not link because MinGW lacks `-lasan`/`-lubsan`; no Clang/Linux environment or Windows PageHeap run was available.
- **Release blocker:** **Yes, pending sanitizer/fuzz or PageHeap verification and target Windows validation.** The parser source is substantially hardened, but a plain unsanitized harness is not enough evidence to close a native memory-safety release gate.
- **CVSS 4.0:** Not assigned; no reproducible exploit, deployment-specific asset control, or demonstrated code execution was established.

### RAG-002 — Global input identifiers can reveal typed secrets; UI disclosure is insufficient

- **Severity:** Medium (privacy / information disclosure)
- **Status:** Original raw-key-ID forwarding was confirmed. Phase 1 now emits a generic `keyboard_activity` class and opaque per-press UUID token; raw physical/VK identity is confined to the temporary held-key map used to pair release events.
- **Affected code:** `ragbaarhci/input_capture.py:47-56`, `113-165`, `183-226`; forwarding remains at `ragbaarhci/ui.py:116-123`, while the settings disclosure is at `ragbaarhci/ui.py:460-472`.
- **Evidence/data behavior:** `KeyCode.char` is not read. UI and playback receive generic summary/class plus an opaque token, not a virtual-key ID. The raw key identifier is held temporarily only to associate a release; Stop clears it and disables event processing before requesting hook termination. Mouse coordinates are sampled only to derive direction and are not emitted; clicks/scroll/movement are coarse categories. No persistent event logging or network transmission was found in the reviewed source. The settings notice explicitly warns monitoring is global, includes password fields, describes transient data, and says events are not saved or sent.
- **Original attack scenario (before remediation):** User starts listening, then enters a password or sensitive text in another app. Global hooks collected key IDs regardless of focused application or password control; those identifiers and timing could reveal typed content. Current emitted records no longer contain key IDs or text, although global monitoring still observes activity in password fields.
- **Impact:** Current records retain event timing/coarse activity information in memory, not reconstructable key identifiers or typed text. System-wide monitoring still observes activity in password fields, so disclosure and a clear Stop/Exit affordance remain important.
- **Exploitability:** Monitoring is explicitly user-started and no persistence/network path is present. A person with access to the desktop during an active session can observe UI and app behavior. No hidden start or persistence mechanism was found.
- **Remediation status:** An accessible, persistent notice is available in Settings. Input callbacks are gated off immediately at Stop; opaque token pairing preserves press/release behavior without emitting key identities. Regression tests verify no `VK_` identifier or typed character enters emitted records, duplicate starts are refused, partial startup cleans up, and a timed-out listener cannot collect new events. The notice is in Settings rather than a mandatory first-run modal; product/privacy review must determine whether that disclosure placement is sufficient for the distribution jurisdictions.
- **Release blocker:** No confirmed text-collection or transmission path remains in reviewed code. Still require Windows 10/11 user validation of disclosure comprehension and hooks/Stop/Exit behavior before release.
- **CVSS 4.0:** Not applicable; privacy-by-design assessment rather than a remotely exploitable software defect.

### RAG-003 — Stop/Exit does not guarantee listener termination after timeout

- **Severity:** Medium (privacy lifecycle / reliability)
- **Status:** The confirmed false-success path is corrected. Actual pynput behavior after backend failure remains unverified on Windows.
- **Affected code:** `ragbaarhci/input_capture.py:54-165`; `ragbaarhci/ui.py:29-145`, `730-741`, `1460-1488`.
- **Evidence:** Listener shutdown still uses a bounded 3-second join. Phase 2 found and fixed a dispatch race: `_emit` had copied the callback then released `_lock`, allowing a saved callback to execute after `stop()` returned. A separate reentrant dispatch lock now serializes callback completion with Stop's disable transition. `CaptureWorker.shutdown` emits `stopped` only when there are no cleanup errors and neither listener nor music thread remains active. On failure, the app stays open, reports incomplete shutdown, disables Start, and permits retry by closing again. Fake-listener tests cover timeout/retry and partial initialization; a real current-host Start/Stop/Start cycle and offscreen UI Start/Stop/Exit were also exercised.
- **Original attack/scenario (before remediation):** A listener stalled or its backend failed while the user stopped monitoring or exited. The UI could signal shutdown completion even if `InputCapture.running` still reported active.
- **Residual impact:** Current code disables event processing and withholds shutdown completion when listener or music-worker cleanup fails. If an OS hook backend refuses to stop, monitoring could remain active until process termination; simulated tests do not establish Windows backend behavior.
- **Exploitability:** Requires an exceptional listener/backend failure or stall; not remotely triggerable from normal input based on reviewed code.
- **Remediation status:** Implemented as described above. Regression tests confirm dispatch is drained before Stop returns, later events are suppressed, held-key/mouse gesture state is cleared across restart, timeout is reported, and shutdown completion is withheld on cleanup error. Three actual listener start/stop cycles and one UI-worker Exit completed on the current Windows host; actual held-key shutdown and forced backend failure remain untested.
- **Release blocker:** Windows 10/11 validation remains required; do not close based only on simulated listener tests.
- **CVSS 4.0:** Not applicable; no reliable exploit path established.

### RAG-004 — Dependency and native-source resolution is not reproducible or integrity-pinned

- **Severity:** Medium (supply-chain weakness)
- **Status:** Confirmed configuration weakness.
- **Affected code:** `requirements.txt:1-4`; `audio/CMakeLists.txt:10-16`.
- **Evidence:** Python dependencies specify only lower/upper version ranges and no hashes. JUCE is fetched from `https://github.com/juce-framework/JUCE.git` using `GIT_TAG 8.0.8`, not an immutable commit SHA. No lockfile, dependency manifest for resolved native DLLs, or automated dependency review is present.
- **Attack scenario:** A compromised package/release, namespace/source confusion, or changed dependency tag influences a future developer build. Unpinned resolution also means two builds can contain different versions while sharing the same source revision.
- **Impact:** Compromised code can be incorporated into the release; inability to reproduce or quickly identify the exact shipped component versions.
- **Exploitability:** Requires upstream/source/maintainer compromise or a malicious release path; no current dependency CVE was validated by a compatible scanner in this audit.
- **Remediation:** Resolve and lock exact Python versions with hashes for each supported Windows/Python architecture. Pin JUCE to a reviewed full commit SHA and verify its origin/license. Record TinySoundFont provenance and hash. Produce an artifact-derived SBOM and run pip-audit/OSV and native dependency scans on release candidates. Do not blindly upgrade; test compatibility and license impact.
- **Release blocker:** **Yes for a public release process** until exact artifact dependency inventory and source provenance are recorded.
- **CVSS 4.0:** Not assigned; this is supply-chain hardening, not a known exploitable advisory.

### RAG-005 — No auditable CI/release controls or packaged EXE configuration

- **Severity:** Medium (release integrity / build assurance)
- **Status:** Confirmed absence from tracked repository; hosted repository settings are not accessible from this checkout.
- **Affected scope:** No `.github/workflows/`, PyInstaller spec, installer definition, release script, signing config, or release manifest in the tracked tree.
- **Evidence:** Full tracked-file inventory contains source, assets, CMake build config, and tests only. `audio/README.md` documents building JUCE from a tag but not the Windows executable packaging flow.
- **Scenario:** A release is built manually from an undocumented workstation, with an unknown set of DLLs/assets, then uploaded without provenance or a checksum/signature. A compromised or mistaken artifact cannot be tied to a reviewed source revision.
- **Impact:** Recipients cannot verify publisher identity, artifact integrity, build origin, or included components; accidental inclusion of local/development files is untested.
- **Exploitability:** Operational control weakness. No release artifact was available to inspect.
- **Remediation:** Establish a protected, least-privilege Windows build workflow, separate PR testing from release privileges, pin all Actions to full SHAs, build from a clean runner, test as standard user in clean Windows 10/11 VMs, generate SBOM/checksum/attestation, sign via a protected signing service, and publish verification instructions. Restrict release environment access and audit repository settings.
- **Release blocker:** **Yes** until a real artifact is built, inspected, tested, and delivered with integrity metadata.
- **CVSS 4.0:** Not applicable.

### RAG-006 — Workspace settings disclose developer-specific filesystem path

- **Severity:** Low (informational privacy disclosure)
- **Status:** Confirmed.
- **Affected code:** `.vscode/settings.json:2`.
- **Evidence:** A committed absolute path includes a Windows username and personal/institutional directory hierarchy.
- **Scenario/impact:** A public source checkout discloses local naming and project location metadata. No credential or direct account access is exposed by this path alone.
- **Remediation:** Replace the workspace-specific absolute path with a portable workspace-relative path or remove the setting before public release; consider reviewing repository history if the path is considered private.
- **Release blocker:** No.

### RAG-007 — C ABI does not reject non-finite floating-point arguments

- **Severity:** Low (native API hardening)
- **Status:** Confirmed validation gap; no current Python-controlled exploit path found.
- **Affected code:** `audio/src/AudioBridge.cpp:73-149`; `audio/src/AudioEngine.cpp:80-87` and 162-170.
- **Evidence:** Integer MIDI values are clamped or rejected, but `velocity`, `volume`, and `wetMix` are not explicitly checked for `NaN`/infinity before `juce::jlimit`/queue use. Python's current UI and playback values are bounded finite constants, so this is not shown to be reachable from ordinary UI input.
- **Impact:** A native API consumer passing NaN could yield invalid audio/DSP state or a denial of service; no memory corruption is established from this condition.
- **Remediation:** Reject non-finite floats at the C ABI before enqueue/state update; document valid ranges and handle ownership. Treat handles as opaque values that must originate from one successful create and be destroyed exactly once. Arbitrary non-null pointer validity cannot be safely checked in-process.
- **Release blocker:** No, unless this DLL is advertised as a public third-party API.
- **CVSS 4.0:** Not assigned.

## Python application security

- No `eval`, `exec`, pickle deserialization, unsafe archive extraction, subprocess, shell execution, environment-secret handling, or app network client was found in reviewed Python modules.
- NumPy reads the packaged seed bank with `allow_pickle=False`; configuration is fixed JSON; assets are resolved from `Path(__file__).resolve()` rather than CWD.
- `MusicPlayback` has a queue bound of 256 and drops non-release events on saturation. This constrains memory growth but can cause dropped musical events under input flood.
- Exceptions are surfaced to local UI status strings; no file logging or crash-report upload mechanism was found. Some exception messages can expose local asset paths to a person viewing the UI, but no external disclosure path was found.
- No persistent configuration or user-event storage is present in the reviewed app logic.

## Input-capture privacy assessment

| Captured item | Collected/processed | Persistence/network evidence |
|---|---|---|
| Keyboard | Physical/VK identifiers are used transiently only as keys in the held-key map to pair press and release. Emitted records contain an opaque per-press UUID token, generic keyboard activity class, and onset/release action; `KeyCode.char` is never read. | No persistent event log or network send was found. The temporary map is cleared on Stop. The UI warns that global monitoring includes password fields. |
| Mouse movement | Sampled at 80 ms; coordinates retained transiently for direction calculation; 18 px threshold; eight direction categories. | Coordinates are not included in emitted event objects. No persistence/network found. |
| Mouse clicks | Left/right/middle press/release only. | In memory only. |
| Scroll | Up/down pulse; rate-limited. | In memory only. |
| Clipboard/window/screen | Not read in reviewed source. | None found. |

The Start control makes the feature opt-in at session level. Stop disables event processing and clears transient key state before requesting listener shutdown. Pausing stops the music worker and attempts to stop listeners; collapsing the overlay does not stop capture. The accessible Settings notice explains global scope, password-field exposure, coarse event types, transient processing, and no saving or transmission. It is not a first-run confirmation; Windows user testing and a product/privacy decision on disclosure placement remain open.

## Native boundary, audio engine, and Windows

- `AudioBridge.cpp` checks null for most operation handles and catches C++ exceptions around `ragbaar_audio_create`; exported methods are `noexcept`. No evidence of a C++ exception intentionally crossing the ABI was found. `destroy` uses `delete` on the opaque pointer; arbitrary/stale/double-destroy pointers remain caller-contract violations and cannot be proven valid with a null check.
- MIDI channels/notes/pitch bend are clamped or range-checked. Instrument indexes are checked later in `InstrumentManager` before use. The command queue is bounded, fixed-size, MPSC, and audio callback is sole consumer. It processes at most 256 commands per rendered sub-block and uses a fallback all-notes-off mask when release commands cannot enqueue.
- Render buffers, voices, filters, and SoundFont voice pools are prepared before audio starts; no file operation was found in the audio callback. The callback's bounded loops and queue are favorable. Runtime race/deadlock behavior was not validated with sanitizers or stress testing.
- SF2 preset selection runs through the audio-thread command path; no lock is introduced by the application's queue. Audio device startup/shutdown was not tested on target hardware.
- The Python bridge locates the primary DLL by an absolute path rooted at the source checkout and loads it via `ctypes.CDLL`. This avoids an unqualified CWD lookup for the bridge itself. The packaged DLL dependency search behavior cannot be verified without the actual EXE/DLL. Use Python's secure Windows `LoadLibraryEx` defaults or explicit trusted DLL directories; never place unrelated writable DLL directories on the search path.
- No admin manifest/request, subprocess invocation, registry write, scheduled task, or persistence code was found. No runtime process/network/file-write monitoring was possible without building/running the package.
- CMake disables JUCE browser and CURL support. Application source contains no intentional network feature. Dependencies may still have their own behavior; no packaged runtime network trace was performed.

## Dependency and software supply-chain inventory

### Declared Python direct dependencies

| Package | Declared constraint | Observed local `.venv` version | Notes |
|---|---|---:|---|
| PySide6-Essentials | `>=6.7` | 6.12.1 | GUI framework; broad unbounded upper range. |
| pynput | `>=1.7.7` | 1.8.2 | Global keyboard/mouse hooks. |
| numpy | `>=1.26,<3` | 2.5.5 | Numerical arrays and NPZ loading. |
| onnxruntime | `>=1.20,<2` | 1.32.0 | CPU ONNX inference. |

Other packages observed in the local virtual environment are recorded in `SBOM.cdx.json`. This is an environment snapshot, not proof that those exact components are in a future release. The environment contains transitive packages including `flatbuffers`, `protobuf`, `packaging`, `six`, `shiboken6`, and others; there is no dependency lock or package-level relationship output.

### Native and build components

| Component | Version/source evidence | Status |
|---|---|---|
| JUCE | Git tag `8.0.8` in CMake; source fetched at configure | Tag is not an immutable SHA; exact commit not established. JUCE licensing noted in `audio/README.md` (AGPLv3 or commercial). |
| TinySoundFont | Vendored `tsf.h`, v0.9, MIT notice/license | No vendored upstream commit/hash provenance recorded. Parser concern RAG-001. |
| SF2 assets | FreePats piano (CC0 notice); TimGM6mb (GPL-2.0 notice) | Files are bundled; integrity hashes and full license compatibility review are absent. |
| ONNX/NPZ assets | `pop909.onnx`, `pop909_seeds.npz` | Model provenance, model license, reproducible export inputs, and integrity metadata are not documented. |
| CMake | local 4.2.3 | README requires 3.22+; local build was not run. |
| MSVC / Windows SDK | VS 2022 named in README | Actual compiler/SDK version not verified. |
| PyInstaller / installer | Not found | No packaging inventory possible. |

### Scanner status

- `pip check`: **passed** (`No broken requirements found`).
- Bandit **1.9.4** on Python **3.12.10**: one Low-severity, High-confidence B110 (`try/except/pass`) at `ragbaarhci/music_playback.py:421`. It wraps the optional status callback so callback failures do not terminate the music worker; this is a diagnostic-suppression weakness, not a confirmed security vulnerability. No production change was made.
- pip-audit **2.10.1**, OSV service: full scan of the current `.venv` installed `site-packages` (including installed transitive packages) returned **No known vulnerabilities found**. A separate no-dependency scan of four exact direct package versions also found none. This is only the local development environment and does not establish the future release resolution. The default PyPI-backed attempts timed out; `OSV-Scanner` CLI is not installed.
- `cppcheck`, `clang-tidy`, `cl.exe`/`dumpbin`, and `pytest` were not installed. No native DLL files were found in the repository to inspect; no compiled release binary exists.
- Secret scan: targeted patterns for common AWS access keys, GitHub token prefixes, and private-key PEM headers returned no filenames in tracked current files or searched Git history. This is not comprehensive secret scanning and does not rule out other token formats.
- GitHub repository alerts/settings and exact future artifact CVEs remain unverified. License compatibility for JUCE and GPL TimGM distribution still requires legal review.

## Packaging, CI/CD, and release assessment

No PyInstaller configuration exists, so one-file vs one-folder behavior, bundled DLL search paths, extraction directory security, excluded development modules, secret inclusion, and standard-user behavior cannot be assessed. Do not infer that the EXE is small, minimal, signed, or safe from the source tree alone. The model and SoundFonts are sizable runtime assets; ensure only required assets and runtime dependencies are packaged, with license notices.

There are no tracked GitHub Actions workflows. Thus workflow token permissions, third-party Action pinning, untrusted pull request execution, release-secret exposure, artifact upload integrity, or environment approvals are not applicable to current workflows but remain unimplemented future controls. Remote repository settings (Dependabot, secret scanning, push protection, CodeQL, branch protection, release permissions) were not visible and remain unverified.

No signature, SHA-256 manifest, SBOM publication, or artifact attestation was found. Authenticode signing should use an organization-managed certificate/service, never a committed key. Signing identifies publisher and integrity after signing; it does not attest that source is vulnerability-free. New publisher certificates/artifacts may still trigger SmartScreen warnings until reputation accrues.

## Phase 1–2 remediation verification

### Native parser

- Environment: Windows command reports `10.0.26300.10253`; registry reports Windows 10 Home, DisplayVersion 26H2, build 26300. CIM access was denied. MSYS2 UCRT64 GCC **14.2.0** is available; `clang++`, `cl.exe`, Docker/Podman and a WSL Linux distribution are not. `g++ -print-file-name=libasan.a` and `libubsan.a` returned unresolved library names.
- Unsanitized build: `g++ -std=c++17 -O1 audio/engine-tests/TinySoundFontParserSecurity.cpp -o .phase2-parser.exe` succeeded. Harness ran all existing cases plus explicit oversized `pdta`/`sdta` LIST chunks, partial table records, invalid sample ranges/rate, cross-table indices and truncated prefixes; both bundled SF2s loaded. Existing standalone native voice test also passed: `g++ -std=c++17 -O1 -I audio/third_party/tinysoundfont audio/engine-tests/TinySoundFontVoiceStealing.cpp -o .phase2-voice-stealing.exe`, then ran against `TimGM6mb.sf2` (`Sweep Pad note admitted at the 128-voice limit`).
- Targeted mutation run: 10,000 deterministic field-boundary/bit-flip/truncation mutations of the minimal valid SF2 seed; 8,835 rejected, 1,165 loaded and closed. Python `psutil` watchdog limit was 30 seconds and 256 MiB RSS; observed 0.156 seconds and peak 12,357,632 bytes. No crash, sanitizer report or timeout occurred. This was small-seed unsanitized mutation stress, not coverage-guided fuzzing or proof of parser safety.
- Sanitizer attempt: `g++ -std=c++17 -O1 -fsanitize=address -fsanitize=undefined audio/engine-tests/TinySoundFontParserSecurity.cpp -o .phase2-parser-sanitized.exe` failed at link with missing `-lasan` and `-lubsan`. No Clang/Linux environment was available, so ASan/UBSan, PageHeap and Application Verifier remain unrun. No sanitizer result can be claimed.

### Python, playback, and input lifecycle

- Full suite: `\.venv\Scripts\python.exe -m unittest discover -s tests` — **30 passed**. Focused commands: `\.venv\Scripts\python.exe -m unittest discover -s tests -p test_input_capture.py` — **10 passed**; `-p test_ui.py` — **6 passed**; `-p test_music_playback.py` — **11 passed**. `pip check` reported no broken requirements. The JUCE-backed native `AudioEnginePresets` test was not run: `audio/build` and `audio/build-mingw` are empty and JUCE was not fetched/built.
- Phase 2 found a real callback/Stop race in `InputCapture._emit`; the callback was copied under lock but invoked after releasing it. A deterministic reproduction showed it could be invoked after `stop()` returned. `ragbaarhci/input_capture.py` now serializes callback dispatch against Stop, and `tests/test_input_capture.py` contains in-flight callback and stale held-state regression tests.
- Current host real-listener test: three Start/Stop cycles returned with listeners active then inactive; callbacks after Stop were zero and the test retained no event contents. Offscreen Qt UI integration with a fake music backend exercised Start → Stop → Exit: listeners became inactive, the worker QThread exited, close was authorized, and 35 main-thread timer beats occurred. `QT_QPA_PLATFORM=offscreen` means this was not a visible interactive desktop test.
- No physical/synthetic keys or mouse buttons were held during the Windows test. Held-key clearing, startup failure and listener termination failure are simulated in unit tests only. No Windows 11 second-machine test or real hook-backend failure test was performed. Static review confirms no `KeyCode.char`, persistent input log, or network transmission path; runtime callbacks observed no input events during the short test.
- The stale initial edge expectation remains corrected to `right`. The brittle top-edge offscreen global-coordinate assertion remains removed; no production UI positioning change was made.

### Dependencies and static analysis

- Application venv: Python **3.12.10**, pip **26.3.1**, PySide6_Essentials **6.12.1**, pynput **1.8.2**, NumPy **2.5.5**, ONNX Runtime **1.32.0**. Direct licenses observed from package metadata: PySide6_Essentials LGPL-3.0-only OR GPL, pynput LGPLv3, NumPy BSD-3-Clause, ONNX Runtime MIT.
- Bandit **1.9.4** command: `\.phase2-audit-env\Scripts\python.exe -m bandit -r ragbaarhci`. One Low-severity, High-confidence B110 warning at `ragbaarhci/music_playback.py:421`, reviewed as intentional status-callback isolation rather than a confirmed security vulnerability. Scanner packages were installed only in a temporary audit venv, not application requirements.
- pip-audit **2.10.1** OSV command, run from `.phase2-audit-env`: `.\Scripts\pip-audit.exe --path ..\.venv\Lib\site-packages --vulnerability-service osv --timeout 30 --progress-spinner off`. It returned **No known vulnerabilities found** for the observed installed environment. The exact direct-package versions were separately scanned with `-r ..\.phase2-audit-requirements.txt --no-deps --disable-pip --vulnerability-service osv`; result was also no known vulnerabilities. PyPI-backed attempts timed out; standalone OSV-Scanner CLI, Cppcheck, clang-tidy and CodeQL were unavailable.
- Native inventory: CMake fetches JUCE tag `8.0.8` (not immutable); TinySoundFont is vendored v0.9 with MIT license. No native DLL was found in the repository. The existing `SBOM.cdx.json` is a local Python environment snapshot, **not** an SBOM for an EXE or release artifact.

No EXE was built or packaged. No Windows 11, clean-VM, audio-device integration, signed artifact, release provenance, or artifact-level dependency scan was performed.

## Prioritized remediation plan

1. **Before release:** Run the isolated parser harness under ASan/UBSan or Windows PageHeap/Application Verifier and add coverage-guided fuzzing where supported; review/triage findings. Current ordinary harness and bundled-SF2 compatibility checks pass, but this native memory-safety gate remains open.
2. **Before release:** Verify Start/Stop/restart/Exit, partial startup, listener timeout/retry, and disclosure comprehension on supported Windows 10/11 desktops.
3. **Before release:** Establish a real Windows release build, package inventory, standard-user clean VM testing, artifact checksums, SBOM, provenance, and signing. Do not publish an artifact that has not been inspected.
4. **Before release:** Pin Python dependencies with hashes and pin JUCE to a reviewed commit; scan advisories using available release tooling.
5. Remove committed personal absolute path and document ONNX model provenance/license and asset hashes.
6. Add C ABI non-finite float validation and API ownership/range contract, especially if DLL is distributed as a reusable API.

## Remaining risks and decision

The highest residual source-level concern remains whether the TinySoundFont parser is memory-safe under instrumented fuzzing and target Windows builds. The bounded mutation run and valid-asset tests found no crash, but were unsanitized and limited to a small synthetic seed. Current-host hooks and UI worker shutdown passed normal-path checks, but physical held-key behavior, actual backend failure, Windows 11, and visible desktop disclosure were not verified. Dependency scans found no known advisories in the observed environment, but there is no lockfile and no release artifact to scan.

**Decision: BLOCKED.** The SF2 parser has been substantially hardened and regression-tested, input event records no longer expose key IDs/text, and shutdown no longer reports success after errors; however, sanitizer/PageHeap verification and target Windows lifecycle validation are outstanding, and there is still no tested/signed release pipeline or artifact. This is not a claim that the application is vulnerability-free or that an exploit was demonstrated. Reassess only after the remaining gates have evidence.

## References

- [NIST SSDF SP 800-218](https://csrc.nist.gov/pubs/sp/800/218/final)
- [OWASP ASVS](https://asvs.owasp.org/)
- [OWASP Secure Code Review Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Secure_Code_Review_Cheat_Sheet.html)
- [OWASP Input Validation Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html)
- [OWASP Path Traversal Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Path_Traversal_Prevention_Cheat_Sheet.html)
- [Microsoft DLL Security](https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-security)
- [GitHub Actions Secure Use](https://docs.github.com/en/actions/reference/security/secure-use)
- [GitHub Artifact Attestations](https://docs.github.com/en/actions/concepts/security/artifact-attestations)
- [Microsoft Windows Code Signing](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options)
- [TinySoundFont upstream issue #123](https://github.com/schellingb/TinySoundFont/issues/123), [#128](https://github.com/schellingb/TinySoundFont/issues/128), [#129](https://github.com/schellingb/TinySoundFont/issues/129)
