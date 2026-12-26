# RagbaarHCI JUCE audio prototype

This contains the C++ audio engine, a small JUCE test application, and
`RagbaarAudioBridge.dll`, a narrow C ABI used by the PySide6 desktop app. The
engine remains independent of the UI, Python input listeners, Tone.js, LoopMIDI,
and FL Studio.

## Build requirements

- CMake 3.22 or later
- Git
- Visual Studio 2022 with the Desktop development with C++ workload (Windows)
- Network access on the first configure so CMake can fetch JUCE 8.0.8

Configure and build the JUCE demo and Python bridge from the repository root:

```powershell
cmake -S audio -B audio/build-msvc -G "Visual Studio 17 2022" -A x64
cmake --build audio/build-msvc --config Release --parallel 4
```

The Python desktop app loads `audio/build-msvc/Release/RagbaarAudioBridge.dll`.
After installing the Python requirements, run `python main.py` and click **Start
monitoring**. Global keyboard and mouse events trigger notes from the bundled
Essen LSTM through the JUCE engine. No virtual MIDI cable or DAW is needed.

To test the engine independently, run
`audio/build-msvc/ragbaar_audio_demo_artefacts/Release/RagbaarAudioDemo.exe`.
Select an instrument and click the on-screen piano, or choose a connected MIDI
input. Audio is sent to the Windows audio device selected by JUCE.

## Engine layout

- `AudioEngine` owns JUCE's `AudioDeviceManager`, a preallocated stereo render
  buffer, and the lock-free command queue.
- `Instrument` is the interface for synthesized or future sampled instruments.
- `Synthesizer` is a lightweight 32-voice implementation using JUCE DSP
  oscillators and ADSR envelopes. Soft Sine and Warm Sine presets demonstrate
  instrument switching.
- `InstrumentManager` registers instruments before audio starts and switches
  the active instrument on the audio thread.
- `CommandQueue` is a bounded, allocation-free MPSC queue for note-on, note-off,
  pitch bend, all-notes-off, and instrument-selection commands.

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
standalone `.exe` does not remove those obligations. The bridge is currently built for local development; standalone PyInstaller
packaging must include the bridge DLL, its runtime dependencies, and the Essen
LSTM assets.
