# RagbaarHCI Secure Windows Release Guide

This guide defines the required process before publishing a Windows EXE/installer. The repository currently has no PyInstaller spec, GitHub Actions workflow, signing setup, or release script. The steps below are a target procedure, not evidence that a secure release pipeline already exists.

## 1. Release gates

Do not publish until all are true:

1. RAG-001 in `SECURITY_AUDIT_REPORT.md` is closed only after malformed SF2 fixtures and valid bundled SoundFonts pass the standalone parser harness under ASan/UBSan or Windows PageHeap/Application Verifier, with fuzz/regression results reviewed. The current Phase 1 harness passes without sanitizers; that is not yet release-gate evidence.
2. In-app global-input disclosure and reliable Stop/Exit behavior are validated on Windows 10 and Windows 11.
3. A real package has been built on a clean Windows runner, inspected, and tested as a standard user.
4. Python and native dependencies are resolved immutably; the package has an exact SBOM and passed vulnerability/license review.
5. The release artifact is signed, checksummed, and accompanied by provenance/attestation and verification instructions.

## 2. Source and dependency preparation

- Release only from a reviewed, protected Git tag that refers to the intended commit. Keep testing workflows unprivileged and separate from release publishing.
- Resolve the `requirements.txt` ranges into a tested lock for the supported Windows/Python architecture(s). Lock transitive dependencies and wheel hashes; install in CI using hash enforcement (for example, pip's `--require-hashes`). Keep platform-specific locks if wheels differ.
- Review dependency updates for compatibility and advisories. Run pip-audit and OSV-Scanner against the actual locked environment; document exceptions with owner and expiry.
- Change the JUCE FetchContent reference from movable tag-only resolution to a reviewed full commit SHA. Record the source URL, commit SHA, license mode, and exact build options. Verify any license obligations before release.
- Record the vendored TinySoundFont upstream commit/hash and local changes. Ensure parser hardening is tested and no unresolved out-of-bounds issue applies to the built source.
- Record MSVC, Windows SDK, CMake, Python, PyInstaller, and installer versions. Build only on a clean trusted runner; do not use a developer `.venv` or cache as release input.
- Verify `pop909.onnx`, `pop909_seeds.npz`, both SF2s, notices, and icon assets are the intended versions. Record source and licensing for the model/dataset as well as the audio assets.

## 3. Build and package

1. Start from a clean checkout of the protected release tag.
2. Install exact, hash-verified dependencies. Do not install from untrusted PR artifacts or run package scripts from a contributor branch with release credentials.
3. Configure/build JUCE from the immutable dependency revision and expected toolchain. The checked-in CMake setup currently fetches JUCE at configure time; release CI should pin it and cache only verified source.
4. Build the native bridge and Python package in a dedicated clean Windows job. Do not build or upload `audio/demo` unless it is intentionally part of the release.
5. Use an explicit PyInstaller spec rather than broad collection/glob defaults. Include only required Python modules, `RagbaarAudioBridge.dll`, its known runtime dependencies, required ONNX/NPZ/JSON/SF2 assets, and license notices. Exclude `.venv`, tests, source/build trees, caches, temporary files, credentials, and developer configs.
6. Resolve asset paths from the packaged application directory/resource API, not the current working directory. Confirm the SF2 parser cannot load attacker-controlled paths from normal UI options.
7. Prefer a one-folder package unless one-file deployment has a concrete need. One-folder makes DLL/resource inspection and operational troubleshooting easier, but files must be protected against replacement. One-file reduces visible loose files but extracts components to a temporary directory and still requires secure extraction/DLL loading; it is not a security boundary. Neither bytecode obfuscation nor PyInstaller encryption provides meaningful confidentiality or tamper resistance.
8. Load the bridge by an explicit trusted path and restrict dependent DLL resolution to trusted application/system directories. Inspect the import table and dependencies; do not rely on CWD or writable PATH entries.
9. Do not request administrator privileges. Do not write application files into protected system directories. Put any future configuration/cache in the user's appropriate AppData subdirectory and apply reasonable ACLs.
10. Verify package contents against an allowlist and scan for secrets before upload.

## 4. Validation in clean Windows environments

Use disposable, clean Windows 10/11 VMs or runners with standard user accounts. Do not run malformed files on the developer workstation.

- Smoke-test install, launch, audio startup, model inference, input Start/Stop, pause/restart, tray controls, and Exit.
- Test audio device unavailable/disconnect and command queue pressure.
- Test Stop and Exit when listeners report errors; confirm hooks and worker threads terminate and process exits.
- Run app with a deliberately hostile current working directory and inspect dependent DLL resolution.
- Monitor process creation, network connections, file writes, registry writes, and persistence. The app has no identified core network requirement; unexpected network activity must be explained and removed or documented.
- Test packaged assets and package loading; run SF2 malformed-input corpus/fuzzers only in isolated sanitizer/PageHeap environments.
- Verify standard-user behavior and that no admin prompt is required.
- Review Windows Defender/SmartScreen behavior. Do not attempt to bypass warnings for end users.

## 5. SBOM and dependency/security scans

Generate a CycloneDX or SPDX SBOM from the actual final artifact/build inputs. The audit-time `SBOM.cdx.json` is only an observed local Python environment snapshot; it is not a release SBOM.

The release SBOM should identify:

- exact Python packages and versions, including transitive dependencies and package URLs/hashes;
- JUCE exact commit and license mode;
- TinySoundFont exact source revision/hash and license;
- all bundled native DLLs and MSVC runtime components;
- the ONNX model, seed bank, SoundFonts, and their version/provenance/license where known;
- CMake, compiler, SDK, PyInstaller/installer, and GitHub Actions build dependencies as build components.

Before release:

- Run the dedicated `audio/engine-tests/TinySoundFontParserSecurity.cpp` harness against generated malformed inputs and both bundled SoundFonts. The harness generates hostile fixtures in memory and does not launch the GUI. Compile/run it in an isolated disposable environment with ASan/UBSan or PageHeap/Application Verifier before release; do not treat an unsanitized pass as a completed parser security gate.
- Run Bandit and CodeQL (or equivalent) on Python and C++ sources.
- Run pip-audit and OSV-Scanner against locked dependencies; review known advisories and affected code paths.
- Run Cppcheck and clang-tidy with the actual MSVC-compatible configuration; review results.
- Run license scanning and human review, particularly JUCE AGPLv3/commercial terms and TimGM GPL-2.0 distribution notices.
- Scan the final package and native DLLs, not just source manifests.
- Publish the SBOM next to the binary and update it if the artifact changes.

### Phase 2 verification snapshot (2026-12-27)

This is local remediation evidence, not a release approval or package scan:

- Host metadata: `cmd /c ver` reported Windows `10.0.26300.10253`; registry reported Windows 10 Home, 26H2, build 26300. CIM access was denied. This is one host only, not separate Windows 10 and 11 coverage.
- Native compiler: MSYS2 UCRT64 GCC 14.2.0. Parser build: `g++ -std=c++17 -O1 audio/engine-tests/TinySoundFontParserSecurity.cpp -o .phase2-parser.exe`. It passed generated malformed RIFF/table/sample cases and loaded both bundled SF2 assets. The executable was run through an inline `.venv` Python/`psutil` watchdog with the caps below.
- Existing native voice playback test: `g++ -std=c++17 -O1 -I audio/third_party/tinysoundfont audio/engine-tests/TinySoundFontVoiceStealing.cpp -o .phase2-voice-stealing.exe`, then `.\.phase2-voice-stealing.exe ragbaarhci\assets\audio\TimGM6mb.sf2`; it printed `Sweep Pad note admitted at the 128-voice limit`.
- Bounded mutation run: 10,000 deterministic structured field mutations, boundary values, bit flips and truncations of the minimal SF2 seed. Process watchdog: 30 seconds / 256 MiB RSS. Result: 8,835 rejected, 1,165 loaded and closed, no crash or timeout, peak observed RSS 12,357,632 bytes. This was not coverage-guided and was not instrumented.
- Sanitizer command attempted: `g++ -std=c++17 -O1 -fsanitize=address -fsanitize=undefined audio/engine-tests/TinySoundFontParserSecurity.cpp -o .phase2-parser-sanitized.exe`. Link failed because `-lasan` and `-lubsan` are missing. Clang and a WSL Linux distribution were unavailable; ASan/UBSan, PageHeap and Application Verifier remain release gates.
- Python regression commands: `\.venv\Scripts\python.exe -m unittest discover -s tests` (30 passed); focused commands `\.venv\Scripts\python.exe -m unittest discover -s tests -p test_input_capture.py` (10), and the same command with `test_ui.py` (6) or `test_music_playback.py` (11). `\.venv\Scripts\python.exe -m pip check` passed.
- Windows hooks: three real Start/Stop cycles completed with no callbacks after Stop and no event contents retained. An offscreen Qt UI-worker Start → Stop → Exit run stopped its worker thread; the GUI event-loop timer continued (35 ticks). No physical key/button was held, no synthetic input was injected, and actual listener-backend failure was not induced. Fake-listener tests cover those failure paths. This does not replace interactive Windows 10/11 validation.
- Bandit command: `\.phase2-audit-env\Scripts\python.exe -m bandit -r ragbaarhci` (version 1.9.4). It reported one Low B110 warning at `ragbaarhci/music_playback.py:421` (intentional status-callback exception isolation; reviewed as not a confirmed security vulnerability).
- pip-audit 2.10.1 full installed-environment OSV scan command, run from `.phase2-audit-env`: `.\Scripts\pip-audit.exe --path ..\.venv\Lib\site-packages --vulnerability-service osv --timeout 30 --progress-spinner off` — **No known vulnerabilities found**. An exact direct-version manifest scan using `-r ..\.phase2-audit-requirements.txt --no-deps --disable-pip --vulnerability-service osv` also found none. PyPI-backed scans timed out; standalone `OSV-Scanner` CLI, Cppcheck and clang-tidy were unavailable. The app has no locked dependency resolution, so this is not a release dependency guarantee.
- No EXE was built, no release artifact was scanned, and `SBOM.cdx.json` remains a development-environment snapshot, not an artifact SBOM.

## 6. Authenticode signing

- Use a trusted code-signing certificate or managed signing service (for example, an organization-approved Azure Trusted Signing setup). Prefer short-lived/OIDC-backed signing where supported.
- Never commit a certificate, PFX, private key, password, or signing token. Store credentials in an isolated protected release environment and grant access only to the release job/maintainers.
- Sign the final EXE and installer after the build and before checksums/attestation. Use an RFC 3161 timestamp service and the organization's required digest algorithms.
- Verify locally/CI with `signtool verify /pa /all <artifact>` and PowerShell `Get-AuthenticodeSignature <artifact>`; require a valid chain, expected publisher, timestamp, and signature status.
- Signing verifies publisher identity and post-signing file integrity. It does not prove the code is safe or vulnerability-free.
- Explain to users that new publishers or binaries may still trigger Microsoft Defender SmartScreen warnings until reputation develops. Never advise users to disable SmartScreen/Defender.

## 7. Checksums and GitHub release publication

For each final artifact, compute SHA-256 in the release job, for example:

```powershell
Get-FileHash .\RagbaarHCI-<version>-win-x64.exe -Algorithm SHA256
```

Publish the exact hash in a `SHA256SUMS` file and release notes. Users should calculate the local file hash and compare it with the value obtained from the official release page. A checksum downloaded from the same compromised channel as the EXE does not independently establish publisher identity; combine it with Authenticode and build provenance.

GitHub workflow controls:

- Set workflow-level `permissions: contents: read` by default; grant `contents: write` only to the protected publish job.
- Pin third-party Actions to reviewed full commit SHAs, not mutable tags or branches.
- Keep untrusted PR checks separate from signing/release jobs. Do not expose signing secrets to `pull_request` or `pull_request_target` jobs.
- Protect release environments with required reviewers and restrict branches/tags that may publish.
- Avoid untrusted workflow expression interpolation in shell commands; validate inputs and use environment variables safely.
- Upload only allowlisted artifacts. Do not use a broad workspace wildcard.
- Generate build provenance/attestation from the trusted workflow and publish it with the release. Use GitHub artifact attestations where the repository plan supports them.
- Verify the attestation identifies the expected repository, commit/tag, workflow identity, and artifact digest. Attestation establishes origin/process metadata, not that the workflow/source is safe.

## 8. Public release contents

Every release should include:

- version and supported Windows versions/architectures;
- concise release notes and known limitations;
- signed EXE/installer and valid signature instructions;
- SHA-256 checksum file and verification commands;
- artifact-derived CycloneDX/SPDX SBOM;
- build provenance/attestation and verification instructions;
- license notices and required attributions;
- privacy description for global keyboard/mouse capture, including what is processed, whether it is stored/transmitted, and how Stop/Exit work;
- known security issues and support/security-reporting contact.

## 9. Post-release maintenance

- Enable Dependabot alerts and updates, CodeQL, secret scanning/push protection, and dependency review as available in repository settings.
- Review package/native advisories on a defined cadence and urgently for new exploitable reports.
- Rebuild after dependency or toolchain updates; preserve SBOM, provenance, signatures, and checksums for each immutable release.
- Provide a security reporting channel, triage SLA, disclosure policy, and emergency release/revocation plan.
- Protect signing service/certificate access, monitor certificate expiry, and revoke/replace if compromised.
- Document SmartScreen reputation realities and do not equate “signed” or “attested” with “secure.”
