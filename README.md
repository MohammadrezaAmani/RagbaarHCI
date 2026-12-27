# RagbaarHCI

A lightweight Windows desktop app that captures OS-level keyboard and mouse
events and sonifies them with RagbaarNet's polyphonic Pop909 LSTM and a JUCE
SoundFont piano. The PySide6 overlay and global `pynput` listeners remain separate
from the LSTM inference worker and real-time C++ audio engine.

## Project layout

```text
main.py
ragbaarhci/
  input_capture.py  # privacy-limited global pynput listeners
  music_playback.py # ONNX LSTM worker and JUCE bridge wrapper
  ui.py             # PySide6 overlay and worker-thread integration
  assets/music/     # Pop909 ONNX model, piano-roll config, and compact seed bank
  assets/audio/     # Upright piano and General MIDI SoundFonts with notices
audio/
  CMakeLists.txt    # JUCE engine, Python bridge DLL, and audio demo
  include/          # independent audio engine interfaces
  src/              # engine, synthesizer, and C ABI bridge
  demo/             # MIDI/on-screen-keyboard test interface
requirements.txt
```

## Run on Windows 10/11

Use Python 3.12 or later in a regular interactive Windows desktop session:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
cmake -S audio -B audio/build-msvc -G "Visual Studio 17 2022" -A x64
cmake --build audio/build-msvc --target ragbaar_audio_bridge --config Release --parallel 4
python main.py
```

The floating window is frameless, draggable, and always on top. Click **Start
listening**, switch to another application, then type, move/turn the mouse, scroll,
or click. Use **More** to show status, privacy details, and active triggers;
**Less** returns to the compact view. Pop909 starts with a generated melody cue
and accompaniment as soon as its model/audio are ready. It runs on a
60 BPM sixteenth-note grid by default; adjust tempo live from 50–120 BPM with the
overlay slider. Set the app-wide playback volume independently with the
volume slider (0–100%, default 100%). In Settings, assign keyboard, mouse, scroll,
and generated accompaniment to Piano, Fingered Bass, Violin, Clean Electric
Guitar, Sweep Pad, or Rhodes Electric Piano. By default, Keyboard, Mouse click,
Mouse movement, and Scroll route to Rhodes Electric Piano; generated accompaniment
routes to Piano and can be reassigned with its own card. Reassignment is available
only while playback is paused. Bass notes are voiced one octave lower; pad and violin
accompaniment are reduced to avoid a crowded arrangement. Melody velocity is
boosted while accompaniment remains softer. New triggers guide the melody while
accompaniment continues. The play control remains gray during model and audio
startup, then changes to pause once generation is ready. Settings can route sound
to the internal engine or an installed physical/virtual MIDI output; choose MIDI
devices while paused. Mouse movement is sampled at
80 ms, ignores under-18 px jitter, groups motion into eight directions, and only
re-triggers after a confirmed turn. Released melody notes sustain for 150 ms;
scroll notes release after 350 ms without further scroll activity. **Pause
listening** stops capture, inference, and playback; collapsing the overlay does
not interrupt them. Closing the window stops listeners and the music worker.

## JUCE synthesizer prototype

The C++ engine is built and tested separately from the Python overlay for now.
It includes a sampled piano, a lightweight polyphonic synth fallback,
audio-device management, MIDI input, and an on-screen piano. See [`audio/README.md`](audio/README.md) for build steps,
architecture, and the JUCE licensing note.

## Privacy and capture limits

- Keyboard output contains only special-key names or Windows virtual-key IDs,
  plus `press` / `release`. The code does not read `KeyCode.char`, typed text,
  clipboard contents, or window contents.
- Mouse movement is sampled at most once every 80 ms; direction changes are
  confirmed across two samples, and wheel scroll plus left/right/middle clicks
  are captured.
- Key IDs and event categories are held only in memory while notes are mapped;
  no typed characters are sent to the LSTM. Input events are not written to disk
  or sent over a network.
- Capture starts only after the visible **Start listening** control is used.
- `pynput` uses Windows input hooks for the current interactive desktop. It
  cannot capture input on the secure desktop (for example, the UAC consent
  screen), a locked screen, or a different logged-in Windows session. Windows
  security/integrity policies may also restrict visibility into elevated apps.
  If startup reports an error, the app displays the listener exception instead
  of falling back to app-local event handling.

## Real-input acceptance check

This check must be performed interactively on Windows; emitting synthetic input
or unit tests cannot prove global-hook behavior:

1. Launch the app and move it to a screen corner. Start listening.
2. Focus Notepad or a browser, type a few keys, and press/release a modifier or
   arrow key. Confirm the overlay updates with key IDs/event types and no typed
   characters.
3. With that other application still focused, move the pointer and click its
   left, right, and middle buttons. Confirm movement summaries and click events
   appear without making the UI sluggish.
4. Scroll in the focused app and confirm a short scroll trigger appears. Pause
   listening and continue typing/moving/clicking; confirm no triggers appear.
   Start again and confirm capture resumes.
5. Collapse and expand while listening; confirm capture continues. Close the
   overlay and confirm it exits without a hanging process or listener thread.

The milestone is not verified as passing until those steps have been run on the
target Windows machine. This development environment cannot itself prove
capture while another native application is focused.

## RagbaarNet model and audio bridge

The desktop worker uses the Pop909 piano-roll LSTM used by RagbaarNet's
`PianistMusician`. A compact seed bank is extracted from the original dataset;
the full dataset and PyTorch checkpoint are not needed at runtime. The Python
worker performs CPU inference away from the Qt and JUCE audio threads; it passes
generated MIDI pitches through `RagbaarAudioBridge.dll` into the JUCE command queue. The model
receives no key text. Build the bridge with the CMake commands above before
starting the desktop app. See [`audio/README.md`](audio/README.md) for the
standalone piano/MIDI test app and JUCE licensing information.
