#include "ragbaar/audio/SoundFontPiano.h"

#include "ragbaar/audio/AudioCommand.h"

#define TSF_IMPLEMENTATION
#include "tsf.h"

#include <stdexcept>
#include <utility>

namespace ragbaar::audio
{

namespace
{
constexpr int maximumVoices = 128;
constexpr float soundfontGainDb = 0.0f;

int toSoundFontChannel(std::uint8_t channel) noexcept
{
    return juce::jlimit(0, 15, static_cast<int>(channel) - 1);
}
}

SoundFontPiano::SoundFontPiano(const juce::File& soundfontFile, juce::String name, int preset)
    : soundfont_(tsf_load_filename(soundfontFile.getFullPathName().toRawUTF8()), &tsf_close),
      name_(std::move(name))
{
    if (!soundfont_)
        throw std::runtime_error("TinySoundFont could not load the SoundFont file");

    if (!tsf_set_max_voices(soundfont_.get(), maximumVoices))
        throw std::runtime_error("TinySoundFont could not preallocate SoundFont voices");

    for (int channel = 0; channel < 16; ++channel)
    {
        if (!tsf_channel_set_bank_preset(soundfont_.get(), channel, 0, preset))
            throw std::runtime_error("The SoundFont does not contain the requested preset");
        tsf_channel_set_volume(soundfont_.get(), channel, 1.0f);
    }
}

SoundFontPiano::SoundFontPiano(const SoundFontPiano& source, juce::String name,
                               int bank, int preset)
    : soundfont_(tsf_copy(source.soundfont_.get()), &tsf_close),
      name_(std::move(name))
{
    if (!soundfont_)
        throw std::runtime_error("TinySoundFont could not create a shared playback instance");

    if (!tsf_set_max_voices(soundfont_.get(), maximumVoices))
        throw std::runtime_error("TinySoundFont could not preallocate SoundFont voices");

    for (int channel = 0; channel < 16; ++channel)
    {
        if (!tsf_channel_set_bank_preset(soundfont_.get(), channel, bank, preset))
            throw std::runtime_error("The SoundFont does not contain the requested bank/program");
        tsf_channel_set_volume(soundfont_.get(), channel, 1.0f);
    }
}

SoundFontPiano::~SoundFontPiano() = default;

juce::String SoundFontPiano::getName() const
{
    return name_;
}

void SoundFontPiano::prepare(double sampleRate, int maximumBlockSize)
{
    sampleRate_ = sampleRate > 0.0 ? sampleRate : 44100.0;
    maximumBlockSize_ = juce::jmax(1, maximumBlockSize);
    renderScratch_.resize(static_cast<std::size_t>(maximumBlockSize_) * 2U);
    tsf_set_output(soundfont_.get(), TSF_STEREO_INTERLEAVED,
                   static_cast<int>(sampleRate_), soundfontGainDb);
}

void SoundFontPiano::handleCommand(const AudioCommand& command) noexcept
{
    const auto channel = toSoundFontChannel(command.channel);
    switch (command.type)
    {
        case CommandType::noteOn:
            if (command.velocity > 0.0f)
                tsf_channel_note_on(soundfont_.get(), channel, command.note, command.velocity);
            else
                tsf_channel_note_off(soundfont_.get(), channel, command.note);
            break;

        case CommandType::noteOff:
            tsf_channel_note_off(soundfont_.get(), channel, command.note);
            break;

        case CommandType::pitchBend:
            tsf_channel_set_pitchwheel(soundfont_.get(), channel, command.pitchWheel);
            break;

        case CommandType::allNotesOff:
            allNotesOff(command.channel);
            break;

        case CommandType::selectInstrument:
            break;

        case CommandType::selectSoundFontPreset:
            if (command.channel == 0)
            {
                for (int midiChannel = 0; midiChannel < 16; ++midiChannel)
                    tsf_channel_set_bank_preset(
                        soundfont_.get(), midiChannel, 0, command.instrumentIndex);
            }
            else
            {
                tsf_channel_set_bank_preset(
                    soundfont_.get(), channel, 0, command.instrumentIndex);
            }
            break;
    }
}

void SoundFontPiano::render(juce::AudioBuffer<float>& output, int numSamples) noexcept
{
    if (numSamples <= 0 || numSamples > maximumBlockSize_
        || output.getNumChannels() < 1 || renderScratch_.size() < static_cast<std::size_t>(numSamples) * 2U)
        return;

    tsf_render_float(soundfont_.get(), renderScratch_.data(), numSamples, 0);
    auto* left = output.getWritePointer(0);
    auto* right = output.getNumChannels() > 1 ? output.getWritePointer(1) : nullptr;
    for (int sample = 0; sample < numSamples; ++sample)
    {
        const auto leftSample = renderScratch_[static_cast<std::size_t>(sample) * 2U];
        const auto rightSample = renderScratch_[static_cast<std::size_t>(sample) * 2U + 1U];
        left[sample] += leftSample;
        if (right != nullptr)
            right[sample] += rightSample;
    }
}

bool SoundFontPiano::hasActiveVoices() const noexcept
{
    return soundfont_ != nullptr && tsf_active_voice_count(soundfont_.get()) > 0;
}

void SoundFontPiano::allNotesOff(int channel) noexcept
{
    if (channel <= 0)
    {
        for (int midiChannel = 0; midiChannel < 16; ++midiChannel)
            tsf_channel_note_off_all(soundfont_.get(), midiChannel);
        return;
    }

    tsf_channel_note_off_all(soundfont_.get(), juce::jlimit(0, 15, channel - 1));
}

void SoundFontPiano::reset() noexcept
{
    for (int channel = 0; channel < 16; ++channel)
        tsf_channel_sounds_off_all(soundfont_.get(), channel);
}

} // namespace ragbaar::audio
