# RagbaarHCI

<p align="center">
  <img src="ragbaarhci/assets/UI-preview.jpg" alt="RagbaarHCI User Interface" width=""/>
</p>

<p align="center"><strong>Event-Driven Music Generation for Human-Computer Interaction</strong></p>
 [📥 Download Link](https://github.com/poripouria/RagbaarHCI/releases/download/v0.1.0/RagbaarHCI-v0.1.0-portable.zip)

RagbaarHCI is a lightweight Windows desktop application that transforms keyboard and mouse activity into real-time music. It combines a PySide6 overlay, OS-level input capture, the ONNX model (LSTM trained on POP909 Dataset), and a native JUCE audio engine. 

RagbaarHCI is part of the [RagbaarNet](https://github.com/poripouria/RagbaarNet) real-time event-driven music generation platform.

## Features

- Maps keyboard activity, mouse movement, clicks, and scrolling to musical events.
- Generates melodies and accompaniment locally.
- Provides piano, bass, violin, guitar, pad, and electric-piano sounds.
- Supports JUCE audio output and system MIDI devices.
- Offers a floating overlay with playback, tempo, volume, and instrument controls.
- No GPU needed; runs on CPU-only systems.

## Requirements

Portable builds target 64-bit Windows 10 version 1809 or later and Windows 11. Windows 7 and Windows Server 2016 are outside the supported scope; Qt 6.12 requires Windows 10 version 1809 or later.

To run from source, install Python 3.12 or later and the packages in `requirements.txt`. Building the native audio bridge additionally requires CMake 3.22 or later, Git, Visual Studio 2022 with the Desktop development with C++ workload, and network access for the first JUCE fetch.

The dependency ranges keep PySide6 on the final Qt release line supporting Windows 10 and NumPy on the 2.3 line, whose Windows wheels have a lower x86 CPU baseline. The portable PyInstaller build omits Qt translation catalogs, which the application does not load, while retaining Qt plugins for dynamic loading, the ONNX model, and both required SoundFonts.

To create a Portable ZIP after building the native audio bridge, install the verified packaging tools and run:

```powershell
python -m pip install PyInstaller==6.22.3 pyinstaller-hooks-contrib==2026.11
python -m PyInstaller --noconfirm --clean .\RagbaarHCI.spec
python .\scripts\package_portable.py .\dist\RagbaarHCI .\dist\RagbaarHCI-v0.1.0-alpha-portable-optimized.zip
```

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


## Privacy

Listening is started by the user. While active, the application installs system-wide keyboard and mouse listeners. It does not read typed characters, clipboard contents, or window contents. Keyboard identifiers are used transiently to pair press/release events; the app forwards non-text activity events. Mouse movement is reduced to directions and gestures. Input events are processed locally and are not sent over a network.
Windows secure desktop, lock-screen, and cross-session restrictions may prevent global hooks from observing input in those contexts.


## Contributing and reporting issues

For a bug report or proposed change, open an issue with steps to reproduce, your Windows version, and relevant application or audio-device details. Keep credentials, personal data, and private input content out of reports and logs. Pull requests should include focused tests when practical.
