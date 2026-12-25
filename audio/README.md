# RagbaarHCI JUCE audio prototype

This is a separate C++ audio engine and a small JUCE test application. It does
not depend on PySide6, the Python input listeners, Tone.js, LoopMIDI, or FL
Studio. The audio engine API is intended to be called by the future RagbaarHCI
integration layer.

## Build requirements

- CMake 3.22 or later
- Git
- Visual Studio 2022 with the Desktop development with C++ workload (Windows)
- Network access on the first configure so CMake can fetch JUCE 8.0.8

Configure and build a release test app from the repository root:

```powershell
cmake -S audio -B audio/build -G "Visual Studio 17 2022" -A x64
cmake --build audio/build --config Release
Get-ChildItem -Path audio/build -Filter RagbaarAudioDemo.exe -Recurse
```

Run the executable path returned by the final command. Select a channel and
instrument, then click the on-screen piano. If a MIDI controller is connected,
select it in the MIDI input list and play it directly. Audio is sent to the
Windows audio device selected by JUCE; no virtual MIDI cable or DAW is needed.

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
standalone `.exe` does not remove those obligations. This prototype builds a
test executable only and does not yet package or embed the engine into the
Python desktop application.
