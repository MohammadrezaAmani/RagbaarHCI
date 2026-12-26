# RagbaarHCI JUCE audio prototype

This contains the C++ audio engine, a small JUCE test application, and
`RagbaarAudioBridge.dll`, a narrow C ABI used by the PySide6 desktop app. The
engine remains independent of the UI, Python input listeners, Tone.js, LoopMIDI,
and FL Studio. The desktop app loads a bundled CC0 Kawai upright piano SoundFont;
TinySoundFont renders it inside the JUCE audio callback.

## Build requirements

- CMake 3.22 or later
- Git
- Visual Studio 2022 with the Desktop development with C++ workload (Windows)
- Network access on the first configure so CMake can fetch JUCE 8.0.8

Configure and build the JUCE bridge needed by RagbaarHCI from the repository root:

```powershell
cmake -S audio -B audio/build-msvc -G "Visual Studio 17 2022" -A x64
cmake --build audio/build-msvc --target ragbaar_audio_bridge --config Release --parallel 4
```

The standalone GUI demo is optional; build it separately with
`cmake --build audio/build-msvc --target ragbaar_audio_demo --config Release --parallel 4`.

The Python desktop app loads `audio/build-msvc/Release/RagbaarAudioBridge.dll`.
After installing the Python requirements and building the bridge, run
`python main.py` and click **Start listening**. Global keyboard, directional mouse
movement, clicks, and scroll trigger notes from the Pop909 model through the JUCE
piano. No virtual MIDI cable or DAW is needed.

To test the engine independently, run
`audio/build-msvc/ragbaar_audio_demo_artefacts/Release/RagbaarAudioDemo.exe`.
Select an instrument and click the on-screen piano, or choose a connected MIDI
input. Audio is sent to the Windows audio device selected by JUCE.

## Engine layout

- `AudioEngine` owns JUCE's `AudioDeviceManager`, a preallocated stereo render
  buffer, and the lock-free command queue.
- `Instrument` is the interface for synthesized or future sampled instruments.
- `SoundFontPiano` loads the bundled FreePats CC0 upright piano before audio
  starts and uses TinySoundFont with preallocated voices and render scratch.
  SoundFont note commands and rendering run on the audio thread without locks.
- `Synthesizer` remains as a lightweight 32-voice JUCE-DSP fallback with Soft
  Sine and Warm Sine presets.
- `InstrumentManager` registers instruments before audio starts and switches
  the active instrument on the audio thread.
- `CommandQueue` is a bounded, allocation-free MPSC queue for channel-aware
  note-on, note-off, pitch bend, all-notes-off, and instrument-selection commands.

Voice state is only touched by the audio callback. MIDI and UI threads enqueue
fixed-size commands; they do not lock or mutate voices. Render buffers and
oscillators are prepared before audio blocks are processed. If the bounded
command queue fills, the API returns `false` and increments a dropped-command
counter rather than blocking the audio thread.

Add custom or sample-backed instruments by implementing `Instrument` and
registering them with `AudioEngine::addInstrument()` before calling
`AudioEngine::initialise()`.

## Distribution note

JUCE 8 is available under its AGPLv3 or commercial terms. Review the current
JUCE licence before distributing a closed-source RagbaarHCI executable; a
standalone `.exe` does not remove those obligations. TinySoundFont is MIT-licensed
(see `third_party/tinysoundfont/LICENSE`); the piano SF2 is CC0 1.0 and its
license text is in `ragbaarhci/assets/audio/FREEPATS-CC0.txt`. Standalone
PyInstaller packaging must include the bridge DLL, its runtime dependencies,
the Pop909 ONNX/config/seed assets, and the piano SF2.
