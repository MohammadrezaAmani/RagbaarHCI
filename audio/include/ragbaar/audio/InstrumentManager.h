#pragma once

#include "AudioCommand.h"
#include "Instrument.h"
#include "InstrumentPreset.h"

#include <juce_dsp/juce_dsp.h>

#include <array>
#include <memory>
#include <vector>

namespace ragbaar::audio
{

class InstrumentManager
{
public:
    InstrumentManager();
    ~InstrumentManager();

    InstrumentManager(const InstrumentManager&) = delete;
    InstrumentManager& operator=(const InstrumentManager&) = delete;

    int addInstrument(std::unique_ptr<Instrument> instrument,
                      InstrumentPreset preset = {});
    int getInstrumentCount() const noexcept;
    juce::String getInstrumentName(int index) const;

    void prepare(double sampleRate, int maximumBlockSize);
    void processCommand(const AudioCommand& command) noexcept;
    void render(juce::AudioBuffer<float>& output, int numSamples) noexcept;
    void render(juce::AudioBuffer<float>& output,
                juce::AudioBuffer<float>& reverbSend,
                int numSamples) noexcept;

private:
    struct ProcessingState;
    void renderInternal(juce::AudioBuffer<float>& output,
                        juce::AudioBuffer<float>* reverbSend,
                        int numSamples) noexcept;

    std::vector<std::unique_ptr<Instrument>> instruments_;
    std::vector<std::unique_ptr<ProcessingState>> processingStates_;
    std::array<int, 16> channelInstrumentIndexes_ {};
};

} // namespace ragbaar::audio
