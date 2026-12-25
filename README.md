# RagbaarHCI

A minimal native Windows desktop milestone for validating OS-level keyboard and
mouse capture. It follows the RagbaarNet typing channel's 80 ms mouse-movement
sampling cadence, but runs as a standalone PySide6 app and uses `pynput` global
listeners. An independent JUCE/C++ software-synthesizer prototype lives in
`audio/` and is documented in [`audio/README.md`](audio/README.md).

## Project layout

```text
main.py
ragbaarhci/
  input_capture.py  # independent pynput listener module
  ui.py             # PySide6 overlay and worker-thread integration
audio/
  CMakeLists.txt    # JUCE audio engine and standalone test app
  include/          # independent audio engine interfaces
  src/              # audio engine and synthesizer implementation
  demo/             # MIDI/on-screen-keyboard test interface
requirements.txt
```

## Run on Windows 10/11

Use Python 3.12 or later in a regular interactive Windows desktop session:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

The floating window is frameless, draggable, and always on top. Click **Start
monitoring**, switch to another application, then type or move/click the mouse.
The most recent event appears in the overlay. **Stop monitoring** disables both
listeners; collapsing the overlay does not change their state. Closing the
window stops and joins the listener threads before the application exits.

## JUCE synthesizer prototype

The C++ engine is built and tested separately from the Python overlay for now.
It includes a lightweight polyphonic synth, audio-device management, MIDI input,
and an on-screen piano. See [`audio/README.md`](audio/README.md) for build steps,
architecture, and the JUCE licensing note.

## Privacy and capture limits

- Keyboard output contains only special-key names or Windows virtual-key IDs,
  plus `press` / `release`. The code does not read `KeyCode.char`, typed text,
  clipboard contents, or window contents.
- Mouse movement is sampled at most once every 80 ms; left, right, and middle
  button press/release events are shown.
- Events are held only long enough to update the overlay. This milestone does
  not write them to disk or send them over a network.
- Capture starts only after the visible **Start monitoring** control is used.
- `pynput` uses Windows input hooks for the current interactive desktop. It
  cannot capture input on the secure desktop (for example, the UAC consent
  screen), a locked screen, or a different logged-in Windows session. Windows
  security/integrity policies may also restrict visibility into elevated apps.
  If startup reports an error, the app displays the listener exception instead
  of falling back to app-local event handling.

## Real-input acceptance check

This check must be performed interactively on Windows; emitting synthetic input
or unit tests cannot prove global-hook behavior:

1. Launch the app and move it to a screen corner. Start monitoring.
2. Focus Notepad or a browser, type a few keys, and press/release a modifier or
   arrow key. Confirm the overlay updates with key IDs/event types and no typed
   characters.
3. With that other application still focused, move the pointer and click its
   left, right, and middle buttons. Confirm movement summaries and click events
   appear without making the UI sluggish.
4. Stop monitoring and continue typing/moving/clicking; confirm the displayed
   event no longer changes. Start again and confirm it resumes.
5. Collapse and expand while monitoring; confirm capture continues. Close the
   overlay and confirm it exits without a hanging process or listener thread.

The milestone is not verified as passing until those steps have been run on the
target Windows machine. This development environment cannot itself prove
capture while another native application is focused.

## Relation to the existing RagbaarNet projects

`ragbaar.ide` is the browser-based typing-channel preview and RagbaarNet's
`Code` repository contains the broader Flask/Socket.IO research platform and
music pipeline. This app deliberately does not embed either web UI, start a
server, or load music-generation/audio models; it isolates the first milestone's
native UI and global input-capture requirement.
