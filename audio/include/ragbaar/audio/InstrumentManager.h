#pragma once

#include "AudioCommand.h"
#include "Instrument.h"

#include <array>
#include <memory>
#include <vector>

namespace ragbaar::audio
{

class InstrumentManager
{
public:
    int addInstrument(std::unique_ptr<Instrument> instrument);
    int getInstrumentCount() const noexcept;
    juce::String getInstrumentName(int index) const;

    void prepare(double sampleRate, int maximumBlockSize);
    void processCommand(const AudioCommand& command) noexcept;
    void render(juce::AudioBuffer<float>& output, int numSamples) noexcept;

private:
    std::vector<std::unique_ptr<Instrument>> instruments_;
    std::array<int, 16> channelInstrumentIndexes_ {};
};

} // namespace ragbaar::audio
