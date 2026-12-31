package org.ragbaar.hci

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.io.Closeable
import java.nio.FloatBuffer
import java.nio.LongBuffer
import java.util.concurrent.ThreadLocalRandom

/**
 * Frame-by-frame Pop909 LSTM inference, ported 1:1 from the desktop Python
 * engine (`ragbaarhci/music_playback.py`) so both platforms produce the same
 * music for the same seed and input stream.
 */
class Pop909(
    modelBytes: ByteArray,
    seeds: FloatArray,
    seedCount: Int,
) : Closeable {

    companion object {
        const val PITCH_LOW = 21
        const val PITCHES_PER_CHANNEL = 88
        const val MELODY_SLICE = 0
        const val ACCOMPANIMENT_SLICE = 88
        const val SEQUENCE_LENGTH = 64
        const val FRAME_SIZE = 176

        const val SEED_MAGIC = 0x52424752

        /** Seed-bank container format written by scripts/export_android_assets.py */
        data class SeedBank(val seeds: FloatArray, val count: Int) {
            val sequenceLength: Int get() = SEQUENCE_LENGTH
            val frameSize: Int get() = FRAME_SIZE
        }

        fun parseSeedBank(bytes: ByteArray): SeedBank {
            require(bytes.size >= 16) { "Seed bank too small" }
            val magic = readInt32(bytes, 0)
            val count = readInt32(bytes, 4)
            val sequenceLength = readInt32(bytes, 8)
            val frameSize = readInt32(bytes, 12)
            require(magic == SEED_MAGIC) { "Bad seed-bank magic: 0x${magic.toString(16)}" }
            require(
                sequenceLength == SEQUENCE_LENGTH && frameSize == FRAME_SIZE,
            ) { "Unsupported seed layout: $sequenceLength x $frameSize" }
            val expected = 16 + count * sequenceLength * frameSize * 4
            require(bytes.size >= expected) { "Seed bank truncated: ${bytes.size} < $expected" }

            val seeds = FloatArray(count * sequenceLength * frameSize)
            var offset = 16
            for (index in seeds.indices) {
                val bits = readInt32(bytes, offset)
                seeds[index] = Float.fromBits(bits)
                offset += 4
            }
            return SeedBank(seeds, count)
        }

        private fun readInt32(bytes: ByteArray, offset: Int): Int =
            (bytes[offset].toInt() and 0xFF) or
                ((bytes[offset + 1].toInt() and 0xFF) shl 8) or
                ((bytes[offset + 2].toInt() and 0xFF) shl 16) or
                ((bytes[offset + 3].toInt() and 0xFF) shl 24)
    }

    private val environment: OrtEnvironment = OrtEnvironment.getEnvironment()
    private val session: OrtSession = environment.createSession(modelBytes)
    private val inputName: String = session.inputNames.iterator().next()
    private val outputName: String = session.outputNames.iterator().next()
    private val seed: FloatArray = run {
        val base = ThreadLocalRandom.current().nextInt(seedCount) * SEQUENCE_LENGTH * FRAME_SIZE
        seeds.copyOfRange(base, base + SEQUENCE_LENGTH * FRAME_SIZE)
    }

    /**
     * Advance the model one frame. Returns the sampled 176-slot piano-roll
     * frame (melody 0-87, accompaniment 88-175).
     */
    fun nextFrame(melodyTopN: Int, temperature: Float = 0.9f): FloatArray {
        OnnxTensor.createTensor(
            environment, FloatBuffer.wrap(seed), longArrayOf(1, SEQUENCE_LENGTH.toLong(), FRAME_SIZE.toLong()),
        ).use { input ->
            session.run(mapOf(inputName to input)).use { output ->
                @Suppress("UNCHECKED_CAST")
                val logitsTensor = output.get(outputName).get() as OnnxTensor
                val logits = FloatArray(FRAME_SIZE)
                logitsTensor.floatBuffer[logits]
                return sampleFrame(logits, melodyTopN, temperature)
            }
        }
    }

    private fun sampleFrame(logits: FloatArray, melodyTopN: Int, temperature: Float): FloatArray {
        val frame = FloatArray(FRAME_SIZE)
        val probabilities = FloatArray(FRAME_SIZE)
        for (index in probabilities.indices) {
            val scaled = (logits[index] / maxOf(temperature, 1e-6f)).coerceIn(-40f, 40f)
            probabilities[index] = 1.0f / (1.0f + kotlin.math.exp(-scaled))
        }

        val melodyCount = melodyTopN.coerceAtLeast(0)
        if (melodyCount > 0) {
            val melody = probabilities.copyOfRange(MELODY_SLICE, MELODY_SLICE + PITCHES_PER_CHANNEL)
            val poolSize = minOf(melody.size, maxOf(6, melodyCount + 2))
            val pool = topIndices(melody, poolSize).filter { melody[it] > 0.01f }
            val count = minOf(melodyCount, pool.size)
            if (count > 0) {
                val chosen = weightedSampleWithoutReplacement(pool, melody, count)
                for (index in chosen) frame[index] = 1.0f
            }
        }

        val accompaniment = probabilities.copyOfRange(
            ACCOMPANIMENT_SLICE, ACCOMPANIMENT_SLICE + PITCHES_PER_CHANNEL,
        )
        val accompanimentPitches = sampleAccompaniment(accompaniment)
        for (pitch in accompanimentPitches) frame[ACCOMPANIMENT_SLICE + pitch] = 1.0f

        // Shift the seed by one frame and append the new frame.
        System.arraycopy(seed, FRAME_SIZE, seed, 0, (SEQUENCE_LENGTH - 1) * FRAME_SIZE)
        System.arraycopy(frame, 0, seed, (SEQUENCE_LENGTH - 1) * FRAME_SIZE, FRAME_SIZE)
        return frame
    }

    private fun sampleAccompaniment(probabilities: FloatArray): IntArray {
        val random = ThreadLocalRandom.current()
        val pool = topIndices(probabilities, 10).filter { probabilities[it] > 0.4f }
        val active = pool.filter { random.nextDouble() < probabilities[it].toDouble() }

        if (active.isNotEmpty()) return active.toIntArray()

        val fallbackCount = 2
        val previous = (0 until PITCHES_PER_CHANNEL)
            .filter { seed[(SEQUENCE_LENGTH - 1) * FRAME_SIZE + ACCOMPANIMENT_SLICE + it] > 0f }
            .take(fallbackCount)
        if (previous.isNotEmpty()) return previous.toIntArray()
        return topIndices(probabilities, fallbackCount).toIntArray()
    }

    private fun topIndices(values: FloatArray, count: Int): List<Int> =
        values.indices.sortedByDescending { values[it] }.take(count)

    private fun weightedSampleWithoutReplacement(
        pool: List<Int>,
        weights: FloatArray,
        count: Int,
    ): List<Int> {
        val random = ThreadLocalRandom.current()
        val remaining = pool.toMutableList()
        val chosen = mutableListOf<Int>()
        var iterations = 0
        while (iterations < count && remaining.isNotEmpty()) {
            var total = 0.0
            for (index in remaining) total += weights[index].toDouble()
            if (total <= 0.0) break
            var threshold = random.nextDouble() * total
            var selected = remaining.lastIndex
            for ((position, index) in remaining.withIndex()) {
                threshold -= weights[index].toDouble()
                if (threshold <= 0.0) {
                    selected = position
                    break
                }
            }
            chosen.add(remaining.removeAt(selected))
            iterations += 1
        }
        return chosen
    }

    override fun close() {
        session.close()
    }
}
