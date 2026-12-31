package org.ragbaar.hci

/**
 * JNI bindings for the native Ragbaar audio engine (AAudio + TinySoundFont).
 *
 * The engine renders both bundled SoundFonts (the FreePats upright piano and
 * TimGM6mb General MIDI bank) and streams them through a low-latency AAudio
 * stream. Commands are queued lock-free; the audio callback is the consumer.
 */
class NativeAudio private constructor(private val handle: Long) : AutoCloseable {

    companion object {
        init {
            System.loadLibrary("ragbaar_audio")
        }

        /** SoundFont bank selectors shared with the native engine. */
        const val BANK_PIANO = 0
        const val BANK_GENERAL_MIDI = 1

        /**
         * Load both SoundFonts (must already be extracted to plain files, e.g.
         * in the cache directory) and start the AAudio output stream.
         */
        fun create(pianoPath: String, generalMidiPath: String): NativeAudio? {
            val handle = nCreate(pianoPath, generalMidiPath)
            return if (handle != 0L) NativeAudio(handle) else null
        }

        // @JvmStatic makes this a static method on NativeAudio itself, so its
        // JNI symbol is Java_org_ragbaar_hci_NativeAudio_nCreate (a companion
        // member without @JvmStatic would resolve to ..._00024Companion_nCreate
        // and raise UnsatisfiedLinkError at runtime).
        @JvmStatic
        private external fun nCreate(pianoPath: String, generalMidiPath: String): Long
    }

    fun noteOn(channel: Int, note: Int, velocity: Float): Boolean =
        nNoteOn(handle, channel, note, velocity)

    fun noteOff(channel: Int, note: Int): Boolean = nNoteOff(handle, channel, note)

    fun allNotesOff() = nAllNotesOff(handle)

    fun setChannelPreset(channel: Int, bank: Int, preset: Int): Boolean =
        nSetChannelPreset(handle, channel, bank, preset)

    fun setMasterVolume(volume: Float) = nSetMasterVolume(handle, volume)

    override fun close() {
        nDestroy(handle)
    }

    private external fun nNoteOn(handle: Long, channel: Int, note: Int, velocity: Float): Boolean
    private external fun nNoteOff(handle: Long, channel: Int, note: Int): Boolean
    private external fun nAllNotesOff(handle: Long)
    private external fun nSetChannelPreset(handle: Long, channel: Int, bank: Int, preset: Int): Boolean
    private external fun nSetMasterVolume(handle: Long, volume: Float)
    private external fun nDestroy(handle: Long)
}
