"""Background LSTM inference and JUCE note playback for captured input."""

from __future__ import annotations

import ctypes
import json
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ragbaarhci.input_capture import CapturedInput


@dataclass(frozen=True)
class _MusicInput:
    source: str
    action: str
    identifier: str
    event_class: str


class OnnxMelodyGenerator:
    """Run the bundled Essen LSTM and advance its note-token context."""

    sequence_length = 64

    def __init__(self, assets_dir: Path) -> None:
        try:
            import onnxruntime as ort
        except ImportError as error:
            raise RuntimeError(
                "ONNX Runtime is missing. Install the app dependencies with "
                "'python -m pip install -r requirements.txt'."
            ) from error

        model_path = assets_dir / "ragbaar_lstm_final.onnx"
        mapping_path = assets_dir / "mapping.json"
        dataset_path = assets_dir / "single_file_dataset.txt"
        for path in (model_path, mapping_path, dataset_path):
            if not path.is_file():
                raise RuntimeError(f"LSTM asset is missing: {path}")

        with mapping_path.open("r", encoding="utf-8") as mapping_file:
            self.mapping: dict[str, int] = json.load(mapping_file)
        self.reverse_mapping = {index: token for token, index in self.mapping.items()}
        self.vocabulary_size = len(self.mapping)
        self.valid_indices = np.asarray(
            [index for index, token in self.reverse_mapping.items() if token.isdigit()],
            dtype=np.int64,
        )
        if self.valid_indices.size == 0:
            raise RuntimeError("The LSTM mapping contains no MIDI note tokens")

        with dataset_path.open("r", encoding="utf-8") as dataset_file:
            tokens = dataset_file.read().split()
        if len(tokens) < self.sequence_length:
            raise RuntimeError("The Essen LSTM seed corpus is shorter than 64 tokens")

        self._rng = np.random.default_rng()
        seed_start = int(self._rng.integers(0, len(tokens) - self.sequence_length + 1))
        self._seed = tokens[seed_start:seed_start + self.sequence_length]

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
            raise RuntimeError("The bundled LSTM has an unsupported ONNX input/output layout")
        self._input_name = inputs[0].name
        self._output_name = outputs[0].name

    def next_note(self) -> int:
        indices = np.asarray(
            [self.mapping.get(token, 0) for token in self._seed[-self.sequence_length:]],
            dtype=np.int64,
        )
        one_hot = np.zeros(
            (1, self.sequence_length, self.vocabulary_size),
            dtype=np.float32,
        )
        one_hot[0, np.arange(self.sequence_length), indices] = 1.0

        output = self._session.run(
            [self._output_name],
            {self._input_name: one_hot},
        )[0]
        logits = np.asarray(output, dtype=np.float64).reshape(-1)
        if logits.size != self.vocabulary_size:
            raise RuntimeError(
                f"Unexpected LSTM output size {logits.size}; expected {self.vocabulary_size}"
            )

        note_logits = logits[self.valid_indices]
        note_logits -= np.max(note_logits)
        probabilities = np.exp(note_logits)
        probability_sum = probabilities.sum()
        if not np.isfinite(probability_sum) or probability_sum <= 0.0:
            raise RuntimeError("The LSTM returned invalid note probabilities")
        probabilities /= probability_sum

        selected_index = int(self._rng.choice(self.valid_indices, p=probabilities))
        token = self.reverse_mapping[selected_index]
        self._seed.append(token)
        del self._seed[:-self.sequence_length]
        return int(token)


class JuceAudioBridge:
    """Thin ctypes wrapper around the JUCE AudioEngine C ABI DLL."""

    def __init__(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        candidates = (
            project_root / "audio" / "build-msvc" / "Release" / "RagbaarAudioBridge.dll",
            project_root / "audio" / "build-msvc" / "Debug" / "RagbaarAudioBridge.dll",
        )
        library_path = next((path for path in candidates if path.is_file()), None)
        if library_path is None:
            raise RuntimeError(
                "The JUCE audio bridge is not built. Run the CMake configure and "
                "Release build commands in audio/README.md."
            )

        self._library = ctypes.CDLL(str(library_path))
        self._library.ragbaar_audio_create.restype = ctypes.c_void_p
        self._library.ragbaar_audio_last_error.restype = ctypes.c_char_p
        self._library.ragbaar_audio_destroy.argtypes = [ctypes.c_void_p]
        self._library.ragbaar_audio_note_on.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_float,
        ]
        self._library.ragbaar_audio_note_off.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self._library.ragbaar_audio_all_notes_off.argtypes = [ctypes.c_void_p]
        self._library.ragbaar_audio_select_instrument.argtypes = [
            ctypes.c_void_p, ctypes.c_int,
        ]

        self._handle = self._library.ragbaar_audio_create()
        if not self._handle:
            detail = self._library.ragbaar_audio_last_error()
            message = detail.decode("utf-8", errors="replace") if detail else "unknown error"
            raise RuntimeError(f"JUCE could not initialize the Windows audio device: {message}")

    def note_on(self, note: int, velocity: float) -> bool:
        return bool(self._library.ragbaar_audio_note_on(self._handle, note, velocity))

    def note_off(self, note: int) -> bool:
        return bool(self._library.ragbaar_audio_note_off(self._handle, note))

    def all_notes_off(self) -> None:
        if self._handle:
            self._library.ragbaar_audio_all_notes_off(self._handle)

    def close(self) -> None:
        if self._handle:
            self._library.ragbaar_audio_destroy(self._handle)
            self._handle = None


class MusicPlayback:
    """Consume captured event summaries away from both the Qt and audio threads."""

    tempo_bpm = 90
    clock_subdivision = 4
    mouse_note_interval = 60.0 / (tempo_bpm * clock_subdivision)
    mouse_note_duration = mouse_note_interval
    minimum_key_note_duration = 0.10
    maximum_key_note_duration = 4.0

    def __init__(self) -> None:
        self._events: queue.Queue[_MusicInput] = queue.Queue(maxsize=256)
        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._submit_lock = threading.Lock()
        self._last_mouse_note = 0.0
        self._thread: threading.Thread | None = None
        self._status_callback = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, status_callback) -> None:
        if self.running:
            return

        self._status_callback = status_callback
        self._last_mouse_note = 0.0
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
        if event.source == "mouse_move":
            now = time.monotonic()
            with self._submit_lock:
                if now - self._last_mouse_note < self.mouse_note_interval:
                    return
                self._last_mouse_note = now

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
            raise RuntimeError("LSTM/audio worker did not stop within the timeout")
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
            self._report_status("Monitoring active · loading Essen LSTM and audio")
            assets_dir = Path(__file__).resolve().parent / "assets" / "music"
            generator = OnnxMelodyGenerator(assets_dir)
            audio = JuceAudioBridge()
            self._ready_event.set()
            self._report_status("Monitoring active · LSTM and JUCE audio ready")
            self._play_events(generator, audio)
        except Exception as error:
            self._report_status(f"Monitoring active · music unavailable: {error}")
        finally:
            self._ready_event.clear()
            if audio is not None:
                audio.all_notes_off()
                audio.close()

    def _play_events(self, generator: OnnxMelodyGenerator, audio: JuceAudioBridge) -> None:
        active_notes: dict[str, tuple[int, float]] = {}
        scheduled_offs: list[tuple[float, int]] = []
        pending_events: list[_MusicInput] = []
        move_counter = 0
        tick_duration = 60.0 / (self.tempo_bpm * self.clock_subdivision)
        next_tick = time.monotonic() + tick_duration

        while not self._stop_event.is_set():
            now = time.monotonic()
            timeout = min(0.02, max(0.0, next_tick - now))
            try:
                pending_events.append(self._events.get(timeout=timeout))
            except queue.Empty:
                pass

            now = time.monotonic()
            remaining_offs: list[tuple[float, int]] = []
            for due_at, note in scheduled_offs:
                if due_at <= now:
                    audio.note_off(note)
                else:
                    remaining_offs.append((due_at, note))
            scheduled_offs = remaining_offs

            expired_keys = [
                identifier
                for identifier, (_, started_at) in active_notes.items()
                if now - started_at >= self.maximum_key_note_duration
            ]
            for identifier in expired_keys:
                note, _ = active_notes.pop(identifier)
                audio.note_off(note)

            if now < next_tick:
                continue

            tick_events, pending_events = pending_events, []
            for event in tick_events:
                if event.action == "release":
                    active = active_notes.pop(event.identifier, None)
                    if active is not None:
                        note, started_at = active
                        due_at = max(now, started_at + self.minimum_key_note_duration)
                        scheduled_offs.append((due_at, note))
                    continue

                if event.source == "mouse_move":
                    move_counter += 1
                    identifier = f"mouse-move-{move_counter}"
                else:
                    identifier = event.identifier
                    previous = active_notes.pop(identifier, None)
                    if previous is not None:
                        audio.note_off(previous[0])

                note = generator.next_note()
                velocity = self._velocity_for(event.event_class)
                if not audio.note_on(note, velocity):
                    self._report_status("Monitoring active · JUCE note queue is full")
                elif event.source == "mouse_move":
                    scheduled_offs.append((time.monotonic() + self.mouse_note_duration, note))
                else:
                    active_notes[identifier] = (note, time.monotonic())

            now = time.monotonic()
            next_tick += tick_duration
            if next_tick <= now:
                next_tick = now + tick_duration
    @staticmethod
    def _velocity_for(event_class: str) -> float:
        if event_class == "mousemove":
            return 0.34
        if event_class.startswith("click_"):
            return 0.68
        if event_class in {"typing_space", "typing_newline"}:
            return 0.62
        return 0.52
