# RagbaarHCI

<p align="center">
  <img src="ragbaarhci/assets/UI-preview.jpg" alt="RagbaarHCI User Interface" width=""/>
</p>

<p align="center"><strong>Event-Driven Music Generation for Human-Computer Interaction</strong></p>

RagbaarHCI is a lightweight Windows desktop application that transforms keyboard and mouse activity into real-time music. It combines a PySide6 overlay, OS-level input capture, the ONNX model (LSTM trained on POP909 Dataset), and a native JUCE audio engine. 

RagbaarHCI is part of the [RagbaarNet](https://github.com/poripouria/RagbaarNet) real-time event-driven music generation platform.

## Features

- Maps keyboard activity, mouse movement, clicks, and scrolling to musical events.
- Generates melodies and accompaniment locally.
- Provides piano, bass, violin, guitar, pad, and electric-piano sounds.
- Supports JUCE audio output and system MIDI devices.
- Offers a floating overlay with playback, tempo, volume, and instrument controls.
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


## Privacy

Listening is started by the user. While active, the application installs system-wide keyboard and mouse listeners. It does not read typed characters, clipboard contents, or window contents. Keyboard identifiers are used transiently to pair press/release events; the app forwards non-text activity events. Mouse movement is reduced to directions and gestures. Input events are processed locally and are not sent over a network.
Windows secure desktop, lock-screen, and cross-session restrictions may prevent global hooks from observing input in those contexts.


## Contributing and reporting issues

For a bug report or proposed change, open an issue with steps to reproduce, your Windows version, and relevant application or audio-device details. Keep credentials, personal data, and private input content out of reports and logs. Pull requests should include focused tests when practical.
