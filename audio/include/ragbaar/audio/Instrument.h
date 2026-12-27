#pragma once

#include "AudioCommand.h"

#include <juce_audio_basics/juce_audio_basics.h>

namespace ragbaar::audio
{

class Instrument
{
public:
    virtual ~Instrument() = default;

    virtual juce::String getName() const = 0;
    virtual void prepare(double sampleRate, int maximumBlockSize) = 0;
    virtual void handleCommand(const AudioCommand& command) noexcept = 0;
    virtual void render(juce::AudioBuffer<float>& output, int numSamples) noexcept = 0;
    virtual bool hasActiveVoices() const noexcept = 0;
    virtual void allNotesOff(int channel) noexcept = 0;
    virtual void reset() noexcept = 0;
};

} // namespace ragbaar::audio
