#include "ragbaar/audio/InstrumentManager.h"

#include <algorithm>
#include <utility>

namespace ragbaar::audio
{

int InstrumentManager::addInstrument(std::unique_ptr<Instrument> instrument)
{
    if (instrument == nullptr)
        return -1;

    const auto index = static_cast<int>(instruments_.size());
    instruments_.push_back(std::move(instrument));
    return index;
}

int InstrumentManager::getInstrumentCount() const noexcept
{
    return static_cast<int>(instruments_.size());
}

juce::String InstrumentManager::getInstrumentName(int index) const
{
    if (index < 0 || index >= getInstrumentCount())
        return {};
    return instruments_[static_cast<std::size_t>(index)]->getName();
}

void InstrumentManager::prepare(double sampleRate, int maximumBlockSize)
{
    for (auto& instrument : instruments_)
        instrument->prepare(sampleRate, maximumBlockSize);
}

void InstrumentManager::processCommand(const AudioCommand& command) noexcept
{
    if (command.type == CommandType::selectInstrument)
    {
        const auto nextIndex = command.instrumentIndex;
        const auto channel = static_cast<int>(command.channel);
        if (nextIndex < 0 || nextIndex >= getInstrumentCount())
            return;
        if (channel == 0)
        {
            channelInstrumentIndexes_.fill(nextIndex);
            return;
        }
        if (channel <= static_cast<int>(channelInstrumentIndexes_.size()))
            channelInstrumentIndexes_[static_cast<std::size_t>(channel - 1)] = nextIndex;
        return;
    }

    if ((command.type == CommandType::allNotesOff
         || command.type == CommandType::selectSoundFontPreset)
        && command.channel == 0)
    {
        for (auto& instrument : instruments_)
            instrument->handleCommand(command);
        return;
    }

    const auto channel = static_cast<int>(command.channel);
    if (channel < 1 || channel > static_cast<int>(channelInstrumentIndexes_.size()))
        return;
    const auto index = channelInstrumentIndexes_[static_cast<std::size_t>(channel - 1)];
    if (index >= 0 && index < getInstrumentCount())
        instruments_[static_cast<std::size_t>(index)]->handleCommand(command);
}

void InstrumentManager::render(juce::AudioBuffer<float>& output, int numSamples) noexcept
{
    for (std::size_t index = 0; index < instruments_.size(); ++index)
    {
        if (std::find(channelInstrumentIndexes_.begin(), channelInstrumentIndexes_.end(),
                      static_cast<int>(index)) != channelInstrumentIndexes_.end())
            instruments_[index]->render(output, numSamples);
    }
}

} // namespace ragbaar::audio
