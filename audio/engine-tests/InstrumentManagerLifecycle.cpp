#include "ragbaar/audio/InstrumentManager.h"

#include <iostream>
#include <memory>

namespace
{
class TestInstrument final : public ragbaar::audio::Instrument
{
public:
    explicit TestInstrument(juce::String instrumentName)
        : name(std::move(instrumentName))
    {
    }

    juce::String getName() const override { return name; }
    void prepare(double, int) override {}

    void handleCommand(const ragbaar::audio::AudioCommand& command) noexcept override
    {
        if (command.type == ragbaar::audio::CommandType::noteOn)
            active = true;
        if (command.type == ragbaar::audio::CommandType::noteOff)
            active = false;
    }

    void render(juce::AudioBuffer<float>&, int) noexcept override
    {
        ++renderCount;
    }

    bool hasActiveVoices() const noexcept override { return active; }

    void allNotesOff(int) noexcept override
    {
        ++allNotesOffCount;
    }

    void reset() noexcept override { active = false; }

    juce::String name;
    int renderCount = 0;
    int allNotesOffCount = 0;
    bool active = false;
};
}

int main()
{
    using namespace ragbaar::audio;

    InstrumentManager manager;
    auto first = std::make_unique<TestInstrument>("First");
    auto* firstState = first.get();
    auto second = std::make_unique<TestInstrument>("Second");
    auto* secondState = second.get();
    manager.addInstrument(std::move(first));
    manager.addInstrument(std::move(second));
    manager.prepare(48000.0, 64);

    AudioCommand command;
    command.type = CommandType::noteOn;
    command.channel = 1;
    manager.processCommand(command);

    juce::AudioBuffer<float> output(2, 64);
    juce::AudioBuffer<float> reverbSend(2, 64);
    output.clear();
    reverbSend.clear();
    manager.render(output, reverbSend, 64);
    if (firstState->renderCount != 1 || !firstState->active)
    {
        std::cerr << "Selected instrument did not render its active voice\n";
        return 1;
    }

    command = {};
    command.type = CommandType::selectInstrument;
    command.channel = 1;
    command.instrumentIndex = 1;
    manager.processCommand(command);
    if (firstState->allNotesOffCount != 1)
    {
        std::cerr << "Switching instruments did not release the previous channel\n";
        return 1;
    }

    output.clear();
    reverbSend.clear();
    manager.render(output, reverbSend, 64);
    if (firstState->renderCount != 2)
    {
        std::cerr << "The previous instrument's release tail was not rendered\n";
        return 1;
    }

    firstState->active = false;
    output.clear();
    reverbSend.clear();
    manager.render(output, reverbSend, 64);
    if (firstState->renderCount != 2 || secondState->renderCount != 0)
    {
        std::cerr << "Inactive instruments were not skipped after the tail ended\n";
        return 1;
    }

    InstrumentManager watchdogManager;
    auto watchdogInstrument = std::make_unique<TestInstrument>("Watchdog");
    auto* watchdogState = watchdogInstrument.get();
    InstrumentPreset watchdogPreset;
    watchdogPreset.name = "Watchdog";
    watchdogPreset.maximumHeldNoteSeconds = 0.1f;
    watchdogManager.addInstrument(std::move(watchdogInstrument), watchdogPreset);
    watchdogManager.prepare(1000.0, 64);

    command = {};
    command.type = CommandType::noteOn;
    command.channel = 1;
    command.note = 60;
    command.velocity = 0.8f;
    watchdogManager.processCommand(command);
    output.clear();
    reverbSend.clear();
    watchdogManager.render(output, reverbSend, 64);
    if (watchdogState->allNotesOffCount != 0)
    {
        std::cerr << "Note watchdog released a note before its configured timeout\n";
        return 1;
    }

    output.clear();
    reverbSend.clear();
    watchdogManager.render(output, reverbSend, 64);
    if (watchdogState->allNotesOffCount != 1)
    {
        std::cerr << "Missing note-off did not trigger the configured safety release\n";
        return 1;
    }

    std::cout << "Instrument switching releases voices and renders tails\n";
    return 0;
}
