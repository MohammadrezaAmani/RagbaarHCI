"""Pop909 inference and JUCE note playback, independent of the UI thread."""

from __future__ import annotations

import ctypes
import json
import os
import queue
import sys
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import numpy as np

from ragbaarhci.input_capture import CapturedInput


def _bridge_build_candidates() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return the native audio-bridge filenames and build directories per platform."""
    if sys.platform == "win32":
        return ("RagbaarAudioBridge.dll",), (
            "build-windows/Release", "build-windows",
            "build-msvc/Release", "build-msvc/Debug",
        )
    if sys.platform == "darwin":
        return ("libRagbaarAudioBridge.dylib", "RagbaarAudioBridge.dylib"), (
            "build-macos/Release", "build-macos",
        )
    return ("libRagbaarAudioBridge.so",), (
        "build-linux/Release", "build-linux",
    )


def _audio_bridge_path() -> Path:
    """Locate the native JUCE audio bridge for the current platform."""
    override = os.environ.get("RAGBAAR_AUDIO_BRIDGE", "").strip()
    if override:
        candidate = Path(override).expanduser()
        if not candidate.is_file():
            raise RuntimeError(f"RAGBAAR_AUDIO_BRIDGE does not point at a library: {candidate}")
        return candidate

    project_root = Path(__file__).resolve().parents[1]
    names, build_dirs = _bridge_build_candidates()
    for build_dir in build_dirs:
        for name in names:
            candidate = project_root / "audio" / build_dir / name
            if candidate.is_file():
                return candidate

    make_target = {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform)
    raise RuntimeError(
        "The JUCE audio bridge is not built for this platform. Build it with the "
        f"matching target from the repository Makefile (`make {make_target}`) or the "
        "CMake commands in audio/README.md; the expected build output is "
        f"`audio/{build_dirs[0]}/{names[0]}`."
    )


@dataclass(frozen=True)
class _MusicInput:
    source: str
    action: str
    identifier: str
    event_class: str


class Pop909Generator:
    """Frame-by-frame Pop909 LSTM inference and RagbaarNet-style sampling."""

    pitch_low = 21
    pitches_per_channel = 88
    melody_slice = slice(0, 88)
    accompaniment_slice = slice(88, 176)
    sequence_length = 64

    def __init__(self, assets_dir: Path) -> None:
        try:
            import onnxruntime as ort
        except ImportError as error:
            raise RuntimeError(
                "ONNX Runtime is missing. Install the app dependencies with "
                "'python -m pip install -r requirements.txt'."
            ) from error

        model_path = assets_dir / "pop909.onnx"
        config_path = assets_dir / "pianoroll_config.json"
        seeds_path = assets_dir / "pop909_seeds.npz"
        for path in (model_path, config_path, seeds_path):
            if not path.is_file():
                raise RuntimeError(f"Pop909 asset is missing: {path}")

        config = json.loads(config_path.read_text(encoding="utf-8"))
        if (
            config.get("pitch_lo") != self.pitch_low
            or config.get("num_pitches") != self.pitches_per_channel
            or config.get("num_channels") != 2
            or config.get("frame_size") != 176
            or config.get("sequence_length") != self.sequence_length
        ):
            raise RuntimeError("The bundled Pop909 piano-roll configuration is unsupported")

        with np.load(seeds_path, allow_pickle=False) as archive:
            seeds = np.asarray(archive["seeds"], dtype=np.float32)
        if seeds.ndim != 3 or seeds.shape[1:] != (self.sequence_length, 176) or len(seeds) == 0:
            raise RuntimeError(f"The Pop909 seed bank has an invalid shape: {seeds.shape}")

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        inputs = self._session.get_inputs()
        outputs = self._session.get_outputs()
        if len(inputs) != 1 or not outputs:
            raise RuntimeError("The Pop909 ONNX model has an unsupported input/output layout")
        self._input_name = inputs[0].name
        self._output_name = outputs[0].name

        self._rng = np.random.default_rng()
        seed_index = int(self._rng.integers(0, len(seeds)))
        self._seed = seeds[seed_index].copy()

    def next_frame(self, melody_top_n: int, temperature: float = 0.9) -> np.ndarray:
        output = self._session.run(
            [self._output_name],
            {self._input_name: self._seed[None, :, :].astype(np.float32, copy=False)},
        )[0]
        logits = np.asarray(output, dtype=np.float32).reshape(-1)
        if logits.size != 176 or not np.all(np.isfinite(logits)):
            raise RuntimeError("Pop909 returned invalid piano-roll logits")

        probabilities = 1.0 / (1.0 + np.exp(-np.clip(logits / max(temperature, 1e-6), -40.0, 40.0)))
        frame = np.zeros(176, dtype=np.float32)

        melody_count = max(0, int(melody_top_n))
        if melody_count:
            melody = probabilities[self.melody_slice]
            pool_size = min(len(melody), max(6, melody_count + 2))
            pool = np.argpartition(melody, -pool_size)[-pool_size:]
            pool = pool[melody[pool] > 0.01]
            count = min(melody_count, len(pool))
            if count:
                weights = melody[pool].astype(np.float64)
                weights /= weights.sum()
                selected = self._rng.choice(pool, size=count, replace=False, p=weights)
                frame[selected] = 1.0

        accompaniment = probabilities[self.accompaniment_slice]
        accompaniment_pitches = self._sample_accompaniment(accompaniment)
        frame[88 + accompaniment_pitches] = 1.0

        self._seed[:-1] = self._seed[1:]
        self._seed[-1] = frame
        return frame

    def _sample_accompaniment(self, probabilities: np.ndarray) -> np.ndarray:
        pool_size = min(len(probabilities), 10)
        pool = np.argpartition(probabilities, -pool_size)[-pool_size:]
        pool = pool[probabilities[pool] > 0.4]
        if len(pool):
            active = self._rng.random(len(pool)) < probabilities[pool]
            selected = pool[active]
        else:
            selected = np.empty(0, dtype=np.int64)

        if selected.size == 0:
            fallback_count = min(2, len(probabilities))
            previous = np.flatnonzero(self._seed[-1, self.accompaniment_slice] > 0)
            if previous.size:
                selected = previous[:fallback_count]
            else:
                selected = np.argpartition(probabilities, -fallback_count)[-fallback_count:]

        return selected


class JuceAudioBridge:
    """Thin ctypes wrapper around the JUCE AudioEngine C ABI DLL."""

    def __init__(self, piano_soundfont_path: Path, general_midi_soundfont_path: Path) -> None:
        library_path = _audio_bridge_path()
        for soundfont_path in (piano_soundfont_path, general_midi_soundfont_path):
            if not soundfont_path.is_file():
                raise RuntimeError(f"SoundFont is missing: {soundfont_path}")

        self._library = ctypes.CDLL(str(library_path))
        self._library.ragbaar_audio_create.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        self._library.ragbaar_audio_create.restype = ctypes.c_void_p
        self._library.ragbaar_audio_last_error.restype = ctypes.c_char_p
        self._library.ragbaar_audio_destroy.argtypes = [ctypes.c_void_p]
        self._library.ragbaar_audio_note_on.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_float,
        ]
        self._library.ragbaar_audio_note_off.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
        ]
        self._library.ragbaar_audio_all_notes_off.argtypes = [ctypes.c_void_p]
        self._library.ragbaar_audio_select_instrument.argtypes = [
            ctypes.c_void_p, ctypes.c_int,
        ]
        self._library.ragbaar_audio_select_instrument_for_channel.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
        ]
        self._library.ragbaar_audio_select_soundfont_preset.argtypes = [
            ctypes.c_void_p, ctypes.c_int,
        ]
        self._library.ragbaar_audio_select_soundfont_preset_for_channel.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
        ]
        self._library.ragbaar_audio_set_master_volume.argtypes = [
            ctypes.c_void_p, ctypes.c_float,
        ]
        self._library.ragbaar_audio_set_master_volume.restype = ctypes.c_int
        self._library.ragbaar_audio_set_reverb_mix.argtypes = [
            ctypes.c_void_p, ctypes.c_float,
        ]
        self._library.ragbaar_audio_set_reverb_mix.restype = ctypes.c_int

        encoded_piano_path = str(piano_soundfont_path.resolve()).encode("utf-8")
        encoded_general_midi_path = str(general_midi_soundfont_path.resolve()).encode("utf-8")
        self._handle = self._library.ragbaar_audio_create(
            encoded_piano_path, encoded_general_midi_path,
        )
        if not self._handle:
            detail = self._library.ragbaar_audio_last_error()
            message = detail.decode("utf-8", errors="replace") if detail else "unknown error"
            raise RuntimeError(f"JUCE could not initialize the piano/audio device: {message}")

    def note_on(self, channel: int, note: int, velocity: float) -> bool:
        return bool(self._library.ragbaar_audio_note_on(self._handle, channel, note, velocity))

    def note_off(self, channel: int, note: int) -> bool:
        return bool(self._library.ragbaar_audio_note_off(self._handle, channel, note))

    def all_notes_off(self) -> None:
        if self._handle:
            self._library.ragbaar_audio_all_notes_off(self._handle)

    def select_instrument(self, index: int) -> bool:
        return bool(self._library.ragbaar_audio_select_instrument(self._handle, index))

    def select_instrument_for_channel(self, channel: int, index: int) -> bool:
        return bool(self._library.ragbaar_audio_select_instrument_for_channel(
            self._handle, channel, index,
        ))

    def select_soundfont_preset(self, preset: int) -> bool:
        return bool(self._library.ragbaar_audio_select_soundfont_preset(self._handle, preset))

    def select_soundfont_preset_for_channel(self, channel: int, preset: int) -> bool:
        return bool(self._library.ragbaar_audio_select_soundfont_preset_for_channel(
            self._handle, channel, preset,
        ))

    def set_master_volume(self, volume: float) -> bool:
        return bool(self._library.ragbaar_audio_set_master_volume(self._handle, volume))

    def set_reverb_mix(self, wet_mix: float) -> bool:
        return bool(self._library.ragbaar_audio_set_reverb_mix(
            self._handle,
            max(0.0, min(0.25, wet_mix)),
        ))

    def close(self) -> None:
        if self._handle:
            self._library.ragbaar_audio_destroy(self._handle)
            self._handle = None


class JuceMidiOutputBridge:
    """Route playback to one JUCE-enumerated external MIDI output."""

    is_external_midi_output = True

    @staticmethod
    def _library_path() -> Path:
        return _audio_bridge_path()

    @staticmethod
    def available_devices() -> list[tuple[str, str]]:
        library = ctypes.CDLL(str(JuceMidiOutputBridge._library_path()))
        try:
            library.ragbaar_midi_output_device_count.restype = ctypes.c_int
            library.ragbaar_midi_output_device_info.argtypes = [
                ctypes.c_int,
                ctypes.POINTER(ctypes.c_char),
                ctypes.c_int,
                ctypes.POINTER(ctypes.c_char),
                ctypes.c_int,
            ]
            library.ragbaar_midi_output_device_info.restype = ctypes.c_int
            count = library.ragbaar_midi_output_device_count()
        except AttributeError as error:
            raise RuntimeError(
                "MIDI output support is missing from the audio bridge; rebuild the bridge"
            ) from error

        devices: list[tuple[str, str]] = []
        for index in range(count):
            identifier = ctypes.create_string_buffer(1024)
            name = ctypes.create_string_buffer(1024)
            if not library.ragbaar_midi_output_device_info(
                index, identifier, len(identifier), name, len(name),
            ):
                continue
            devices.append((
                name.value.decode("utf-8", errors="replace"),
                identifier.value.decode("utf-8", errors="replace"),
            ))
        return devices

    def __init__(self, device_identifier: str) -> None:
        self._library = ctypes.CDLL(str(self._library_path()))
        self._library.ragbaar_midi_output_open.argtypes = [ctypes.c_char_p]
        self._library.ragbaar_midi_output_open.restype = ctypes.c_void_p
        self._library.ragbaar_midi_output_close.argtypes = [ctypes.c_void_p]
        self._library.ragbaar_midi_output_note_on.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_float,
        ]
        self._library.ragbaar_midi_output_note_on.restype = ctypes.c_int
        self._library.ragbaar_midi_output_note_off.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
        ]
        self._library.ragbaar_midi_output_note_off.restype = ctypes.c_int
        self._library.ragbaar_midi_output_program_change.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
        ]
        self._library.ragbaar_midi_output_program_change.restype = ctypes.c_int
        self._library.ragbaar_midi_output_all_notes_off.argtypes = [ctypes.c_void_p]
        self._library.ragbaar_midi_output_set_volume.argtypes = [
            ctypes.c_void_p, ctypes.c_float,
        ]
        self._library.ragbaar_midi_output_set_volume.restype = ctypes.c_int
        self._handle = self._library.ragbaar_midi_output_open(
            device_identifier.encode("utf-8"),
        )
        if not self._handle:
            raise RuntimeError(f"Could not open MIDI output: {device_identifier}")

    def note_on(self, channel: int, note: int, velocity: float) -> bool:
        return bool(self._library.ragbaar_midi_output_note_on(
            self._handle, channel, note, velocity,
        ))

    def note_off(self, channel: int, note: int) -> bool:
        return bool(self._library.ragbaar_midi_output_note_off(
            self._handle, channel, note,
        ))

    def all_notes_off(self) -> None:
        if self._handle:
            self._library.ragbaar_midi_output_all_notes_off(self._handle)

    def select_instrument(self, index: int) -> bool:
        return True

    def select_instrument_for_channel(self, channel: int, index: int) -> bool:
        return 1 <= channel <= 16 and index >= 0

    def select_soundfont_preset(self, preset: int) -> bool:
        return self.select_soundfont_preset_for_channel(1, preset)

    def select_soundfont_preset_for_channel(self, channel: int, preset: int) -> bool:
        return bool(self._library.ragbaar_midi_output_program_change(
            self._handle, channel, preset,
        ))

    def set_master_volume(self, volume: float) -> bool:
        return bool(self._library.ragbaar_midi_output_set_volume(
            self._handle, max(0.0, min(1.0, volume)),
        ))

    def set_reverb_mix(self, wet_mix: float) -> bool:
        return True

    def close(self) -> None:
        if self._handle:
            self._library.ragbaar_midi_output_close(self._handle)
            self._handle = None


class MusicPlayback:
    """Consume captured event summaries away from both the Qt and audio threads."""

    instrument_options = (
        ("Upright Piano", 0, None),
        ("Bass Guitar", 1, 33),
        ("Violin", 3, 40),
        ("Electric Guitar", 4, 27),
        ("Sweep Pad", 8, 95),
        ("Rhodes Electric Piano", 6, 4),
    )
    default_trigger_assignments: ClassVar[dict[str, int]] = {
        "keyboard": 0,
        "mouse_click": 0,
        "mouse_move": 4,
        "scroll": 4,
        "accompaniment": 5,
    }
    accompaniment_instrument = 5
    instrument_reverb_mix = (0.10, 0.025, 0.06, 0.08, 0.16, 0.12)
    instrument_accompaniment_limits = (8, 2, 2, 5, 4, 6)
    accompaniment_velocity = 0.30
    melody_velocity_gain = 1.2
    default_tempo_bpm = 60
    minimum_tempo_bpm = 50
    maximum_tempo_bpm = 120
    clock_subdivision = 4
    mouse_gesture_hold = 0.35
    scroll_hold_timeout = 0.35
    note_release_tail = 0.15

    def __init__(self) -> None:
        self._events: queue.Queue[_MusicInput] = queue.Queue(maxsize=256)
        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._submit_lock = threading.Lock()
        self._tempo_lock = threading.Lock()
        self._instrument_lock = threading.Lock()
        self._volume_lock = threading.Lock()
        self._output_lock = threading.Lock()
        self._output_mode = "internal"
        self._midi_output_identifier = ""
        self._tempo_bpm = self.default_tempo_bpm
        self._trigger_assignments = dict(self.default_trigger_assignments)
        self._volume_percent = 100
        self._last_scroll_note = 0.0
        self._thread: threading.Thread | None = None
        self._status_callback = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def tempo_bpm(self) -> int:
        with self._tempo_lock:
            return self._tempo_bpm

    def set_tempo(self, bpm: int) -> None:
        tempo = max(self.minimum_tempo_bpm, min(self.maximum_tempo_bpm, int(bpm)))
        with self._tempo_lock:
            self._tempo_bpm = tempo

    @property
    def trigger_assignments(self) -> dict[str, int]:
        with self._instrument_lock:
            return dict(self._trigger_assignments)

    def set_trigger_assignment(self, source: str, selection: int | None) -> None:
        if source not in self.default_trigger_assignments:
            raise ValueError(f"Unsupported trigger source: {source}")
        if selection is not None:
            selection = int(selection)
            if not 0 <= selection < len(self.instrument_options):
                raise ValueError(f"Unsupported instrument selection: {selection}")
        with self._instrument_lock:
            if selection is None:
                self._trigger_assignments.pop(source, None)
            else:
                self._trigger_assignments[source] = selection

    def set_instrument(self, selection: int) -> None:
        """Retain the legacy API by assigning every trigger to one instrument."""
        selection = int(selection)
        if not 0 <= selection < len(self.instrument_options):
            raise ValueError(f"Unsupported instrument selection: {selection}")
        with self._instrument_lock:
            self._trigger_assignments = {
                source: selection for source in self.default_trigger_assignments
            }

    def _assignment_for(self, source: str) -> int | None:
        with self._instrument_lock:
            return self._trigger_assignments.get(source)

    @property
    def volume_percent(self) -> int:
        with self._volume_lock:
            return self._volume_percent

    def set_volume(self, percent: int) -> None:
        volume = max(0, min(100, int(percent)))
        with self._volume_lock:
            self._volume_percent = volume

    @property
    def output_destination(self) -> tuple[str, str]:
        with self._output_lock:
            return self._output_mode, self._midi_output_identifier

    def set_output_destination(self, mode: str, device_identifier: str = "") -> None:
        if mode not in {"internal", "external"}:
            raise ValueError(f"Unsupported audio output mode: {mode}")
        with self._output_lock:
            self._output_mode = mode
            self._midi_output_identifier = device_identifier.strip()

    @classmethod
    def _clock_interval(cls, bpm: int) -> float:
        return 60.0 / (bpm * cls.clock_subdivision)

    def start(self, status_callback) -> None:
        if self.running:
            return

        self._status_callback = status_callback
        self._last_scroll_note = 0.0
        self._accompaniment_notes: set[int] = set()
        self._ready_event.clear()
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="RagbaarMusicPlayback",
            daemon=False,
        )
        self._thread.start()

    def submit(self, event: CapturedInput) -> None:
        if not self.running or not self._ready_event.is_set():
            return
        if event.source == "scroll" and event.action == "pulse":
            now = time.monotonic()
            with self._submit_lock:
                if now - self._last_scroll_note < self._clock_interval(self.tempo_bpm):
                    return
                self._last_scroll_note = now

        music_input = _MusicInput(
            source=event.source,
            action=event.action,
            identifier=event.identifier,
            event_class=event.event_class,
        )
        try:
            self._events.put_nowait(music_input)
        except queue.Full:
            if event.action != "release":
                return
            try:
                self._events.get_nowait()
            except queue.Empty:
                pass
            try:
                self._events.put_nowait(music_input)
            except queue.Full:
                pass

    def stop(self, timeout: float = 4.0) -> None:
        thread = self._thread
        if thread is None:
            return

        self._ready_event.clear()
        self._stop_event.set()
        thread.join(timeout)
        if thread.is_alive():
            raise RuntimeError("Pop909/audio worker did not stop within the timeout")
        self._thread = None
        self._status_callback = None
        while True:
            try:
                self._events.get_nowait()
            except queue.Empty:
                break

    def _report_status(self, message: str) -> None:
        callback = self._status_callback
        if callback is not None:
            try:
                callback(message)
            except Exception:
                pass

    def _run(self) -> None:
        audio = None
        try:
            self._report_status("Loading Pop909 and audio output")
            assets_dir = Path(__file__).resolve().parent / "assets" / "music"
            audio_assets = Path(__file__).resolve().parent / "assets" / "audio"
            piano_soundfont = audio_assets / "FreePats-Upright-Piano-KW.sf2"
            general_midi_soundfont = audio_assets / "TimGM6mb.sf2"
            generator = Pop909Generator(assets_dir)
            with self._output_lock:
                output_mode = self._output_mode
                midi_output_identifier = self._midi_output_identifier
            if output_mode == "external":
                if not midi_output_identifier:
                    raise RuntimeError("Select an external MIDI output in Settings")
                audio = JuceMidiOutputBridge(midi_output_identifier)
            else:
                audio = JuceAudioBridge(piano_soundfont, general_midi_soundfont)
            self._ready_event.set()
            self._report_status("Pop909 instruments ready")
            self._play_events(generator, audio)
        except Exception as error:
            self._report_status(f"Sound unavailable · {error}")
        finally:
            self._ready_event.clear()
            if audio is not None:
                audio.all_notes_off()
                audio.close()

    def _play_events(
        self,
        generator: Pop909Generator,
        audio: JuceAudioBridge | JuceMidiOutputBridge,
    ) -> None:
        active_notes: dict[str, tuple[int, int]] = {}
        scheduled_offs: list[tuple[float, int, int, str | None]] = []
        scroll_deadlines: dict[str, float] = {}
        pending_events: list[_MusicInput] = []
        movement_deadline: float | None = None
        current_tempo = self.tempo_bpm
        tick_duration = self._clock_interval(current_tempo)
        current_volume = -1
        requested_volume = self.volume_percent
        if audio.set_master_volume(requested_volume / 100.0):
            current_volume = requested_volume
        for selection in range(len(self.instrument_options)):
            if not self._apply_instrument(audio, selection):
                self._report_status("Instrument selection command queue is full")
        audio.set_reverb_mix(self.instrument_reverb_mix[0])

        startup_frame = generator.next_frame(melody_top_n=1)
        for _ in range(3):
            if np.any(startup_frame):
                break
            startup_frame = generator.next_frame(melody_top_n=1)

        startup_time = time.monotonic()
        startup_melody = (
            np.flatnonzero(startup_frame[Pop909Generator.melody_slice])
            + Pop909Generator.pitch_low
        )
        melody_selection = self._assignment_for("keyboard")
        if startup_melody.size and melody_selection is not None:
            melody_channel = melody_selection + 1
            startup_note = self._arrange_melody_note(int(startup_melody[0]), melody_selection)
            if audio.note_on(
                melody_channel,
                startup_note,
                self._velocity_for("startup", melody_selection),
            ):
                scheduled_offs.append((
                    startup_time + 2.0 * tick_duration,
                    melody_channel,
                    startup_note,
                    None,
                ))
            else:
                self._report_status("Audio command queue is full")

        raw_startup_accompaniment = (
            np.flatnonzero(startup_frame[Pop909Generator.accompaniment_slice])
            + Pop909Generator.pitch_low
        )
        accompaniment_selection = self._assignment_for("accompaniment")
        if accompaniment_selection is None:
            accompaniment_selection = self.accompaniment_instrument
        accompaniment_channel = accompaniment_selection + 1
        startup_accompaniment = self._arrange_accompaniment_notes(
            raw_startup_accompaniment, accompaniment_selection,
        )
        for pitch in startup_accompaniment:
            if not audio.note_on(
                accompaniment_channel,
                int(pitch),
                self._accompaniment_velocity_for(accompaniment_selection),
            ):
                self._report_status("Audio command queue is full")
        self._accompaniment_notes = {int(pitch) for pitch in raw_startup_accompaniment}
        self._rendered_accompaniment_notes = {
            (accompaniment_channel, int(pitch))
            for pitch in startup_accompaniment
        }
        self._report_status(f"Music started · {current_tempo} BPM")
        next_tick = time.monotonic() + tick_duration

        while not self._stop_event.is_set():
            now = time.monotonic()

            requested_volume = self.volume_percent
            if requested_volume != current_volume:
                if audio.set_master_volume(requested_volume / 100.0):
                    current_volume = requested_volume

            requested_tempo = self.tempo_bpm
            if requested_tempo != current_tempo:
                elapsed_fraction = 1.0 - min(1.0, max(0.0, next_tick - now) / tick_duration)
                tick_duration = self._clock_interval(requested_tempo)
                next_tick = now + (1.0 - elapsed_fraction) * tick_duration
                current_tempo = requested_tempo

            timeout = min(0.02, max(0.0, next_tick - now))
            try:
                event = self._events.get(timeout=timeout)
                if event.action == "release":
                    active = active_notes.pop(event.identifier, None)
                    if active is not None:
                        scheduled_offs.append((
                            time.monotonic() + self.note_release_tail,
                            active[1],
                            active[0],
                            event.identifier,
                        ))
                    if event.identifier == "mouse_move":
                        movement_deadline = None
                elif event.action == "pulse" and event.source == "scroll":
                    if event.identifier in active_notes:
                        scroll_deadlines[event.identifier] = (
                            time.monotonic() + self.scroll_hold_timeout
                        )
                pending_events.append(event)
            except queue.Empty:
                pass

            now = time.monotonic()
            remaining_offs: list[tuple[float, int, int, str | None]] = []
            for due_at, channel, note, identifier in scheduled_offs:
                if due_at <= now:
                    if not audio.note_off(channel, note):
                        remaining_offs.append((now + 0.02, channel, note, identifier))
                else:
                    remaining_offs.append((due_at, channel, note, identifier))
            scheduled_offs = remaining_offs

            if movement_deadline is not None and movement_deadline <= now:
                movement = active_notes.pop("mouse_move", None)
                if movement is not None:
                    scheduled_offs.append((
                        now + self.note_release_tail,
                        movement[1],
                        movement[0],
                        "mouse_move",
                    ))
                movement_deadline = None

            expired_scrolls = [
                identifier
                for identifier, deadline in scroll_deadlines.items()
                if deadline <= now
            ]
            for identifier in expired_scrolls:
                active = active_notes.pop(identifier, None)
                scroll_deadlines.pop(identifier, None)
                if active is not None:
                    scheduled_offs.append((
                        now + self.note_release_tail,
                        active[1],
                        active[0],
                        identifier,
                    ))

            if now < next_tick:
                continue

            tick_events, pending_events = pending_events, []
            triggers: list[_MusicInput] = []
            released_triggers: list[bool] = []
            latest_trigger_by_identifier: dict[str, int] = {}
            pending_scroll_ids: set[str] = set()
            for event in tick_events:
                if event.action == "release":
                    active = active_notes.pop(event.identifier, None)
                    if active is not None:
                        scheduled_offs.append((
                            now + self.note_release_tail,
                            active[1],
                            active[0],
                            event.identifier,
                        ))
                    scroll_deadlines.pop(event.identifier, None)
                    trigger_index = latest_trigger_by_identifier.get(event.identifier)
                    if trigger_index is not None:
                        released_triggers[trigger_index] = True
                    if event.identifier == "mouse_move":
                        movement_deadline = None
                    continue

                if event.action == "hold":
                    if event.identifier == "mouse_move" and "mouse_move" in active_notes:
                        movement_deadline = now + self.mouse_gesture_hold
                    continue

                if event.action == "pulse" and event.source == "scroll":
                    if event.identifier in active_notes:
                        scroll_deadlines[event.identifier] = now + self.scroll_hold_timeout
                    elif event.identifier not in pending_scroll_ids:
                        for active_scroll_id in tuple(scroll_deadlines):
                            if active_scroll_id != event.identifier:
                                active_scroll = active_notes.pop(active_scroll_id, None)
                                scroll_deadlines.pop(active_scroll_id, None)
                                if active_scroll is not None:
                                    scheduled_offs.append((
                                        now + self.note_release_tail,
                                        active_scroll[1],
                                        active_scroll[0],
                                        active_scroll_id,
                                    ))
                        pending_scroll_ids.add(event.identifier)
                        if self._assignment_for(event.source) is not None:
                            latest_trigger_by_identifier[event.identifier] = len(triggers)
                            triggers.append(event)
                            released_triggers.append(False)
                    continue

                if event.action == "onset" and self._assignment_for(event.source) is not None:
                    latest_trigger_by_identifier[event.identifier] = len(triggers)
                    triggers.append(event)
                    released_triggers.append(False)

            frame = generator.next_frame(melody_top_n=len(triggers))
            melody_pitches = np.flatnonzero(frame[Pop909Generator.melody_slice]) + Pop909Generator.pitch_low

            for trigger_index, (event, pitch) in enumerate(zip(triggers, melody_pitches)):
                instrument_selection = self._assignment_for(event.source)
                if instrument_selection is None:
                    continue
                note = self._arrange_melody_note(int(pitch), instrument_selection)
                previous = active_notes.pop(event.identifier, None)
                if previous is not None:
                    scheduled_offs.append((
                        time.monotonic() + self.note_release_tail,
                        previous[1],
                        previous[0],
                        event.identifier,
                    ))

                channel = instrument_selection + 1
                velocity = self._velocity_for(event.event_class, instrument_selection)
                if not audio.note_on(channel, note, velocity):
                    self._report_status("Audio command queue is full")
                    continue

                started_at = time.monotonic()
                if event.source == "scroll":
                    active_notes[event.identifier] = (note, channel)
                    scroll_deadlines[event.identifier] = started_at + self.scroll_hold_timeout
                elif released_triggers[trigger_index]:
                    scheduled_offs.append((
                        started_at + self.note_release_tail,
                        channel,
                        note,
                        event.identifier,
                    ))
                else:
                    active_notes[event.identifier] = (note, channel)
                    if event.source == "mouse_move":
                        movement_deadline = started_at + self.mouse_gesture_hold

            raw_accompaniment_pitches = (
                np.flatnonzero(frame[Pop909Generator.accompaniment_slice])
                + Pop909Generator.pitch_low
            )
            raw_accompaniment = {int(note) for note in raw_accompaniment_pitches}
            accompaniment_selection = self._assignment_for("accompaniment")
            if accompaniment_selection is None:
                accompaniment_selection = self.accompaniment_instrument
            accompaniment_channel = accompaniment_selection + 1
            arranged_accompaniment = self._arrange_accompaniment_notes(
                np.asarray(sorted(raw_accompaniment), dtype=np.int16),
                accompaniment_selection,
            )
            rendered_accompaniment = {
                (accompaniment_channel, note) for note in arranged_accompaniment
            }
            previous_accompaniment = getattr(self, "_rendered_accompaniment_notes", set())
            for channel, note in sorted(rendered_accompaniment - previous_accompaniment):
                audio.note_on(
                    channel,
                    note,
                    self._accompaniment_velocity_for(accompaniment_selection),
                )
            for channel, note in sorted(previous_accompaniment - rendered_accompaniment):
                audio.note_off(channel, note)
            self._accompaniment_notes = raw_accompaniment
            self._rendered_accompaniment_notes = rendered_accompaniment

            now = time.monotonic()
            next_tick += tick_duration
            if next_tick <= now:
                next_tick = now + tick_duration

        audio.all_notes_off()
        self._accompaniment_notes = set()

    @staticmethod
    def _apply_instrument(
        audio: JuceAudioBridge | JuceMidiOutputBridge,
        selection: int,
    ) -> bool:
        _name, engine_index, preset = MusicPlayback.instrument_options[selection]
        channel = selection + 1
        if not audio.select_instrument_for_channel(channel, engine_index):
            return False
        if preset is None and getattr(audio, "is_external_midi_output", False):
            preset = 0
        return preset is None or audio.select_soundfont_preset_for_channel(channel, preset)

    @classmethod
    def _velocity_for(cls, event_class: str, instrument_selection: int = 0) -> float:
        if event_class.startswith("mousemove"):
            base_velocity = 0.42
        elif event_class.startswith("scroll_"):
            base_velocity = 0.48
        elif event_class.startswith("click_"):
            base_velocity = 0.78
        elif event_class in {"typing_space", "typing_newline"}:
            base_velocity = 0.72
        else:
            base_velocity = 0.62
        instrument_gain = (1.0, 0.82, 0.78, 0.88, 0.72, 0.80)[instrument_selection]
        return min(1.0, base_velocity * cls.melody_velocity_gain * instrument_gain)

    @classmethod
    def _accompaniment_velocity_for(cls, instrument_selection: int) -> float:
        return (0.30, 0.22, 0.15, 0.20, 0.12, 0.20)[instrument_selection]

    @staticmethod
    def _fold_note_to_range(note: int, lower: int, upper: int) -> int:
        while note > upper:
            note -= 12
        while note < lower:
            note += 12
        return int(note)

    @classmethod
    def _arrange_melody_note(cls, note: int, instrument_selection: int) -> int:
        if cls.instrument_options[instrument_selection][0] == "Bass Guitar":
            return cls._fold_note_to_range(note - 12, 28, 55)
        instrument_name = cls.instrument_options[instrument_selection][0]
        if instrument_name == "Violin":
            return int(np.clip(note, 55, 84))
        if instrument_name == "Sweep Pad":
            return int(np.clip(note, 48, 84))
        if instrument_name == "Rhodes Electric Piano":
            return int(np.clip(note, 33, 96))
        return int(np.clip(note, 21, 108))

    @classmethod
    def _arrange_accompaniment_notes(
        cls,
        pitches: Iterable[int],
        instrument_selection: int,
    ) -> list[int]:
        name = cls.instrument_options[instrument_selection][0]
        arranged = [int(pitch) for pitch in pitches]
        if name == "Bass Guitar":
            arranged = [
                cls._fold_note_to_range(pitch - 12, 28, 55)
                for pitch in arranged
            ]
            arranged = sorted(set(arranged))[-3:]
        elif name == "Violin":
            arranged = [int(np.clip(pitch, 55, 84)) for pitch in arranged]
            arranged = sorted(set(arranged))[-2:]
        elif name == "Sweep Pad":
            arranged = [int(np.clip(pitch, 48, 84)) for pitch in arranged]
            arranged = sorted(set(arranged))[-4:]
        elif name == "Rhodes Electric Piano":
            arranged = [int(np.clip(pitch, 36, 88)) for pitch in arranged]
            arranged = sorted(set(arranged))[-6:]
        else:
            limit = cls.instrument_accompaniment_limits[instrument_selection]
            arranged = sorted(set(arranged))[-limit:]
        return arranged
