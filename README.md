# RagbaarHCI

<p align="center">
  <img src="ragbaarhci/assets/icons/RagbaarIcon_Icon.png" alt="RagbaarHCI logo" width="180" />
</p>

<p align="center"><strong>Event-driven music generation for human-computer interaction</strong></p>

RagbaarHCI is a Windows desktop application that turns keyboard and mouse activity into locally generated music. It combines a PySide6 overlay, global input listeners, a Pop909 ONNX model, and a native JUCE audio engine.

## Features

- Maps keyboard activity, mouse movement, clicks, and scrolling to musical events.
- Generates melodies and accompaniment locally.
- Provides piano, bass, violin, guitar, pad, and electric-piano sounds.
- Supports JUCE audio output and system MIDI devices.
- Offers a floating overlay with playback, tempo, volume, and instrument controls.

## Technologies

- Python, PySide6, `pynput`, NumPy, and ONNX Runtime
- C++17, CMake, JUCE, and TinySoundFont
- Pop909 ONNX model and bundled SoundFonts

## Requirements

RagbaarHCI is currently intended for Windows. A tested Windows-version support matrix has not been established.

To run from source, install Python 3.12 or later and the packages in `requirements.txt`. Building the native audio bridge additionally requires CMake 3.22 or later, Git, Visual Studio 2022 with the Desktop development with C++ workload, and network access for the first JUCE fetch.

## Build and run

From PowerShell at the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

cmake -S audio -B audio/build-msvc -G "Visual Studio 17 2022" -A x64
cmake --build audio/build-msvc --target ragbaar_audio_bridge --config Release --parallel 4

python main.py
```

When the application opens, select **Start listening**. Use the overlay to pause or adjust playback and configure instruments or MIDI output. See [`audio/README.md`](audio/README.md) for the native engine and optional demo build details.

## Privacy

Listening is started by the user. While active, the application installs system-wide keyboard and mouse listeners. It does not read typed characters, clipboard contents, or window contents. Keyboard identifiers are used transiently to pair press/release events; the app forwards non-text activity events. Mouse movement is reduced to directions and gestures. Input events are processed locally and are not sent over a network.

## Limitations

- Windows is the only intended platform; compatibility across Windows versions and devices has not been established.
- Global hooks may not observe input on secure desktops, lock screens, or other restricted sessions.
- The native audio bridge must be built separately when running from source.
- This is an early-stage project, not a production-ready or security-audited application.

## Licensing and bundled components

No project-wide license is declared in this repository; no broader reuse permission is implied here. Preserve and review the component notices before redistribution. Existing notices are included alongside the relevant assets, including TinySoundFont's MIT license and the FreePats CC0 and TimGM6mb GPL-2.0 notices. JUCE's applicable AGPLv3 or commercial terms are described in [`audio/README.md`](audio/README.md). The Pop909 model and seed-bank licensing and provenance are not documented in the repository.

## Contributing and reporting issues

For a bug report or proposed change, open an issue with steps to reproduce, your Windows version, and relevant application or audio-device details. Keep credentials, personal data, and private input content out of reports and logs. Pull requests should include focused tests when practical.
