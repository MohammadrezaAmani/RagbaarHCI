#include "ragbaar/audio/AudioEngine.h"

#include "ragbaar/audio/SoundFontPiano.h"
#include "ragbaar/audio/Synthesizer.h"

#include <algorithm>
#include <memory>
#include <utility>

namespace ragbaar::audio
{

AudioEngine::AudioEngine(juce::File pianoSoundfont, juce::File generalMidiSoundfont)
{
    if (pianoSoundfont.getFullPathName().isNotEmpty())
        instruments_.addInstrument(std::make_unique<SoundFontPiano>(pianoSoundfont));
    if (generalMidiSoundfont.getFullPathName().isNotEmpty())
        instruments_.addInstrument(std::make_unique<SoundFontPiano>(
            generalMidiSoundfont, "TimGM General MIDI"));

    instruments_.addInstrument(std::make_unique<Synthesizer>("Soft Sine", 0.0f));
    instruments_.addInstrument(std::make_unique<Synthesizer>("Warm Sine", 0.18f));
}

AudioEngine::~AudioEngine()
{
    shutdown();
}

juce::String AudioEngine::initialise()
{
    if (initialised_)
        return {};

    const auto error = deviceManager_.initialise(0, 2, nullptr, true);
    if (error.isNotEmpty())
        return error;

    deviceManager_.addAudioCallback(this);
    initialised_ = true;
    return {};
}

void AudioEngine::shutdown()
{
    if (!initialised_)
        return;

    deviceManager_.removeAudioCallback(this);
    deviceManager_.closeAudioDevice();
    initialised_ = false;
}

bool AudioEngine::isInitialised() const noexcept
{
    return initialised_;
}

bool AudioEngine::noteOn(int note, float velocity) noexcept
{
    return noteOn(currentChannel_.load(std::memory_order_relaxed), note, velocity);
}

bool AudioEngine::noteOn(int channel, int note, float velocity) noexcept
{
    AudioCommand command;
    command.type = velocity <= 0.0f ? CommandType::noteOff : CommandType::noteOn;
    command.channel = static_cast<std::uint8_t>(juce::jlimit(1, 16, channel));
    command.note = static_cast<std::uint8_t>(juce::jlimit(0, 127, note));
    command.velocity = juce::jlimit(0.0f, 1.0f, velocity);
    return enqueue(command);
}

bool AudioEngine::noteOff(int note) noexcept
{
    return noteOff(currentChannel_.load(std::memory_order_relaxed), note);
}

bool AudioEngine::noteOff(int channel, int note) noexcept
{
    AudioCommand command;
    command.type = CommandType::noteOff;
    command.channel = static_cast<std::uint8_t>(juce::jlimit(1, 16, channel));
    command.note = static_cast<std::uint8_t>(juce::jlimit(0, 127, note));
    return enqueue(command);
}

bool AudioEngine::pitchBend(int channel, int value) noexcept
{
    AudioCommand command;
    command.type = CommandType::pitchBend;
    command.channel = static_cast<std::uint8_t>(juce::jlimit(1, 16, channel));
    command.pitchWheel = static_cast<std::uint16_t>(juce::jlimit(0, 16383, value));
    return enqueue(command);
}

bool AudioEngine::allNotesOff(int channel) noexcept
{
    AudioCommand command;
    command.type = CommandType::allNotesOff;
    command.channel = static_cast<std::uint8_t>(juce::jlimit(0, 16, channel));
    return enqueue(command);
}

bool AudioEngine::selectInstrument(int index) noexcept
{
    return selectInstrumentForChannel(0, index);
}

bool AudioEngine::selectInstrumentForChannel(int channel, int index) noexcept
{
    if (channel < 0 || channel > 16)
        return false;

    AudioCommand command;
    command.type = CommandType::selectInstrument;
    command.channel = static_cast<std::uint8_t>(channel);
    command.instrumentIndex = index;
    return enqueue(command);
}

bool AudioEngine::selectSoundFontPreset(int preset) noexcept
{
    if (preset < 0 || preset > 127)
        return false;

    AudioCommand command;
    command.type = CommandType::selectSoundFontPreset;
    command.channel = 0;
    command.instrumentIndex = preset;
    return enqueue(command);
}

bool AudioEngine::selectSoundFontPresetForChannel(int channel, int preset) noexcept
{
    if (channel < 1 || channel > 16 || preset < 0 || preset > 127)
        return false;

    AudioCommand command;
    command.type = CommandType::selectSoundFontPreset;
    command.channel = static_cast<std::uint8_t>(channel);
    command.instrumentIndex = preset;
    return enqueue(command);
}

void AudioEngine::setMasterVolume(float volume) noexcept
{
    masterVolume_.store(juce::jlimit(0.0f, 1.0f, volume), std::memory_order_relaxed);
}

void AudioEngine::setReverbMix(float wetMix) noexcept
{
    const auto mix = juce::jlimit(0.0f, 0.25f, wetMix);
    reverbMix_.store(mix, std::memory_order_relaxed);
}

bool AudioEngine::addInstrument(std::unique_ptr<Instrument> instrument)
{
    if (initialised_ || instrument == nullptr)
        return false;
    return instruments_.addInstrument(std::move(instrument)) >= 0;
}

void AudioEngine::setCurrentChannel(int channel) noexcept
{
    currentChannel_.store(juce::jlimit(1, 16, channel), std::memory_order_relaxed);
}

int AudioEngine::getCurrentChannel() const noexcept
{
    return currentChannel_.load(std::memory_order_relaxed);
}

int AudioEngine::getInstrumentCount() const noexcept
{
    return instruments_.getInstrumentCount();
}

juce::String AudioEngine::getInstrumentName(int index) const
{
    return instruments_.getInstrumentName(index);
}

std::uint64_t AudioEngine::getDroppedCommandCount() const noexcept
{
    return droppedCommands_.load(std::memory_order_relaxed);
}

juce::AudioDeviceManager& AudioEngine::getDeviceManager() noexcept
{
    return deviceManager_;
}

void AudioEngine::audioDeviceAboutToStart(juce::AudioIODevice* device)
{
    maximumBlockSize_ = juce::jmax(1, device->getCurrentBufferSizeSamples());
    renderBuffer_.setSize(2, maximumBlockSize_, false, true, true);
    sampleRate_ = device->getCurrentSampleRate();
    instruments_.prepare(sampleRate_, maximumBlockSize_);

    reverb_.setSampleRate(sampleRate_);
    reverb_.reset();

    const juce::dsp::ProcessSpec spec {
        sampleRate_,
        static_cast<juce::uint32>(juce::jmax(1, maximumBlockSize_)),
        2
    };
    for (auto& filter : highPassFilters_)
    {
        filter.prepare(spec);
        filter.coefficients =
            juce::dsp::IIR::Coefficients<float>::makeHighPass(sampleRate_, 25.0f);
        filter.reset();
    }

    limiter_.prepare(spec);
    limiter_.setThreshold(-1.0f);
    limiter_.setRelease(60.0f);
    limiter_.reset();

    juce::Reverb::Parameters reverbParameters;
    reverbParameters.roomSize = 0.38f;
    reverbParameters.damping = 0.58f;
    reverbParameters.wetLevel = reverbMix_.load(std::memory_order_relaxed);
    reverbParameters.dryLevel = 1.0f - reverbParameters.wetLevel;
    reverbParameters.width = 1.0f;
    reverbParameters.freezeMode = 0.0f;
    reverb_.setParameters(reverbParameters);
}

void AudioEngine::audioDeviceIOCallbackWithContext(
    const float* const* inputChannelData,
    int numInputChannels,
    float* const* outputChannelData,
    int numOutputChannels,
    int numSamples,
    const juce::AudioIODeviceCallbackContext& context)
{
    juce::ignoreUnused(inputChannelData, numInputChannels, context);

    if (outputChannelData == nullptr || numSamples <= 0)
        return;

    for (int channel = 0; channel < numOutputChannels; ++channel)
        if (outputChannelData[channel] != nullptr)
            juce::FloatVectorOperations::clear(outputChannelData[channel], numSamples);

    if (maximumBlockSize_ <= 0 || renderBuffer_.getNumSamples() == 0)
        return;

    for (int offset = 0; offset < numSamples;)
    {
        const auto blockSize = juce::jmin(maximumBlockSize_, numSamples - offset);
        renderBuffer_.clear(0, blockSize);

        AudioCommand command;
        for (int processed = 0; processed < 256 && commands_.tryPop(command); ++processed)
            instruments_.processCommand(command);

        instruments_.render(renderBuffer_, blockSize);
        const auto reverbMix = reverbMix_.load(std::memory_order_relaxed);
        juce::Reverb::Parameters reverbParameters;
        reverbParameters.roomSize = 0.38f;
        reverbParameters.damping = 0.58f;
        reverbParameters.wetLevel = reverbMix;
        reverbParameters.dryLevel = 1.0f - reverbMix;
        reverbParameters.width = 1.0f;
        reverbParameters.freezeMode = 0.0f;
        reverb_.setParameters(reverbParameters);

        if (renderBuffer_.getNumChannels() >= 2)
        {
            for (int channel = 0; channel < 2; ++channel)
            {
                auto* samples = renderBuffer_.getWritePointer(channel);
                for (int sample = 0; sample < blockSize; ++sample)
                    samples[sample] = highPassFilters_[channel].processSample(samples[sample]);
            }

            reverb_.processStereo(
                renderBuffer_.getWritePointer(0),
                renderBuffer_.getWritePointer(1),
                blockSize);
        }

        juce::dsp::AudioBlock<float> renderBlock(renderBuffer_);
        auto renderSubBlock = renderBlock.getSubBlock(0, blockSize);
        const juce::dsp::ProcessContextReplacing<float> limiterContext(renderSubBlock);
        limiter_.process(limiterContext);

        const auto masterVolume = masterVolume_.load(std::memory_order_relaxed);

        if (numOutputChannels == 1 && outputChannelData[0] != nullptr)
        {
            auto* monoOutput = outputChannelData[0] + offset;
            const auto* left = renderBuffer_.getReadPointer(0);
            const auto* right = renderBuffer_.getReadPointer(1);
            for (int sample = 0; sample < blockSize; ++sample)
                monoOutput[sample] = 0.5f * (left[sample] + right[sample]);
        }
        else
        {
            for (int channel = 0; channel < juce::jmin(2, numOutputChannels); ++channel)
                if (outputChannelData[channel] != nullptr)
                    juce::FloatVectorOperations::copy(
                        outputChannelData[channel] + offset,
                        renderBuffer_.getReadPointer(channel),
                        blockSize);
        }

        for (int channel = 0; channel < juce::jmin(2, numOutputChannels); ++channel)
            if (outputChannelData[channel] != nullptr)
                juce::FloatVectorOperations::multiply(
                    outputChannelData[channel] + offset,
                    masterVolume,
                    blockSize);

        offset += blockSize;
    }
}

void AudioEngine::audioDeviceStopped()
{
    maximumBlockSize_ = 0;
}

bool AudioEngine::enqueue(const AudioCommand& command) noexcept
{
    if (commands_.tryPush(command))
        return true;

    droppedCommands_.fetch_add(1, std::memory_order_relaxed);
    return false;
}

} // namespace ragbaar::audio
