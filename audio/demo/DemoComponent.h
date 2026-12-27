#pragma once

#include "ragbaar/audio/AudioEngine.h"

#include <juce_audio_devices/juce_audio_devices.h>
#include <juce_gui_extra/juce_gui_extra.h>

namespace ragbaar::audio::demo
{

class PianoKeyboardComponent final : public juce::Component
{
public:
    explicit PianoKeyboardComponent(AudioEngine& engine);
    ~PianoKeyboardComponent() override;

    void paint(juce::Graphics& graphics) override;
    void mouseDown(const juce::MouseEvent& event) override;
    void mouseDrag(const juce::MouseEvent& event) override;
    void mouseUp(const juce::MouseEvent& event) override;
    void mouseCaptureLost() override;

private:
    int noteAt(juce::Point<float> position) const noexcept;
    void setActiveNote(int note) noexcept;

    static constexpr int firstMidiNote = 48;
    static constexpr int midiNoteCount = 36;

    AudioEngine& engine_;
    int activeNote_ = -1;
    int activeNoteChannel_ = 1;
};

class DemoComponent final : public juce::Component,
                            private juce::MidiInputCallback
{
public:
    DemoComponent();
    ~DemoComponent() override;

    void resized() override;
    void paint(juce::Graphics& graphics) override;

private:

    void handleIncomingMidiMessage(juce::MidiInput* source,
                                   const juce::MidiMessage& message) override;
    void selectMidiInput(int itemId);

    AudioEngine engine_;
    PianoKeyboardComponent keyboard_ { engine_ };
    juce::ComboBox instrumentSelector_;
    juce::ComboBox channelSelector_;
    juce::ComboBox midiInputSelector_;
    juce::Label instrumentLabel_;
    juce::Label channelLabel_;
    juce::Label midiInputLabel_;
    juce::Label statusLabel_;
    juce::StringArray midiInputNames_;
    juce::StringArray midiInputIdentifiers_;
    juce::String activeMidiInput_;
};

} // namespace ragbaar::audio::demo
