# RagbaarHCI Pre-release Security Checklist

Use this as a release gate for every Windows EXE/installer. **Current audit status is shown where verified; unresolved items must remain open until evidence is attached.**

## Source and threat model

- [x] Identify Python entry point, Python modules, native C++/JUCE bridge, TinySoundFont, bundled assets, tests, and CMake build definition.
- [x] Trace Windows input hooks -> Python UI/playback -> ctypes C ABI -> command queue -> JUCE audio callback.
- [x] Confirm no checked-in `.github/workflows/`, PyInstaller spec, installer definition, or release script exists.
- [ ] Record an owner and acceptance for each STRIDE risk in `SECURITY_AUDIT_REPORT.md`.
- [ ] Review changes to trust boundaries, user-file parsers, network behavior, or permissions during every release.

## Privacy and global input capture

- [x] Add an accessible Settings disclosure: capture is system-wide while active, includes other apps/password fields, reports only opaque key tokens/coarse classes, and does not save or transmit event data. Decide before release whether Settings placement is sufficient or a first-run confirmation is required.
- [x] Preserve user-controlled Start/Stop/Exit; Start is explicit and the UI exposes active playback state. Verify conspicuousness on Windows before release.
- [ ] On a standard Windows 10/11 desktop, verify Start does not capture before click; Stop promptly stops keyboard and mouse hooks; restart works; Exit leaves no process/listener; collapse behavior is disclosed.
- [x] Add simulated cleanup failure/stalled-listener coverage. Shutdown completion is withheld unless listeners and music worker stop; Windows backend behavior remains unverified.
- [x] Verify `KeyCode.char` is never read, raw coordinates are not emitted, and key IDs/text are not in forwarded records. No app event logs, telemetry, or network path was found in reviewed source.
- [x] Add the Settings notice and align its wording with actual captured/forwarded fields.
- [x] Keep the playback event queue bounded; keyboard identifiers remain only in the transient held-key map required for release pairing, which Stop clears.

## SF2 and native parser safety — RELEASE BLOCKER

- [x] Add complete RIFF/table/reference/sample range validation, exact reads, checked resource limits, and failure cleanup to TinySoundFont; see the Phase 1 source patch and parser harness.
- [x] Enforce a 128 MiB SF2 size cap, 32M sample cap, bounded hydra table counts, preset/instrument caps, parser-work budget, and 250k total-region cap.
- [ ] Ensure no user-supplied or mutable unverified SF2 reaches native parsing in the release.
- [ ] Fuzz SF2 loading in an isolated disposable environment with ASan/UBSan or Windows PageHeap/Application Verifier; keep crash artifacts out of the developer profile.
- [x] Add standalone malformed/truncated fixture tests for invalid table indices/references/offsets, oversized counts, RIFF size overflow, and empty required tables. A high-memory allocation attack and sanitizer run remain outstanding.
- [ ] Verify TinySoundFont origin, immutable version/commit SHA, local patch diff, MIT notice, and reported upstream issues (#123/#128/#129).
- [ ] Confirm all C ABI functions reject invalid ranges and non-finite floats; document handle ownership and call order.
- [ ] Do not cross C ABI with C++ exceptions. Verify this in code review and native tests.
- [ ] Verify audio callback has no filesystem access, unbounded work, or newly introduced blocking locks/allocations.
- [ ] Test engine startup/shutdown, command-queue saturation, audio-device loss, instrument changes, and all-notes-off under stress.

## Python, files, secrets, and configuration

- [x] No direct `eval`, `exec`, pickle, subprocess, shell command, archive extraction, or application network client found in reviewed source.
- [x] Seed NPZ loading uses `allow_pickle=False`; asset lookup is based on module paths, not current working directory.
- [ ] Add size/dimension/resource caps for packaged ONNX, NPZ, JSON, and SF2 inputs where appropriate.
- [ ] Verify generated/config files use user-scoped app-data locations with restrictive defaults; no user data is currently persisted by reviewed app logic.
- [ ] Run a full secret scanner over current files and Git history; investigate findings without copying secrets into reports.
- [ ] Remove `.vscode/settings.json` absolute developer path from public source or make it portable.
- [ ] Document model and dataset provenance, licenses, and reproducible export inputs.
- [ ] Confirm exceptions/status do not expose sensitive data outside the local UI and no crash reporting is enabled unexpectedly.

## Python and native dependency security

- [ ] Replace `requirements.txt` ranges as release resolver input with a tested lock per Python/platform, including package hashes and transitive dependencies.
- [ ] Pin JUCE to a reviewed full commit SHA; verify repository, release source, and licensing obligations.
- [ ] Record TinySoundFont immutable source revision and hash; no unreviewed copy/paste updates.
- [ ] Inventory exact Python wheels, native DLLs, MSVC runtime, JUCE, model, SF2, build tools, and packaging tools for the release artifact.
- [ ] Run `pip-audit` and OSV-Scanner against the resolved lock; triage every advisory by affected version and reachable use.
- [ ] Run Bandit on Python and Cppcheck/clang-tidy/CodeQL or equivalent on native source; review, do not blindly suppress findings.
- [ ] Run dependency/license policy checks; verify JUCE AGPLv3/commercial terms and TimGM GPL-2.0 asset distribution obligations.
- [ ] Publish artifact-derived CycloneDX/SPDX SBOM. Do not use the audit-time `SBOM.cdx.json` environment snapshot as the final release SBOM.
- [ ] Enable Dependabot alerts/updates and Dependency Review where supported; review update PRs for compatibility before merging.

## Windows, packaging, and runtime

- [ ] Build on a clean supported Windows runner using a standard user; do not require administrator rights.
- [ ] Create and review the PyInstaller spec/installer definition. Bundle only required modules, assets, notices, and legitimate native dependencies.
- [ ] Verify no secrets, test tools, local caches, `.venv`, source build trees, or developer-specific paths are packaged.
- [ ] Load the primary DLL from an explicit trusted location and restrict dependent-DLL lookup to trusted directories (`LOAD_LIBRARY_SEARCH_*`/secure Python `ctypes` behavior).
- [ ] Test with malicious current working directory and writable sibling directories for DLL planting; inspect dependent DLL names and origins.
- [ ] Test one-folder and/or one-file package behavior as relevant. For one-file, review temporary extraction location, ACLs, cleanup, and DLL loading; do not rely on bytecode obfuscation for integrity.
- [ ] Test the actual packaged artifact in a clean Windows 10 and Windows 11 VM under standard user permissions.
- [ ] Observe process creation, outbound connections, file writes, registry writes, and persistence in the clean VM; investigate any unexpected activity.
- [ ] Confirm no network access is needed for core runtime and no telemetry/updater appears in the package.
- [ ] Verify built-in UI/audio/input behavior and app shutdown on target hardware/audio devices.

## GitHub repository and CI/CD

- [ ] Use protected branches/tags and reviewed release commits; restrict who can publish releases.
- [ ] Default workflow token permissions to read-only; grant narrow job-level permissions only where needed.
- [ ] Pin third-party Actions to verified full commit SHAs; review their source and update cadence.
- [ ] Do not execute untrusted pull-request code in privileged `pull_request_target` workflows or expose release secrets to PR jobs.
- [ ] Keep release/signing jobs separate from ordinary tests; use protected environments and required approvals.
- [ ] Add CodeQL for Python/C++ and Dependency Review for pull requests where available.
- [ ] Enable secret scanning and push protection where repository plan/settings support them.
- [ ] Configure Dependabot for Python/GitHub Actions and review updates.
- [ ] Generate build provenance/attestation from the trusted release workflow; verify it after upload.
- [ ] Confirm release artifacts contain only intended files; do not upload broad workspace globs.

## Release integrity and maintenance

- [ ] Assign a version, source tag, release notes, and supported-platform statement.
- [ ] Build from clean source with locked dependencies and recorded toolchain versions.
- [ ] Generate SBOM from the actual package and scan the package/DLLs for vulnerabilities.
- [ ] Sign EXE/installer with an approved Authenticode certificate or managed signing service; never commit private keys.
- [ ] Verify signature and timestamp (`signtool verify /pa /all` and `Get-AuthenticodeSignature`).
- [ ] Generate SHA-256 checksums (`Get-FileHash -Algorithm SHA256`) and publish a checksum file plus verification instructions.
- [ ] Publish GitHub artifact attestation/provenance and document how to verify it.
- [ ] Explain SmartScreen first-download warnings; a signature does not guarantee immediate reputation or absence of vulnerabilities.
- [ ] Publish exact SBOM, licenses/notices, signature, checksums, provenance, and release notes beside the binary.
- [ ] After release, monitor advisories, dependency updates, security reports, and signing certificate validity; define response and revocation procedures.

## Phase 1–2 remediation evidence/status snapshot

- Full Python suite: `\.venv\Scripts\python.exe -m unittest discover -s tests` — **30 passed**. Focused input capture — **10 passed**; UI — **6 passed**; music playback — **11 passed**. `pip check` passed.
- Native parser harness compiled with MSYS2 UCRT64 GCC 14.2.0 and passed malformed fixtures plus both bundled SoundFont loads. Existing `TinySoundFontVoiceStealing.cpp` native test also passed against `TimGM6mb.sf2`. Bounded mutation stress ran 10,000 cases under a 30-second / 256-MiB RSS watchdog: 8,835 rejected, 1,165 loaded, no crash/timeout, observed peak RSS about 11.8 MiB. This run was **unsanitized**, not coverage-guided fuzzing.
- ASan/UBSan link attempt failed because `-lasan` / `-lubsan` are absent. No Clang, WSL Linux distribution, PageHeap or Application Verifier was available; sanitizer verification remains open.
- Current-host Windows listener Start/Stop/Start cycles passed three times; offscreen UI-worker Start → Stop → Exit terminated the worker and kept the main-thread timer responsive. Registry reported Windows 10 Home, 26H2, build 26300; no Windows 11 second-machine test. Physical held-key shutdown and real backend failure are not validated; those cases are simulated in tests.
- A concrete `_emit`/Stop race was reproduced and fixed by serializing callback dispatch with Stop; regression tests cover an in-flight callback and clearing held keyboard/mouse state before restart.
- Bandit 1.9.4 reported one reviewed Low B110 warning at `ragbaarhci/music_playback.py:421`. pip-audit 2.10.1 using OSV found no known vulnerabilities in the observed application venv; standalone OSV-Scanner, Cppcheck and clang-tidy were unavailable. No release lock or artifact was scanned. The existing `SBOM.cdx.json` is not an artifact SBOM.
- The stale initial-edge test expects `right`; the flaky duplicate top-edge offscreen global-coordinate assertion remains removed. All-edge snap and general expansion checks remain. No production UI positioning behavior changed.
- No EXE was built or packaged. No clean-VM, Windows 11, signing, release attestation, or artifact-derived SBOM check was performed. `SBOM.cdx.json` remains only a local environment snapshot.
- Current release readiness: **BLOCKED** pending sanitizer-equivalent native parser validation, target Windows lifecycle coverage, and artifact/release assurance.
