#include "ragbaar/audio/AudioEngine.h"

#include <cstring>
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

struct MidiOutputHandle
{
    std::unique_ptr<juce::MidiOutput> output;
};

bool copyUtf8(const juce::String& value, char* destination, int capacity)
{
    if (destination == nullptr || capacity <= 0)
        return false;

    const auto encoded = value.toStdString();
    if (encoded.size() + 1 > static_cast<std::size_t>(capacity))
    {
        destination[0] = '\0';
        return false;
    }

    std::memcpy(destination, encoded.data(), encoded.size());
    destination[encoded.size()] = '\0';
    return true;
}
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

RAGBAAR_AUDIO_API int ragbaar_midi_output_device_count() noexcept
{
    try
    {
        return juce::MidiOutput::getAvailableDevices().size();
    }
    catch (...)
    {
        return 0;
    }
}

RAGBAAR_AUDIO_API int ragbaar_midi_output_device_info(
    int index,
    char* identifier,
    int identifierCapacity,
    char* name,
    int nameCapacity) noexcept
{
    try
    {
        const auto devices = juce::MidiOutput::getAvailableDevices();
        if (index < 0 || index >= devices.size())
            return 0;

        const auto& device = devices.getReference(index);
        return copyUtf8(device.identifier, identifier, identifierCapacity)
            && copyUtf8(device.name, name, nameCapacity) ? 1 : 0;
    }
    catch (...)
    {
        return 0;
    }
}

RAGBAAR_AUDIO_API void* ragbaar_midi_output_open(const char* identifier) noexcept
{
    if (identifier == nullptr || identifier[0] == '\\0')
        return nullptr;

    try
    {
        auto output = juce::MidiOutput::openDevice(juce::String::fromUTF8(identifier));
        if (output == nullptr)
            return nullptr;

        return new MidiOutputHandle { std::move(output) };
    }
    catch (...)
    {
        return nullptr;
    }
}

RAGBAAR_AUDIO_API void ragbaar_midi_output_close(void* handle) noexcept
{
    delete static_cast<MidiOutputHandle*>(handle);
}

RAGBAAR_AUDIO_API int ragbaar_midi_output_note_on(
    void* handle, int channel, int note, float velocity) noexcept
{
    if (handle == nullptr || channel < 1 || channel > 16 || note < 0 || note > 127)
        return 0;

    auto* midi = static_cast<MidiOutputHandle*>(handle);
    midi->output->sendMessageNow(juce::MidiMessage::noteOn(
        channel, note, juce::jlimit(0.0f, 1.0f, velocity)));
    return 1;
}

RAGBAAR_AUDIO_API int ragbaar_midi_output_note_off(
    void* handle, int channel, int note) noexcept
{
    if (handle == nullptr || channel < 1 || channel > 16 || note < 0 || note > 127)
        return 0;

    auto* midi = static_cast<MidiOutputHandle*>(handle);
    midi->output->sendMessageNow(juce::MidiMessage::noteOff(channel, note));
    return 1;
}

RAGBAAR_AUDIO_API int ragbaar_midi_output_program_change(
    void* handle, int channel, int program) noexcept
{
    if (handle == nullptr || channel < 1 || channel > 16 || program < 0 || program > 127)
        return 0;

    auto* midi = static_cast<MidiOutputHandle*>(handle);
    midi->output->sendMessageNow(juce::MidiMessage::programChange(channel, program));
    return 1;
}

RAGBAAR_AUDIO_API int ragbaar_midi_output_all_notes_off(void* handle) noexcept
{
    if (handle == nullptr)
        return 0;

    auto* midi = static_cast<MidiOutputHandle*>(handle);
    for (int channel = 1; channel <= 16; ++channel)
        midi->output->sendMessageNow(juce::MidiMessage::allNotesOff(channel));
    return 1;
}

RAGBAAR_AUDIO_API int ragbaar_midi_output_set_volume(void* handle, float volume) noexcept
{
    if (handle == nullptr)
        return 0;

    auto* midi = static_cast<MidiOutputHandle*>(handle);
    const auto value = juce::roundToInt(juce::jlimit(0.0f, 1.0f, volume) * 127.0f);
    for (int channel = 1; channel <= 16; ++channel)
        midi->output->sendMessageNow(juce::MidiMessage::controllerEvent(channel, 7, value));
    return 1;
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
