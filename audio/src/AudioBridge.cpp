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
RAGBAAR_AUDIO_API void* ragbaar_audio_create(
    const char* pianoSoundfontPath, const char* generalMidiSoundfontPath) noexcept
{
    try
    {
        if (pianoSoundfontPath == nullptr || pianoSoundfontPath[0] == '\0'
            || generalMidiSoundfontPath == nullptr || generalMidiSoundfontPath[0] == '\0')
        {
            lastError = "Both piano and General MIDI SoundFont paths are required";
            return nullptr;
        }

        auto pianoFile = juce::File(juce::String::fromUTF8(pianoSoundfontPath));
        auto generalMidiFile = juce::File(juce::String::fromUTF8(generalMidiSoundfontPath));
        if (!pianoFile.existsAsFile() || !generalMidiFile.existsAsFile())
        {
            lastError = "A required SoundFont file does not exist";
            return nullptr;
        }

        auto engine = std::make_unique<ragbaar::audio::AudioEngine>(pianoFile, generalMidiFile);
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

RAGBAAR_AUDIO_API int ragbaar_audio_select_instrument_for_channel(
    void* handle, int channel, int index) noexcept
{
    if (handle == nullptr)
        return 0;

    return static_cast<ragbaar::audio::AudioEngine*>(handle)
        ->selectInstrumentForChannel(channel, index) ? 1 : 0;
}

RAGBAAR_AUDIO_API int ragbaar_audio_select_soundfont_preset(void* handle, int preset) noexcept
{
    if (handle == nullptr)
        return 0;

    return static_cast<ragbaar::audio::AudioEngine*>(handle)->selectSoundFontPreset(preset) ? 1 : 0;
}

RAGBAAR_AUDIO_API int ragbaar_audio_select_soundfont_preset_for_channel(
    void* handle, int channel, int preset) noexcept
{
    if (handle == nullptr)
        return 0;

    return static_cast<ragbaar::audio::AudioEngine*>(handle)
        ->selectSoundFontPresetForChannel(channel, preset) ? 1 : 0;
}

RAGBAAR_AUDIO_API int ragbaar_audio_set_master_volume(void* handle, float volume) noexcept
{
    if (handle == nullptr)
        return 0;

    static_cast<ragbaar::audio::AudioEngine*>(handle)->setMasterVolume(volume);
    return 1;
}

RAGBAAR_AUDIO_API int ragbaar_audio_set_reverb_mix(void* handle, float wetMix) noexcept
{
    if (handle == nullptr)
        return 0;

    static_cast<ragbaar::audio::AudioEngine*>(handle)->setReverbMix(wetMix);
    return 1;
}
}
