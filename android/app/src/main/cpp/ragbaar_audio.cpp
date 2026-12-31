// RagbaarHCI Android native audio engine.
//
// Renders the same bundled SoundFonts as the desktop JUCE build through
// TinySoundFont and streams them with AAudio. The Kotlin side pushes note
// commands into a lock-free MPSC queue (reused from the desktop engine); the
// audio callback is the queue's sole consumer, so no locks are taken on the
// audio path.

#include <android/asset_manager.h>
#include <android/asset_manager_jni.h>
#include <android/log.h>
#include <aaudio/AAudio.h>

#include <atomic>
#include <cmath>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "tsf.h"
#include "ragbaar/CommandQueue.h"

#define LOG_TAG "ragbaar_audio"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

namespace
{

constexpr int kChannelCount = 2;
constexpr int kMaxVoices = 96;
constexpr int kCommandCapacity = 1024;

enum class CommandType : int32_t
{
    NoteOn = 1,
    NoteOff = 2,
    AllNotesOff = 3,
    SetPreset = 4,
    MasterVolume = 5,
};

struct Command
{
    CommandType type;
    int32_t channel;
    int32_t note;
    float value;
};
static_assert(std::is_trivially_copyable_v<Command>);

// Which SoundFont bank serves a channel, and with which GM preset.
struct ChannelAssignment
{
    int bank = 0;    // 0 = FreePats upright piano, 1 = TimGM6mb general MIDI
    int preset = 0;  // preset index inside that bank
};

class Engine
{
public:
    bool load(const std::string& pianoPath, const std::string& gmPath)
    {
        piano_ = tsf_load_filename(pianoPath.c_str());
        if (piano_ == nullptr)
        {
            LOGE("Could not load piano SoundFont: %s", pianoPath.c_str());
            return false;
        }
        gm_ = tsf_load_filename(gmPath.c_str());
        if (gm_ == nullptr)
        {
            LOGE("Could not load GM SoundFont: %s", gmPath.c_str());
            return false;
        }
        tsf_set_max_voices(piano_, kMaxVoices);
        tsf_set_max_voices(gm_, kMaxVoices);
        return true;
    }

    void configureOutput(int sampleRate)
    {
        tsf_set_output(piano_, TSF_STEREO_INTERLEAVED, sampleRate, 0.0f);
        tsf_set_output(gm_, TSF_STEREO_INTERLEAVED, sampleRate, 0.0f);
    }

    bool startStream()
    {
        // Try the low-latency path first, then progressively relax constraints:
        // some devices reject LOW_LATENCY + float + fixed rate combinations.
        const aaudio_performance_mode_t modes[] = {
            AAUDIO_PERFORMANCE_MODE_LOW_LATENCY,
            AAUDIO_PERFORMANCE_MODE_NONE,
        };
        for (auto mode : modes)
        {
            if (tryOpenStream(mode))
                return true;
        }
        return false;
    }

    bool tryOpenStream(aaudio_performance_mode_t performanceMode)
    {
        AAudioStreamBuilder* builder = nullptr;
        if (AAudio_createStreamBuilder(&builder) != AAUDIO_OK)
            return false;

        AAudioStreamBuilder_setChannelCount(builder, kChannelCount);
        AAudioStreamBuilder_setFormat(builder, AAUDIO_FORMAT_PCM_FLOAT);
        AAudioStreamBuilder_setDataCallback(builder, &Engine::dataCallback, this);
        if (performanceMode != AAUDIO_PERFORMANCE_MODE_NONE)
            AAudioStreamBuilder_setPerformanceMode(builder, performanceMode);

        AAudioStream* stream = nullptr;
        const auto openResult = AAudioStreamBuilder_openStream(builder, &stream);
        if (openResult != AAUDIO_OK)
        {
            LOGE("AAudio open failed (mode=%d): %d",
                 static_cast<int>(performanceMode), static_cast<int>(openResult));
            AAudioStreamBuilder_delete(builder);
            return false;
        }
        AAudioStreamBuilder_delete(builder);

        if (AAudioStream_requestStart(stream) != AAUDIO_OK)
        {
            LOGE("AAudio stream start failed");
            AAudioStream_close(stream);
            return false;
        }

        stream_.store(stream, std::memory_order_release);
        configureOutput(AAudioStream_getSampleRate(stream));
        LOGI("AAudio stream started (%d Hz, mode=%d)",
             AAudioStream_getSampleRate(stream), static_cast<int>(performanceMode));
        return true;
    }

    void stopStream()
    {
        AAudioStream* stream = stream_.load(std::memory_order_acquire);
        if (stream != nullptr)
        {
            AAudioStream_requestStop(stream);
            AAudioStream_close(stream);
            stream_.store(nullptr, std::memory_order_release);
        }
    }

    bool pushNoteOn(int channel, int note, float velocity) noexcept
    {
        return commands_.tryPush({CommandType::NoteOn, channel, note, velocity});
    }

    bool pushNoteOff(int channel, int note) noexcept
    {
        return commands_.tryPush({CommandType::NoteOff, channel, note, 0.0f});
    }

    bool pushAllNotesOff() noexcept
    {
        return commands_.tryPush({CommandType::AllNotesOff, 0, 0, 0.0f});
    }

    bool pushPreset(int channel, int bank, int preset) noexcept
    {
        return commands_.tryPush({CommandType::SetPreset, channel, bank, static_cast<float>(preset)});
    }

    bool pushVolume(float volume) noexcept
    {
        return commands_.tryPush({CommandType::MasterVolume, 0, 0, volume});
    }

    void setInitialVolume(float volume) noexcept
    {
        masterVolume_.store(volume, std::memory_order_relaxed);
    }

private:
    static aaudio_data_callback_result_t dataCallback(
        AAudioStream* /*stream*/, void* userData, void* audioData, int32_t numFrames)
    {
        auto* engine = static_cast<Engine*>(userData);
        engine->render(static_cast<float*>(audioData), numFrames);
        return AAUDIO_CALLBACK_RESULT_CONTINUE;
    }

    tsf* bankFor(int bank) noexcept { return bank == 0 ? piano_ : gm_; }

    void drainCommands() noexcept
    {
        Command command {};
        while (commands_.tryPop(command))
        {
            switch (command.type)
            {
            case CommandType::NoteOn:
            {
                const auto& assignment = assignmentFor(command.channel);
                if (tsf* bank = bankFor(assignment.bank))
                    tsf_channel_note_on(bank, command.channel, command.note, command.value);
                break;
            }
            case CommandType::NoteOff:
            {
                const auto& assignment = assignmentFor(command.channel);
                if (tsf* bank = bankFor(assignment.bank))
                    tsf_channel_note_off(bank, command.channel, command.note);
                break;
            }
            case CommandType::AllNotesOff:
                for (int channel = 0; channel < 16; ++channel)
                {
                    if (piano_ != nullptr)
                        tsf_channel_note_off_all(piano_, channel);
                    if (gm_ != nullptr)
                        tsf_channel_note_off_all(gm_, channel);
                }
                break;
            case CommandType::SetPreset:
            {
                auto& assignment = assignmentFor(command.channel);
                assignment.bank = command.note;
                assignment.preset = static_cast<int>(command.value);
                if (tsf* bank = bankFor(assignment.bank))
                    tsf_channel_set_presetindex(bank, command.channel, assignment.preset);
                break;
            }
            case CommandType::MasterVolume:
                masterVolume_.store(command.value, std::memory_order_relaxed);
                break;
            }
        }
    }

    ChannelAssignment& assignmentFor(int channel) noexcept
    {
        const auto position = assignments_.find(channel);
        if (position != assignments_.end())
            return position->second;
        // Channels are pre-registered from Kotlin; keep a safe fallback anyway.
        const auto inserted = assignments_.emplace(
            channel, ChannelAssignment {0, 0});
        return inserted.first->second;
    }

    void render(float* output, int32_t frames) noexcept
    {
        drainCommands();

        const auto channels = kChannelCount;
        const auto samples = frames * channels;
        for (int32_t index = 0; index < samples; ++index)
            output[index] = 0.0f;

        if (piano_ != nullptr)
            tsf_render_float(piano_, output, frames, 1);
        if (gm_ != nullptr)
            tsf_render_float(gm_, output, frames, 1);

        const float gain = masterVolume_.load(std::memory_order_relaxed);
        for (int32_t index = 0; index < samples; ++index)
        {
            float sample = output[index] * gain;
            if (sample > 1.0f) sample = 1.0f;
            else if (sample < -1.0f) sample = -1.0f;
            output[index] = sample;
        }
    }

    tsf* piano_ = nullptr;
    tsf* gm_ = nullptr;
    std::atomic<AAudioStream*> stream_ { nullptr };
    std::atomic<float> masterVolume_ { 1.0f };
    std::unordered_map<int, ChannelAssignment> assignments_;
    ragbaar::audio::CommandQueue<Command, kCommandCapacity> commands_;
};

Engine* engineFromHandle(jlong handle) noexcept
{
    return reinterpret_cast<Engine*>(handle);
}

std::string jstringToStdString(JNIEnv* env, jstring value)
{
    if (value == nullptr)
        return {};
    const auto* chars = env->GetStringUTFChars(value, nullptr);
    std::string result(chars != nullptr ? chars : "");
    if (chars != nullptr)
        env->ReleaseStringUTFChars(value, chars);
    return result;
}

} // namespace

extern "C"
{

JNIEXPORT jlong JNICALL
Java_org_ragbaar_hci_NativeAudio_nCreate(
    JNIEnv* env, jobject, jstring pianoPath, jstring gmPath)
{
    auto engine = std::make_unique<Engine>();
    if (!engine->load(
            jstringToStdString(env, pianoPath), jstringToStdString(env, gmPath)))
        return 0;
    if (!engine->startStream())
        return 0;
    return reinterpret_cast<jlong>(engine.release());
}

JNIEXPORT jboolean JNICALL
Java_org_ragbaar_hci_NativeAudio_nNoteOn(
    JNIEnv*, jobject, jlong handle, jint channel, jint note, jfloat velocity)
{
    auto* engine = engineFromHandle(handle);
    return engine != nullptr && engine->pushNoteOn(channel, note, velocity)
        ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jboolean JNICALL
Java_org_ragbaar_hci_NativeAudio_nNoteOff(
    JNIEnv*, jobject, jlong handle, jint channel, jint note)
{
    auto* engine = engineFromHandle(handle);
    return engine != nullptr && engine->pushNoteOff(channel, note)
        ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT void JNICALL
Java_org_ragbaar_hci_NativeAudio_nAllNotesOff(JNIEnv*, jobject, jlong handle)
{
    if (auto* engine = engineFromHandle(handle))
        engine->pushAllNotesOff();
}

JNIEXPORT jboolean JNICALL
Java_org_ragbaar_hci_NativeAudio_nSetChannelPreset(
    JNIEnv*, jobject, jlong handle, jint channel, jint bank, jint preset)
{
    auto* engine = engineFromHandle(handle);
    return engine != nullptr && engine->pushPreset(channel, bank, preset)
        ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT void JNICALL
Java_org_ragbaar_hci_NativeAudio_nSetMasterVolume(
    JNIEnv*, jobject, jlong handle, jfloat volume)
{
    if (auto* engine = engineFromHandle(handle))
        engine->pushVolume(volume);
}

JNIEXPORT void JNICALL
Java_org_ragbaar_hci_NativeAudio_nDestroy(JNIEnv*, jobject, jlong handle)
{
    auto* engine = engineFromHandle(handle);
    if (engine == nullptr)
        return;
    engine->stopStream();
    delete engine;
}

} // extern "C"
