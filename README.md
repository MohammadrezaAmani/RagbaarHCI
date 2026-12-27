# RagbaarHCI

<p align="center">
  <img src="ragbaarhci/assets/icons/RagbaarIcon_Icon.png" alt="RagbaarHCI Logo" width="220"/>
</p>

<p align="center"><strong>Event-Driven Music Generation for Human-Computer Interaction</strong></p>

RagbaarHCI is a lightweight Windows desktop application that transforms keyboard and mouse activity into real-time music. It combines a PySide6 overlay, OS-level input capture, the Pop909 ONNX music model, and a native JUCE audio engine.

## Features

- Converts keyboard events, mouse movement, clicks, and scrolling into musical triggers
- Generates melodies and accompaniment locally with the Pop909 LSTM
- Provides piano, bass, violin, guitar, pad, and electric piano instruments
- Supports internal JUCE audio and system MIDI outputs
- Runs a floating, frameless, always-on-top desktop overlay
- Keeps typed text and clipboard data outside the capture and generation pipeline

## Project Structure

```text
main.py                         Application entry point
ragbaarhci/
  input_capture.py              Global keyboard and mouse listeners
  music_playback.py             ONNX inference worker
  ui.py                         PySide6 interface and playback controls
  assets/                       Models, seeds, SoundFonts, and UI assets
audio/
  CMakeLists.txt                JUCE engine build configuration
  include/                      Audio engine interfaces
  src/                          Engine, synthesizer, and Python bridge
  demo/                         Standalone MIDI and keyboard demo
requirements.txt                Python dependencies
RagbaarHCI.spec                 PyInstaller configuration
```

## Quick Start

Windows 10/11, Python 3.12 or later:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

cmake -S audio -B audio/build-msvc -G "Visual Studio 17 2022" -A x64
cmake --build audio/build-msvc --target ragbaar_audio_bridge --config Release --parallel 4

python main.py
```

Click **Start listening** after the application opens. Use the overlay controls to pause playback, adjust tempo and volume, or configure instruments and MIDI output.

## Audio Engine

The native audio component is built separately from the Python interface. It includes JUCE audio-device management, sampled and synthesized instruments, a lock-free command queue, and a C ABI bridge for the desktop app.

For standalone build and demo instructions, see [`audio/README.md`](audio/README.md).

## Privacy

Global capture is opt-in and limited to event metadata:

- Typed characters are not read or stored.
- Clipboard contents and window contents are not accessed.
- Keyboard capture records special-key names or Windows virtual-key IDs only.
- Mouse capture is limited to sampled movement, direction, scroll, and button events.
- Input events remain in memory and are not sent over a network.

Windows secure desktop, lock-screen, and cross-session restrictions may prevent global hooks from observing input in those contexts.

## Related Project

RagbaarHCI is part of the [RagbaarNet](https://github.com/poripouria/RagbaarNet) real-time event-driven music generation platform.
