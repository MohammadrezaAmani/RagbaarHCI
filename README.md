# RagbaarHCI

<p align="center">
  <img src="ragbaarhci/assets/UI-preview.jpg" alt="RagbaarHCI User Interface"/>
</p>

<p align="center"><strong>Event-Driven Music Generation for Human-Computer Interaction</strong></p>

<p align="center">
  <a href="https://github.com/poripouria/RagbaarHCI/releases"><img src="https://img.shields.io/badge/release-v0.1.0-8be2b7?style=flat-square" alt="release"/></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2B%20·%20Linux%20·%20macOS%2011%2B%20·%20Android%208%2B-blue?style=flat-square" alt="platforms"/>
  <img src="https://img.shields.io/badge/python-3.12%2B-3776ab?style=flat-square" alt="python"/>
  <img src="https://img.shields.io/badge/model-ONNX%20Pop909-7b68ee?style=flat-square" alt="model"/>
</p>

RagbaarHCI transforms keyboard and mouse activity into real-time music. It combines a PySide6 overlay, OS-level input capture, the ONNX Pop909 model (LSTM trained on the POP909 dataset), and a native JUCE audio engine — now on **Windows, Linux, macOS, and Android**.

RagbaarHCI is part of the [RagbaarNet](https://github.com/poripouria/RagbaarNet) real-time event-driven music generation platform.

## Features

- Maps keyboard activity, mouse movement, clicks, and scrolling to musical events.
- Generates melodies and accompaniment locally with the Pop909 LSTM.
- Piano, bass, violin, electric guitar, pad, and electric-piano sounds from bundled SoundFonts.
- JUCE audio output plus system MIDI devices on desktop; AAudio output on Android.
- Floating overlay with playback, tempo, volume, and instrument controls.
- Built-in **on-screen input pad** — plays on Wayland-only sessions, restricted desktops, and restricted sessions where global hooks are unavailable.
- No GPU needed; runs on CPU-only systems.

## Platform support

| | Platform | Requirements | Input source |
|---|---|---|---|
| 🪟 | **Windows** 10 (1809+) / 11 | — | Global keyboard & mouse hooks |
| 🐧 | **Linux** (X11 and Wayland) | libasound (bundled in the portable build) | Global hooks on X11; on-screen pad on Wayland |
| 🍎 | **macOS** 11+ | — | Global keyboard & mouse hooks (Input Monitoring permission) |
| 🤖 | **Android** 8+ (API 26) | “Display over other apps” (once) | Floating orb overlay + touch: drag-rose, key pads, scroll paddles |

On Wayland sessions the app automatically runs as a **normal window** (the frameless
edge-docked orb relies on X11 positioning), with the on-screen input pad opened
for you — Wayland's security model blocks global input hooks. Set
`RAGBAAR_WINDOWED=1` to force windowed mode on any platform.

The first bridge build on each platform downloads JUCE 8.0.8 via CMake FetchContent; pass `JUCE_DIR=/path/to/JUCE` to any `make` target to build offline from a local checkout.

## Build — one Makefile, every platform

```sh
make help        # all targets, nicely formatted
make linux       # full Linux build: JUCE bridge + app + portable zip + tar.gz
make windows     # full Windows build (MSVC): bridge + app + portable zip
make macos       # full macOS build: bridge + .app + portable zip + dmg
make android     # Android APK (release); also android-debug
```

Each `make <platform>` target chains the stages, which are also available
separately: `bridge-<platform>` (native JUCE audio bridge), `app-<platform>`
(PyInstaller build), `package-<platform>` (portable archive), and
`android-assets` (exports the shared model/soundfont assets into the Android
project). `make run` starts the app from source, `make test` runs the module
and native engine checks, and `make distclean` removes every build artifact.

<details>
<summary><strong>Per-platform details</strong></summary>

### Windows (on Windows)

```powershell
# Requires Visual Studio 2022 (Desktop C++ workload), CMake 3.22+, Git
# make comes with Git Bash, MinGW/MSYS2, or `choco install make`
make windows
```

Under the hood: `cmake -S audio -B audio/build-msvc -G "Visual Studio 17 2022" -A x64`
then a Release build of `ragbaar_audio_bridge`, PyInstaller with
`RagbaarHCI.spec`, and a deterministic portable ZIP.

### Linux (on Linux)

```sh
# Requires: python3.12+, g++/clang (C++17), ninja, ALSA dev headers
# (libasound2-dev on Debian/Ubuntu, alsa-lib-devel on Fedora)
make linux
```

The portable build bundles `libasound.so.2` next to the bridge, so it also runs
on minimal systems without the ALSA userspace installed.

### macOS (on macOS)

```sh
# Requires: Xcode command line tools, python3.12+, ninja
make macos
```

Produces `dist/RagbaarHCI.app` (with a generated `.icns` icon), a portable
ZIP, and a DMG.

### Android (any host with the Android SDK)

```sh
# Requires: Android Studio (or SDK cmdline-tools), NDK 26, JDK 17
make android-assets   # export model + seeds + soundfonts into the project
make android          # release APK
```

The Android app is a native Kotlin app sharing the desktop core: same ONNX
model, same sampling logic, same SoundFonts, rendered through TinySoundFont
with AAudio output. See [android/README.md](android/README.md).

</details>

## Run from source

```sh
make venv    # create .venv and install requirements + PyInstaller
make run     # python main.py
```

After starting, click **Start listening** — global keyboard, directional mouse
movement, clicks, and scroll trigger notes from the Pop909 model through the
JUCE piano. On sessions without global hooks (Wayland), the **input pad**
button in the dock opens an on-screen surface that mirrors those triggers.

## Portable archives

Every platform packages a deterministic portable archive into `dist/`:

| Platform | Artifact |
|---|---|
| Windows | `RagbaarHCI-v0.1.0-windows-portable.zip` |
| Linux | `RagbaarHCI-v0.1.0-linux-portable.zip` + `.tar.gz` |
| macOS | `RagbaarHCI-v0.1.0-macos-portable.zip` + `.dmg` |
| Android | `android/app/build/outputs/apk/` |

The PyInstaller build omits Qt translation catalogs (never loaded) and
Windows-side software OpenGL (not needed), while retaining Qt plugins for
dynamic loading, the ONNX model, and both required SoundFonts.

## شروع سریع (فارسی)

1. **ویندوز/لینوکس/مک**: پس از نصب پیش‌نیازها (پایتون ۳.۱۲+، کامپایلر C++،
   CMake و Ninja — و در ویندوز Visual Studio 2022)، فقط این را اجرا کنید:

   ```sh
   make linux      # یا make windows / make macos
   ```

   خروجی قابل اجرا در پوشهٔ `dist/` ساخته می‌شود و نیازی به نصب ندارد.

2. **اندروید**: در اندروید استودیو پوشهٔ `android/` را باز کنید، یک‌بار
   `make android-assets` را اجرا کنید و بعد پروژه را Build/Run کنید.

3. اگر دسکتاپ شما Wayland است و شنود جهانی کار نکند، دکمهٔ «صفحه‌لمسی» در
   داک برنامه، پد ورودی روی صفحه را باز می‌کند و همان نقش را دارد.

## Troubleshooting

**No sound after Start** — the reason is always shown in Settings, which opens by
itself when audio fails. Typical causes: another app holds the audio device
exclusively, the system output is muted, or the selected external MIDI output in
Settings is not connected.

**Nothing happens while typing on Linux** — your session is Wayland (check with
`echo $XDG_SESSION_TYPE`). Wayland blocks global keyboard/mouse hooks by design,
so RagbaarHCI opens the on-screen **input pad** instead; press keys, drag the
direction rose, and hold the scroll paddles there. On X11 the global hooks work
directly. `RAGBAAR_WINDOWED=1` also gives you the always-expanded panel window
on X11 if you prefer it to the hover orb.

**Window looks misplaced / cannot be dragged** — that is the Wayland limitation
above; use windowed mode (automatic on Wayland).

**Android** — the `android-debug` APK is signed with the debug key so it installs
directly. Build a signed release APK with `make android-release` plus your own
keystore for distribution.

## CI

Every push builds all four platforms (`.github/workflows/build.yml`): Linux,
Windows, and macOS portable archives plus the Android APK are attached to the
run as downloadable artifacts. Tag pushes (`v*`) additionally create a GitHub
Release with every file.

## Privacy

Listening is started by the user. While active, the application installs system-wide keyboard and mouse listeners. It does not read typed characters, clipboard contents, or window contents. Keyboard identifiers are used transiently to pair press/release events; the app forwards non-text activity events. Mouse movement is reduced to directions and gestures. Input events are processed locally and are not sent over a network. Secure desktop, lock-screen, and cross-session restrictions may prevent global hooks from observing input in those contexts; Android builds only ever see their own touch events.

## Requirements and dependencies

To run from source: Python 3.12+ and `requirements.txt` (PySide6 6.12 line, pynput, NumPy 2.3, onnxruntime). Building the native audio bridge additionally requires CMake 3.22+, Git, and a C++17 compiler (Visual Studio 2022 on Windows; Ninja + gcc/clang on Linux/macOS) with network access for the first JUCE fetch. The dependency ranges keep PySide6 on the final Qt release line supporting Windows 10 and NumPy on the 2.3 line, whose Windows wheels have a lower x86 CPU baseline.

## Distribution note

JUCE 8 is available under its AGPLv3 or commercial terms; review the current JUCE licence before distributing a closed-source RagbaarHCI executable — a standalone build does not remove those obligations. TinySoundFont is MIT-licensed (`audio/third_party/tinysoundfont/LICENSE`); the upright-piano SF2 is CC0 1.0 (`ragbaarhci/assets/audio/FREEPATS-CC0.txt`); TimGM6mb is GPL-2.0 with its licence text bundled at `ragbaarhci/assets/audio/TimGM6mb-GPL-2.0.txt` and attribution in the adjacent notice file. Portable packaging must include the bridge library, the Pop909 ONNX/config/seed assets, both SoundFonts, and the licence notices.

## Contributing and reporting issues

For a bug report or proposed change, open an issue with steps to reproduce, your platform and OS version, and relevant application or audio-device details. Keep credentials, personal data, and private input content out of reports and logs. Pull requests should include focused tests when practical.
