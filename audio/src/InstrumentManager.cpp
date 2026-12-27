#include "ragbaar/audio/InstrumentManager.h"

#include <cmath>
#include <limits>
#include <utility>

namespace ragbaar::audio
{

struct InstrumentManager::ProcessingState
{
    explicit ProcessingState(InstrumentPreset instrumentPreset)
        : preset(std::move(instrumentPreset))
    {
        if (preset.chorusMix > 0.0f)
            chorus = std::make_unique<juce::dsp::Chorus<float>>();
    }

    void prepare(double sampleRate, int maximumBlockSize)
    {
        const auto blockSize = static_cast<juce::uint32>(juce::jmax(1, maximumBlockSize));
        buffer.setSize(2, static_cast<int>(blockSize), false, true, true);
        maximumHeldNoteSamples = preset.maximumHeldNoteSeconds > 0.0f
                               ? static_cast<std::uint64_t>(sampleRate * preset.maximumHeldNoteSeconds)
                               : 0;

        const juce::dsp::ProcessSpec filterSpec {
            sampleRate, blockSize, 1
        };
        for (int channel = 0; channel < 2; ++channel)
        {
            highPassFilters[static_cast<std::size_t>(channel)].prepare(filterSpec);
            peakFilters[static_cast<std::size_t>(channel)].prepare(filterSpec);

            if (preset.highPassHz > 0.0f)
            {
                const auto frequency = juce::jlimit(
                    10.0f, static_cast<float>(sampleRate * 0.45), preset.highPassHz);
                highPassFilters[static_cast<std::size_t>(channel)].coefficients =
                    juce::dsp::IIR::Coefficients<float>::makeHighPass(sampleRate, frequency);
            }

            if (preset.peakFrequencyHz > 0.0f && std::abs(preset.peakGainDb) > 0.001f)
            {
                const auto frequency = juce::jlimit(
                    20.0f, static_cast<float>(sampleRate * 0.45), preset.peakFrequencyHz);
                peakFilters[static_cast<std::size_t>(channel)].coefficients =
                    juce::dsp::IIR::Coefficients<float>::makePeakFilter(
                        sampleRate, frequency, juce::jmax(0.1f, preset.peakQ),
                        juce::Decibels::decibelsToGain(preset.peakGainDb));
            }

            highPassFilters[static_cast<std::size_t>(channel)].reset();
            peakFilters[static_cast<std::size_t>(channel)].reset();
        }

        if (chorus != nullptr)
        {
            const juce::dsp::ProcessSpec stereoSpec {
                sampleRate, blockSize, 2
            };
            chorus->prepare(stereoSpec);
            chorus->setRate(juce::jlimit(0.05f, 5.0f, preset.chorusRateHz));
            chorus->setDepth(juce::jlimit(0.0f, 1.0f, preset.chorusDepth));
            chorus->setFeedback(0.0f);
            chorus->setMix(juce::jlimit(0.0f, 0.15f, preset.chorusMix));
            chorus->reset();
        }
    }

    InstrumentPreset preset;
    juce::AudioBuffer<float> buffer;
    std::array<juce::dsp::IIR::Filter<float>, 2> highPassFilters;
    std::array<juce::dsp::IIR::Filter<float>, 2> peakFilters;
    std::unique_ptr<juce::dsp::Chorus<float>> chorus;
    std::uint64_t maximumHeldNoteSamples = 0;
};

InstrumentManager::InstrumentManager() = default;
InstrumentManager::~InstrumentManager() = default;

int InstrumentManager::addInstrument(std::unique_ptr<Instrument> instrument,
                                     InstrumentPreset preset)
{
    if (instrument == nullptr)
        return -1;

    if (preset.name.isEmpty())
        preset.name = instrument->getName();

    const auto index = static_cast<int>(instruments_.size());
    instruments_.push_back(std::move(instrument));
    processingStates_.push_back(std::make_unique<ProcessingState>(std::move(preset)));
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
    return processingStates_[static_cast<std::size_t>(index)]->preset.name;
}

void InstrumentManager::prepare(double sampleRate, int maximumBlockSize)
{
    for (std::size_t index = 0; index < instruments_.size(); ++index)
    {
        instruments_[index]->prepare(sampleRate, maximumBlockSize);
        processingStates_[index]->prepare(sampleRate, maximumBlockSize);
    }
}

void InstrumentManager::processCommand(const AudioCommand& command) noexcept
{
    const auto clearHeldNotes = [this](int midiChannel)
    {
        for (auto& note : heldNotes_[static_cast<std::size_t>(midiChannel - 1)])
            note = {};
    };

    if (command.type == CommandType::selectInstrument)
    {
        const auto nextIndex = command.instrumentIndex;
        const auto channel = static_cast<int>(command.channel);
        if (nextIndex < 0 || nextIndex >= getInstrumentCount())
            return;

        const auto releaseChannel = [this, nextIndex, &clearHeldNotes](int midiChannel)
        {
            auto& currentIndex = channelInstrumentIndexes_[static_cast<std::size_t>(midiChannel - 1)];
            if (currentIndex >= 0 && currentIndex < getInstrumentCount()
                && currentIndex != nextIndex)
            {
                instruments_[static_cast<std::size_t>(currentIndex)]->allNotesOff(midiChannel);
                clearHeldNotes(midiChannel);
            }
            currentIndex = nextIndex;
        };

        if (channel == 0)
        {
            for (int midiChannel = 1; midiChannel <= 16; ++midiChannel)
                releaseChannel(midiChannel);
        }
        else if (channel <= static_cast<int>(channelInstrumentIndexes_.size()))
        {
            releaseChannel(channel);
        }
        return;
    }

    if ((command.type == CommandType::allNotesOff
         || command.type == CommandType::selectSoundFontPreset)
        && command.channel == 0)
    {
        for (auto& instrument : instruments_)
            instrument->handleCommand(command);
        if (command.type == CommandType::allNotesOff)
            for (int midiChannel = 1; midiChannel <= 16; ++midiChannel)
                clearHeldNotes(midiChannel);
        return;
    }

    const auto channel = static_cast<int>(command.channel);
    if (channel < 1 || channel > static_cast<int>(channelInstrumentIndexes_.size()))
        return;
    const auto channelIndex = static_cast<std::size_t>(channel - 1);
    const auto index = channelInstrumentIndexes_[channelIndex];
    if (index < 0 || index >= getInstrumentCount())
        return;

    instruments_[static_cast<std::size_t>(index)]->handleCommand(command);
    if (command.type == CommandType::allNotesOff)
    {
        clearHeldNotes(channel);
        return;
    }

    const auto isNoteOff = command.type == CommandType::noteOff
                        || (command.type == CommandType::noteOn && command.velocity <= 0.0f);
    if (command.type != CommandType::noteOn && !isNoteOff)
        return;

    auto& held = heldNotes_[channelIndex][command.note];
    if (isNoteOff)
    {
        if (held.noteOnCount > 0)
            --held.noteOnCount;
        if (held.noteOnCount == 0)
            held = {};
        return;
    }

    if (held.noteOnCount == 0)
    {
        held.heldSamples = 0;
        held.instrumentIndex = index;
    }
    if (held.noteOnCount < std::numeric_limits<std::uint16_t>::max())
        ++held.noteOnCount;
}

void InstrumentManager::render(juce::AudioBuffer<float>& output, int numSamples) noexcept
{
    renderInternal(output, nullptr, numSamples);
}

void InstrumentManager::render(juce::AudioBuffer<float>& output,
                               juce::AudioBuffer<float>& reverbSend,
                               int numSamples) noexcept
{
    renderInternal(output, &reverbSend, numSamples);
}

void InstrumentManager::renderInternal(juce::AudioBuffer<float>& output,
                                        juce::AudioBuffer<float>* reverbSend,
                                        int numSamples) noexcept
{
    if (numSamples <= 0)
        return;

    for (std::size_t channelIndex = 0; channelIndex < heldNotes_.size(); ++channelIndex)
    {
        auto& channelNotes = heldNotes_[channelIndex];
        auto hasExpiredNote = false;
        int ownerInstrument = -1;
        for (auto& note : channelNotes)
        {
            if (note.noteOnCount == 0 || note.instrumentIndex < 0
                || note.instrumentIndex >= getInstrumentCount())
                continue;

            const auto timeoutSamples = processingStates_[
                static_cast<std::size_t>(note.instrumentIndex)]->maximumHeldNoteSamples;
            if (timeoutSamples == 0)
                continue;

            note.heldSamples += static_cast<std::uint64_t>(numSamples);
            if (note.heldSamples >= timeoutSamples)
            {
                hasExpiredNote = true;
                ownerInstrument = note.instrumentIndex;
                break;
            }
        }

        if (hasExpiredNote)
        {
            instruments_[static_cast<std::size_t>(ownerInstrument)]->allNotesOff(
                static_cast<int>(channelIndex) + 1);
            for (auto& note : channelNotes)
                note = {};
        }
    }

    for (std::size_t index = 0; index < instruments_.size(); ++index)
    {
        if (!instruments_[index]->hasActiveVoices())
            continue;

        auto& state = *processingStates_[index];
        if (numSamples > state.buffer.getNumSamples())
            continue;

        state.buffer.clear(0, numSamples);
        instruments_[index]->render(state.buffer, numSamples);

        for (int channel = 0; channel < 2; ++channel)
        {
            auto* samples = state.buffer.getWritePointer(channel);
            auto& highPass = state.highPassFilters[static_cast<std::size_t>(channel)];
            auto& peak = state.peakFilters[static_cast<std::size_t>(channel)];
            for (int sample = 0; sample < numSamples; ++sample)
            {
                if (state.preset.highPassHz > 0.0f)
                    samples[sample] = highPass.processSample(samples[sample]);
                if (state.preset.peakFrequencyHz > 0.0f
                    && std::abs(state.preset.peakGainDb) > 0.001f)
                    samples[sample] = peak.processSample(samples[sample]);
            }
        }

        if (state.chorus != nullptr)
        {
            juce::dsp::AudioBlock<float> block(state.buffer);
            auto subBlock = block.getSubBlock(0, static_cast<std::size_t>(numSamples));
            const juce::dsp::ProcessContextReplacing<float> context(subBlock);
            state.chorus->process(context);
        }

        const auto gain = juce::jmax(0.0f, state.preset.outputGain);
        const auto sendLevel = juce::jlimit(0.0f, 1.0f, state.preset.reverbSend);
        const auto outputChannels = juce::jmin(2, output.getNumChannels());
        const auto sendChannels = reverbSend != nullptr
                                ? juce::jmin(2, reverbSend->getNumChannels()) : 0;
        for (int channel = 0; channel < outputChannels; ++channel)
        {
            auto* destination = output.getWritePointer(channel);
            const auto* source = state.buffer.getReadPointer(channel);
            auto* sendDestination = channel < sendChannels
                                  ? reverbSend->getWritePointer(channel) : nullptr;
            for (int sample = 0; sample < numSamples; ++sample)
            {
                const auto value = source[sample] * gain;
                destination[sample] += value;
                if (sendDestination != nullptr)
                    sendDestination[sample] += value * sendLevel;
            }
        }
    }
}

} // namespace ragbaar::audio
