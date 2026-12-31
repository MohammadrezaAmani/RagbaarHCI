package org.ragbaar.hci

import android.content.Context
import android.os.Handler
import android.os.Looper
import java.io.File
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Event-driven music transport, ported from the desktop `MusicPlayback` worker.
 *
 * Touch input on Android replaces the global keyboard/mouse hooks of the
 * desktop builds, but the event vocabulary is identical: onsets, holds,
 * releases, and scroll pulses drive the same Pop909 inference loop at the
 * same clock subdivision (4 ticks per beat).
 */
class MusicEngine(
    context: Context,
    onStatus: (String, Boolean) -> Unit,
) : AutoCloseable {

    private val statusLock = Any()
    private val statusListeners = mutableListOf(onStatus)

    /** Additional live status observers (activity, overlay, …). */
    fun addStatusListener(listener: (String, Boolean) -> Unit) {
        synchronized(statusLock) { statusListeners.add(listener) }
    }

    data class Instrument(
        val title: String,
        val bank: Int,
        val preset: Int,
        val reverbLikeGain: Float,
        val velocityGain: Float,
        val accompanimentVelocity: Float,
    )

    /** Mirrors the desktop instrument options, ordered by selection index. */
    val instruments = listOf(
        Instrument("Upright Piano", NativeAudio.BANK_PIANO, 0, 0.10f, 1.00f, 0.30f),
        Instrument("Bass Guitar", NativeAudio.BANK_GENERAL_MIDI, 33, 0.025f, 0.82f, 0.22f),
        Instrument("Violin", NativeAudio.BANK_GENERAL_MIDI, 40, 0.06f, 0.78f, 0.15f),
        Instrument("Electric Guitar", NativeAudio.BANK_GENERAL_MIDI, 27, 0.08f, 0.88f, 0.20f),
        Instrument("Sweep Pad", NativeAudio.BANK_GENERAL_MIDI, 95, 0.16f, 0.72f, 0.12f),
        Instrument("Rhodes E. Piano", NativeAudio.BANK_GENERAL_MIDI, 4, 0.12f, 0.80f, 0.20f),
    )

    data class InputEvent(
        val source: String,
        val action: String,
        val identifier: String,
        val eventClass: String,
    )

    @Volatile var tempoBpm: Int = DEFAULT_TEMPO
        set(value) {
            field = value.coerceIn(MIN_TEMPO, MAX_TEMPO)
        }

    @Volatile var volumePercent: Int = 100
        set(value) {
            field = value.coerceIn(0, 100)
        }

    @Volatile var melodyInstrument: Int = 0
    @Volatile var accompanimentInstrument: Int = 5

    val running: Boolean get() = worker?.isAlive == true && !stopRequested.get()

    private val pendingEvents = ConcurrentLinkedQueue<InputEvent>()
    private val stopRequested = AtomicBoolean(false)
    private val mainHandler = Handler(Looper.getMainLooper())
    private var worker: Thread? = null
    private var audio: NativeAudio? = null
    private var pop909: Pop909? = null
    private val appContext = context.applicationContext

    fun submit(event: InputEvent) {
        if (running) pendingEvents.add(event)
    }

    fun start() {
        if (running) return
        stopRequested.set(false)
        pendingEvents.clear()
        postStatus("Loading Pop909 and audio output", true)
        Thread({
            try {
                startInternal()
            } catch (error: Throwable) {
                // Errors (not just Exceptions) must become a status message,
                // never an unhandled crash on the worker thread.
                postStatus("Sound unavailable · ${error.message}", false)
            }
        }, "RagbaarMusicPlayback").apply {
            isDaemon = false
            worker = this
            start()
        }
    }

    fun stop() {
        if (!running) return
        stopRequested.set(true)
        worker?.join(4000)
        worker = null
        audio?.allNotesOff()
    }

    private fun startInternal() {
        val files = extractAssets()
        val bank = Pop909.parseSeedBank(
            File(files, "music/pop909_seeds.bin").readBytes(),
        )
        pop909 = Pop909(
            File(files, "music/pop909.onnx").readBytes(),
            bank.seeds,
            bank.count,
        )
        val engine = NativeAudio.create(
            File(files, "audio/FreePats-Upright-Piano-KW.sf2").absolutePath,
            File(files, "audio/TimGM6mb.sf2").absolutePath,
        ) ?: throw IllegalStateException("AAudio output could not start")
        audio = engine

        applyAllPresets(engine)
        postStatus("Pop909 instruments ready", true)
        playLoop(engine)
    }

    /** Copy assets to real files once; ONNX/tsf need seekable file access. */
    private fun extractAssets(): File {
        val output = File(appContext.cacheDir, "ragbaar").apply { mkdirs() }
        val entries = listOf(
            "music/pop909.onnx",
            "music/pop909_seeds.bin",
            "audio/FreePats-Upright-Piano-KW.sf2",
            "audio/TimGM6mb.sf2",
        )
        for (entry in entries) {
            val target = File(output, entry)
            if (target.exists() && target.length() > 0) continue
            target.parentFile?.mkdirs()
            appContext.assets.open(entry).use { input ->
                target.outputStream().use { output2 -> input.copyTo(output2) }
            }
        }
        return output
    }

    private fun applyAllPresets(engine: NativeAudio) {
        for (selection in instruments.indices) {
            val instrument = instruments[selection]
            engine.setChannelPreset(selection + 1, instrument.bank, instrument.preset)
        }
        engine.setMasterVolume(volumePercent / 100f)
    }

    private fun playLoop(engine: NativeAudio) {
        val generator = pop909 ?: return
        var currentTempo = tempoBpm
        var tickDuration = clockInterval(currentTempo)
        var currentVolume = -1

        val activeNotes = HashMap<String, Pair<Int, Int>>()            // identifier -> (note, channel)
        val scheduledOffs = mutableListOf<Triple<Long, Int, Int>>()     // (dueAt, channel, note)
        val scrollDeadlines = HashMap<String, Long>()
        var movementDeadline = -1L
        var lastScrollNoteAt = 0L
        var renderedAccompaniment = HashSet<Pair<Int, Int>>()

        fun scheduleOff(channel: Int, note: Int, delayMillis: Long = 150) {
            scheduledOffs.add(Triple(now() + delayMillis * 1_000_000, channel, note))
        }

        fun assignmentFor(source: String): Int = when (source) {
            "accompaniment" -> accompanimentInstrument
            else -> melodyInstrument
        }

        fun velocityFor(eventClass: String, selection: Int): Float {
            val base = when {
                eventClass.startsWith("mousemove") -> 0.42f
                eventClass.startsWith("scroll_") -> 0.48f
                eventClass.startsWith("click_") -> 0.78f
                else -> 0.62f
            }
            val gain = instruments[selection].velocityGain
            return (base * 1.2f * gain).coerceAtMost(1.0f)
        }

        postStatus("Music started · $currentTempo BPM", true)

        // Audible startup confirmation, mirroring the desktop startup note:
        // if the device is silent at this point, audio output itself failed.
        val startupChannel = melodyInstrument + 1
        if (engine.noteOn(startupChannel, 67, 0.5f)) scheduleOff(startupChannel, 67, 900)
        val startupAccompanimentChannel = accompanimentInstrument + 1
        if (engine.noteOn(startupAccompanimentChannel, 52, 0.32f)) {
            scheduleOff(startupAccompanimentChannel, 52, 900)
        }

        var nextTick = now() + tickDuration

        while (!stopRequested.get()) {
            var nowNanos = now()

            val requestedVolume = volumePercent
            if (requestedVolume != currentVolume) {
                engine.setMasterVolume(requestedVolume / 100f)
                currentVolume = requestedVolume
            }
            val requestedTempo = tempoBpm
            if (requestedTempo != currentTempo) {
                val elapsedFraction = 1.0 - (
                    (nextTick - nowNanos).coerceIn(0.0, tickDuration) / tickDuration
                    )
                tickDuration = clockInterval(requestedTempo)
                nextTick = nowNanos + (1.0 - elapsedFraction) * tickDuration
                currentTempo = requestedTempo
            }

            // Drain new events (rate-limit scroll pulses like the desktop).
            while (true) {
                val event = pendingEvents.poll() ?: break
                when (event.action) {
                    "release" -> {
                        val active = activeNotes.remove(event.identifier)
                        if (active != null) scheduleOff(active.second, active.first)
                        if (event.identifier == "mouse_move") movementDeadline = -1L
                    }
                    "hold" -> if (event.identifier == "mouse_move" && "mouse_move" in activeNotes) {
                        movementDeadline = nowNanos + MOUSE_GESTURE_HOLD_MS * 1_000_000
                    }
                    "pulse", "onset" -> {
                        val active = activeNotes[event.identifier]
                        if (event.action == "pulse" && active != null) {
                            // A repeated scroll pulse keeps the held note alive.
                            scrollDeadlines[event.identifier] =
                                nowNanos + SCROLL_HOLD_MS * 1_000_000
                            continue
                        }

                        val previous = activeNotes.remove(event.identifier)
                        if (previous != null) scheduleOff(previous.second, previous.first)

                        if (event.source == "scroll") {
                            val sinceLast = (nowNanos - lastScrollNoteAt) / 1_000_000
                            val interval = (tickDuration / 1_000_000).toLong()
                            if (sinceLast < interval) continue
                            lastScrollNoteAt = nowNanos
                        }

                        val frame = generator.nextFrame(1)
                        val selection = assignmentFor(event.source)
                        val channel = selection + 1
                        val melodyPitch = melodyPitches(frame).firstOrNull() ?: continue
                        val note = arrangeMelodyNote(melodyPitch, selection)
                        if (!engine.noteOn(channel, note, velocityFor(event.eventClass, selection))) {
                            postStatus("Audio command queue is full", true)
                            continue
                        }
                        activeNotes[event.identifier] = note to channel
                        when {
                            event.source == "scroll" -> scrollDeadlines[event.identifier] =
                                nowNanos + SCROLL_HOLD_MS * 1_000_000
                            event.source == "mouse_move" -> movementDeadline =
                                nowNanos + MOUSE_GESTURE_HOLD_MS * 1_000_000
                        }
                    }
                }
            }

            nowNanos = now()

            // Release expired notes.
            val remainingOffs = mutableListOf<Triple<Long, Int, Int>>()
            for ((dueAt, channel, note) in scheduledOffs) {
                if (dueAt <= nowNanos) engine.noteOff(channel, note)
                else remainingOffs.add(Triple(dueAt, channel, note))
            }
            scheduledOffs.clear()
            scheduledOffs.addAll(remainingOffs)

            if (movementDeadline in 1..nowNanos) {
                val movement = activeNotes.remove("mouse_move")
                if (movement != null) scheduleOff(movement.second, movement.first)
                movementDeadline = -1L
            }
            for ((identifier, deadline) in scrollDeadlines.toList()) {
                if (deadline <= nowNanos) {
                    scrollDeadlines.remove(identifier)
                    val scroll = activeNotes.remove(identifier)
                    if (scroll != null) scheduleOff(scroll.second, scroll.first)
                }
            }

            if (nowNanos < nextTick) {
                Thread.sleep(2)
                continue
            }

            // Tick: apply the latest accompaniment frame.
            val frame = generator.nextFrame(0)
            val accompanimentSelection = accompanimentInstrument
            val accompanimentChannel = accompanimentSelection + 1
            val accompanimentNotes = arrangeAccompanimentNotes(frame, accompanimentSelection)
            val rendered = accompanimentNotes.map { accompanimentChannel to it }.toHashSet()
            for ((channel, note) in rendered - renderedAccompaniment) {
                engine.noteOn(channel, note, instruments[accompanimentSelection].accompanimentVelocity)
            }
            for ((channel, note) in renderedAccompaniment - rendered) {
                engine.noteOff(channel, note)
            }
            renderedAccompaniment = rendered

            nowNanos = now()
            nextTick += tickDuration
            if (nextTick <= nowNanos) nextTick = nowNanos + tickDuration
        }

        audio?.allNotesOff()
        postStatus("Music stopped", false)
    }

    private fun melodyPitches(frame: FloatArray): List<Int> =
        (0 until Pop909.PITCHES_PER_CHANNEL)
            .filter { frame[Pop909.MELODY_SLICE + it] > 0.5f }
            .map { it + Pop909.PITCH_LOW }

    private fun clockInterval(bpm: Int): Double =
        60_000_000_000.0 / (bpm * CLOCK_SUBDIVISION)

    private fun now(): Long = System.nanoTime()

    private fun arrangeMelodyNote(note: Int, selection: Int): Int = when (instruments[selection].title) {
        "Bass Guitar" -> foldNoteToRange(note - 12, 28, 55)
        "Violin" -> note.coerceIn(55, 84)
        "Sweep Pad" -> note.coerceIn(48, 84)
        "Rhodes E. Piano" -> note.coerceIn(33, 96)
        else -> note.coerceIn(21, 108)
    }

    private fun arrangeAccompanimentNotes(frame: FloatArray, selection: Int): List<Int> {
        val pitches = (0 until Pop909.PITCHES_PER_CHANNEL)
            .filter { frame[Pop909.ACCOMPANIMENT_SLICE + it] > 0.5f }
            .map { it + Pop909.PITCH_LOW }
        val title = instruments[selection].title
        val arranged = when (title) {
            "Bass Guitar" -> pitches.map { foldNoteToRange(it - 12, 28, 55) }.sorted().distinct().takeLast(3)
            "Violin" -> pitches.map { it.coerceIn(55, 84) }.sorted().distinct().takeLast(2)
            "Sweep Pad" -> pitches.map { it.coerceIn(48, 84) }.sorted().distinct().takeLast(4)
            "Rhodes E. Piano" -> pitches.map { it.coerceIn(36, 88) }.sorted().distinct().takeLast(6)
            else -> pitches.sorted().distinct().takeLast(8)
        }
        return arranged
    }

    private fun foldNoteToRange(note: Int, lower: Int, upper: Int): Int {
        var folded = note
        while (folded > upper) folded -= 12
        while (folded < lower) folded += 12
        return folded
    }

    private fun postStatus(message: String, active: Boolean) {
        val listeners = synchronized(statusLock) { statusListeners.toList() }
        mainHandler.post {
            listeners.forEach { listener ->
                runCatching { listener(message, active) }
            }
        }
    }

    override fun close() {
        stop()
        pop909?.close()
        audio?.close()
        audio = null
        pop909 = null
    }

    companion object {
        val DEFAULT_INSTRUMENT_TITLES = listOf(
            "Upright Piano", "Bass Guitar", "Violin",
            "Electric Guitar", "Sweep Pad", "Rhodes E. Piano",
        )

        const val DEFAULT_TEMPO = 60
        const val MIN_TEMPO = 50
        const val MAX_TEMPO = 120
        const val CLOCK_SUBDIVISION = 4
        const val MOUSE_GESTURE_HOLD_MS = 350L
        const val SCROLL_HOLD_MS = 350L

        /** Eight mouse-movement direction buckets shared with the desktop capture. */
        val DIRECTIONS = arrayOf("E", "NE", "N", "NW", "W", "SW", "S", "SE")

        fun directionBucket(dx: Float, dy: Float): Int {
            val angle = (Math.toDegrees(atan2(-dy.toDouble(), dx.toDouble())) + 360.0) % 360.0
            return (Math.floor(angle / 45.0 + 0.5) % 8).toInt()
        }

        private fun atan2(y: Double, x: Double): Double = kotlin.math.atan2(y, x)
    }
}
