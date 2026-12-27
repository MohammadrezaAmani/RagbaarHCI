# RagbaarHCI JUCE audio prototype

This contains the C++ audio engine, a small JUCE test application, and
`RagbaarAudioBridge.dll`, a narrow C ABI used by the PySide6 desktop app. The
engine remains independent of the UI, Python input listeners, Tone.js, LoopMIDI,
and FL Studio. The desktop app loads the bundled CC0 Kawai upright piano and
TimGM6mb General MIDI SoundFonts; TinySoundFont renders them inside the JUCE audio
callback. The overlay can select upright piano, electric piano, Sweep Pad, clean
electric guitar, violin, and electric bass guitar presets.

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
It also requires `FreePats-Upright-Piano-KW.sf2` and `TimGM6mb.sf2` from
`ragbaarhci/assets/audio`.
After installing the Python requirements and building the bridge, run
`python main.py` and click **Start listening**. Global keyboard, directional mouse
movement, clicks, and scroll trigger notes from the Pop909 model through the JUCE
piano by default. Settings can optionally route MIDI to any output exposed by
JUCE on the system, including installed virtual cables and physical MIDI ports.

To test the engine independently, run
`audio/build-msvc/ragbaar_audio_demo_artefacts/Release/RagbaarAudioDemo.exe`.
Select an instrument and click the on-screen piano, or choose a connected MIDI
input. Audio is sent to the Windows audio device selected by JUCE.

## Engine layout

- `AudioEngine` owns JUCE's `AudioDeviceManager`, a preallocated stereo render
  buffer, and the lock-free command queue.
- `Instrument` is the interface for synthesized or future sampled instruments.
- `SoundFontPiano` loads a SoundFont before audio starts and uses TinySoundFont
  with preallocated voices and render scratch. The Python app registers both the
  FreePats upright piano and TimGM6mb GM sound bank. SoundFont note and preset
  commands run on the audio thread without locks. Its fixed 128-voice pool prefers
  stealing released voices and then reclaims the oldest held note group so long-pad
  releases cannot prevent new notes from being admitted.
- The output stage applies a 25 Hz high-pass filter to remove low-frequency
  rumble/DC, a short 38% room reverb at 10% wet level, and a -1 dBFS JUCE
  limiter with a 60 ms release to prevent overs and harsh clipping. Reverb is
  also available through `ragbaar_audio_set_reverb_mix` for future UI controls.
- `Synthesizer` remains as a lightweight 32-voice JUCE-DSP fallback with Soft
  Sine and Warm Sine presets.
- `InstrumentManager` registers instruments before audio starts and switches
  the active instrument on the audio thread.
- `CommandQueue` is a bounded, allocation-free MPSC queue for channel-aware
  note-on, note-off, pitch bend, all-notes-off, instrument-selection, and
  SoundFont-preset commands.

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
the Pop909 ONNX/config/seed assets, both SoundFonts, and the SoundFont license
notices. TimGM6mb is GPL-2.0; its license text is bundled at
`ragbaarhci/assets/audio/TimGM6mb-GPL-2.0.txt`, with attribution in the adjacent
notice file.
