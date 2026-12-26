#include "ragbaar/audio/AudioEngine.h"

#include <exception>
#include <memory>
#include <string>

#if defined(_WIN32)
#define RAGBAAR_AUDIO_API __declspec(dllexport)
#else
#define RAGBAAR_AUDIO_API
#endif

namespace
{
thread_local std::string lastError;
}

extern "C"
{
RAGBAAR_AUDIO_API void* ragbaar_audio_create(const char* soundfontPath) noexcept
{
    try
    {
        if (soundfontPath == nullptr || soundfontPath[0] == '\0')
        {
            lastError = "A piano SoundFont path is required";
            return nullptr;
        }

        auto file = juce::File(juce::String::fromUTF8(soundfontPath));
        if (!file.existsAsFile())
        {
            lastError = "The piano SoundFont file does not exist: " + file.getFullPathName().toStdString();
            return nullptr;
        }

        auto engine = std::make_unique<ragbaar::audio::AudioEngine>(file);
        const auto error = engine->initialise();
        if (error.isNotEmpty())
        {
            lastError = error.toStdString();
            return nullptr;
        }

        lastError.clear();
        return engine.release();
    }
    catch (const std::exception& error)
    {
        lastError = error.what();
    }
    catch (...)
    {
        lastError = "Unknown error while creating the audio engine";
    }

    return nullptr;
}

RAGBAAR_AUDIO_API void ragbaar_audio_destroy(void* handle) noexcept
{
    delete static_cast<ragbaar::audio::AudioEngine*>(handle);
}

RAGBAAR_AUDIO_API const char* ragbaar_audio_last_error() noexcept
{
    return lastError.c_str();
}

RAGBAAR_AUDIO_API int ragbaar_audio_note_on(
    void* handle, int channel, int note, float velocity) noexcept
{
    if (handle == nullptr)
        return 0;

    return static_cast<ragbaar::audio::AudioEngine*>(handle)->noteOn(channel, note, velocity) ? 1 : 0;
}

RAGBAAR_AUDIO_API int ragbaar_audio_note_off(void* handle, int channel, int note) noexcept
{
    if (handle == nullptr)
        return 0;

    return static_cast<ragbaar::audio::AudioEngine*>(handle)->noteOff(channel, note) ? 1 : 0;
}

RAGBAAR_AUDIO_API int ragbaar_audio_all_notes_off(void* handle) noexcept
{
    if (handle == nullptr)
        return 0;

    return static_cast<ragbaar::audio::AudioEngine*>(handle)->allNotesOff(0) ? 1 : 0;
}

RAGBAAR_AUDIO_API int ragbaar_audio_select_instrument(void* handle, int index) noexcept
{
    if (handle == nullptr)
        return 0;

    return static_cast<ragbaar::audio::AudioEngine*>(handle)->selectInstrument(index) ? 1 : 0;
}
}
