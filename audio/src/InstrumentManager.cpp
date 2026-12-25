#include "ragbaar/audio/InstrumentManager.h"

#include <utility>

namespace ragbaar::audio
{

int InstrumentManager::addInstrument(std::unique_ptr<Instrument> instrument)
{
    if (instrument == nullptr)
        return -1;

    const auto index = static_cast<int>(instruments_.size());
    instruments_.push_back(std::move(instrument));
    if (activeInstrumentIndex_ < 0)
        activeInstrumentIndex_ = index;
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
        if (nextIndex >= 0 && nextIndex < getInstrumentCount()
            && nextIndex != activeInstrumentIndex_)
        {
            if (activeInstrumentIndex_ >= 0)
                instruments_[static_cast<std::size_t>(activeInstrumentIndex_)]->reset();
            activeInstrumentIndex_ = nextIndex;
        }
        return;
    }

    if (activeInstrumentIndex_ >= 0)
        instruments_[static_cast<std::size_t>(activeInstrumentIndex_)]->handleCommand(command);
}

void InstrumentManager::render(juce::AudioBuffer<float>& output, int numSamples) noexcept
{
    if (activeInstrumentIndex_ >= 0)
        instruments_[static_cast<std::size_t>(activeInstrumentIndex_)]->render(output, numSamples);
}

} // namespace ragbaar::audio
