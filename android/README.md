# RagbaarHCI for Android

The Android app shares the desktop project's core: the same Pop909 ONNX model,
the same seed bank, the same sampling logic (ported 1:1 to Kotlin), and the
same two SoundFonts rendered through [TinySoundFont](https://github.com/schellingb/TinySoundFont)
with AAudio output.

## The overlay experience

Like the desktop overlay, music keeps playing while you use other apps:

- A **floating orb** (bubble) stays on top of every screen after you enable
  “Display over other apps”. Drag it anywhere; tap it to expand the dock.
- The **dock** has play/pause, instrument cycling, tempo and volume steppers,
  and quick trigger pads (key, scroll ▲/▼).
- While music plays, the orb pulses.
- Music runs in a foreground service, so it survives closing the app.

The main screen is the control room: overlay permission, the big start button,
tempo/volume sliders, instrument pickers, and practice pads (gesture rose,
keys, scroll paddles) with full touch feedback. If audio ever fails, the
status line and the service notification show the exact reason.

## Build

Requirements: Android Studio (or the command-line SDK), NDK 26, CMake 3.22+
(the SDK bundles it), and JDK 17.

1. Export the shared assets into the project (from the repository root):

   ```sh
   make android-assets        # or: python scripts/export_android_assets.py
   ```

2. Build the APK:

   ```sh
   make android-debug         # or: make android / android-release
   ```

The debug APK is signed with the debug key and installs directly; find it in
`android/app/build/outputs/apk/debug/`. From Android Studio: open the
`android/` directory, let Gradle sync, press Run.

## First launch

1. Open the app and grant **“Display over other apps”** when the button
   offers it (needed for the floating overlay).
2. Press **Start music** — a short startup arpeggio confirms audio is alive.
3. Switch to any other app and trigger notes from the floating orb.

## Layout

- `MainActivity.kt` — control room: permission, transport, instruments, pads.
- `MusicService.kt` — foreground playback service + floating orb/dock overlay.
- `Pop909.kt` — ONNX Runtime inference and the desktop sampling logic ported
  from `ragbaarhci/music_playback.py`.
- `MusicEngine.kt` — the event-driven transport: tick clock, active-note
  bookkeeping, note arrangement, velocities, startup arpeggio.
- `NativeAudio.kt` — JNI bindings.
- `app/src/main/cpp/ragbaar_audio.cpp` — AAudio output (with low-latency
  fallback), TinySoundFont rendering, and the lock-free command queue reused
  from the desktop engine.
- `app/src/main/assets/` — exported model, seeds, and SoundFonts (git-ignored;
  created by the export script).

## Distribution note

The Android build renders TimGM6mb (GPL-2.0) and FreePats (CC0) SoundFonts; the
license texts are bundled in `assets/audio/`. TinySoundFont is MIT-licensed.
Review all notices before distributing binaries.
