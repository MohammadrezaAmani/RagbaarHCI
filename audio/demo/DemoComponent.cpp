#include "DemoComponent.h"

namespace ragbaar::audio::demo
{

namespace
{
juce::File pianoSoundfontForDemo()
{
    return juce::File::getSpecialLocation(juce::File::currentExecutableFile)
        .getSiblingFile("FreePats-Upright-Piano-KW.sf2");
}

juce::File generalMidiSoundfontForDemo()
{
    return juce::File::getSpecialLocation(juce::File::currentExecutableFile)
        .getSiblingFile("TimGM6mb.sf2");
}

bool isBlackPitchClass(int pitchClass) noexcept
{
    return pitchClass == 1 || pitchClass == 3 || pitchClass == 6
        || pitchClass == 8 || pitchClass == 10;
}

int whiteKeyIndex(int pitchClass) noexcept
{
    switch (pitchClass)
    {
        case 0: return 0;
        case 2: return 1;
        case 4: return 2;
        case 5: return 3;
        case 7: return 4;
        case 9: return 5;
        case 11: return 6;
        default: return -1;
    }
}

int blackKeyBoundary(int pitchClass) noexcept
{
    switch (pitchClass)
    {
        case 1: return 0;
        case 3: return 1;
        case 6: return 3;
        case 8: return 4;
        case 10: return 5;
        default: return -1;
    }
}

int octaveOf(int note) noexcept
{
    return note / 12 - 1;
}
}

PianoKeyboardComponent::PianoKeyboardComponent(AudioEngine& engine)
    : engine_(engine)
{
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
}

PianoKeyboardComponent::~PianoKeyboardComponent()
{
    setActiveNote(-1);
}

void PianoKeyboardComponent::paint(juce::Graphics& graphics)
{
    graphics.fillAll(juce::Colour::fromRGB(27, 34, 45));
    const auto whiteWidth = static_cast<float>(getWidth()) / 21.0f;
    const auto keyHeight = static_cast<float>(getHeight());

    for (int note = firstMidiNote; note < firstMidiNote + midiNoteCount; ++note)
    {
        const auto pitchClass = note % 12;
        if (isBlackPitchClass(pitchClass))
            continue;

        const auto octave = (note - firstMidiNote) / 12;
        const auto index = octave * 7 + whiteKeyIndex(pitchClass);
        const juce::Rectangle<float> key(index * whiteWidth, 0.0f, whiteWidth, keyHeight);
        graphics.setColour(note == activeNote_ ? juce::Colour::fromRGB(131, 224, 177)
                                                : juce::Colour::fromRGB(235, 239, 244));
        graphics.fillRect(key);
        graphics.setColour(juce::Colour::fromRGB(92, 103, 119));
        graphics.drawRect(key, 1.0f);

        if (pitchClass == 0)
        {
            graphics.setColour(juce::Colour::fromRGB(78, 88, 103));
            graphics.drawText("C" + juce::String(octaveOf(note)),
                              key.toNearestInt().reduced(3).withHeight(18),
                              juce::Justification::bottomLeft, false);
        }
    }

    const auto blackWidth = whiteWidth * 0.62f;
    const auto blackHeight = keyHeight * 0.62f;
    for (int note = firstMidiNote; note < firstMidiNote + midiNoteCount; ++note)
    {
        const auto pitchClass = note % 12;
        if (!isBlackPitchClass(pitchClass))
            continue;

        const auto octave = (note - firstMidiNote) / 12;
        const auto boundary = octave * 7 + blackKeyBoundary(pitchClass) + 1;
        const auto x = boundary * whiteWidth - blackWidth * 0.5f;
        const juce::Rectangle<float> key(x, 0.0f, blackWidth, blackHeight);
        graphics.setColour(note == activeNote_ ? juce::Colour::fromRGB(88, 176, 135)
                                                : juce::Colour::fromRGB(35, 42, 53));
        graphics.fillRect(key);
        graphics.setColour(juce::Colour::fromRGB(14, 19, 27));
        graphics.drawRect(key, 1.0f);
    }
}

void PianoKeyboardComponent::mouseDown(const juce::MouseEvent& event)
{
    setActiveNote(noteAt(event.position));
}

void PianoKeyboardComponent::mouseDrag(const juce::MouseEvent& event)
{
    if (activeNote_ >= 0)
        setActiveNote(noteAt(event.position));
}

void PianoKeyboardComponent::mouseUp(const juce::MouseEvent&)
{
    setActiveNote(-1);
}

void PianoKeyboardComponent::mouseCaptureLost()
{
    setActiveNote(-1);
}

int PianoKeyboardComponent::noteAt(juce::Point<float> position) const noexcept
{
    const auto whiteWidth = static_cast<float>(getWidth()) / 21.0f;
    const auto blackWidth = whiteWidth * 0.62f;
    const auto blackHeight = static_cast<float>(getHeight()) * 0.62f;

    for (int note = firstMidiNote; note < firstMidiNote + midiNoteCount; ++note)
    {
        const auto pitchClass = note % 12;
        if (!isBlackPitchClass(pitchClass))
            continue;

        const auto octave = (note - firstMidiNote) / 12;
        const auto boundary = octave * 7 + blackKeyBoundary(pitchClass) + 1;
        const auto x = boundary * whiteWidth - blackWidth * 0.5f;
        if (juce::Rectangle<float>(x, 0.0f, blackWidth, blackHeight)
                .contains(position))
            return note;
    }

    for (int note = firstMidiNote; note < firstMidiNote + midiNoteCount; ++note)
    {
        const auto pitchClass = note % 12;
        if (isBlackPitchClass(pitchClass))
            continue;

        const auto octave = (note - firstMidiNote) / 12;
        const auto index = octave * 7 + whiteKeyIndex(pitchClass);
        if (position.x >= index * whiteWidth && position.x < (index + 1) * whiteWidth)
            return note;
    }

    return -1;
}

void PianoKeyboardComponent::setActiveNote(int note) noexcept
{
    if (note == activeNote_)
        return;

    if (activeNote_ >= 0)
        engine_.noteOff(activeNoteChannel_, activeNote_);

    activeNote_ = note;
    if (activeNote_ >= 0)
    {
        activeNoteChannel_ = engine_.getCurrentChannel();
        engine_.noteOn(activeNoteChannel_, activeNote_, 0.8f);
    }

    repaint();
}

DemoComponent::DemoComponent()
    : engine_(pianoSoundfontForDemo(), generalMidiSoundfontForDemo()),
      keyboard_(engine_)
{
    setSize(780, 260);
    const auto deviceError = engine_.initialise();

    instrumentLabel_.setText("Instrument", juce::dontSendNotification);
    channelLabel_.setText("Channel", juce::dontSendNotification);
    midiInputLabel_.setText("MIDI input", juce::dontSendNotification);
    statusLabel_.setText("Starting audio device…", juce::dontSendNotification);

    addAndMakeVisible(instrumentLabel_);
    addAndMakeVisible(instrumentSelector_);
    addAndMakeVisible(channelLabel_);
    addAndMakeVisible(channelSelector_);
    addAndMakeVisible(midiInputLabel_);
    addAndMakeVisible(midiInputSelector_);
    addAndMakeVisible(statusLabel_);
    addAndMakeVisible(keyboard_);

    for (int index = 0; index < engine_.getInstrumentCount(); ++index)
        instrumentSelector_.addItem(engine_.getInstrumentName(index), index + 1);
    instrumentSelector_.setSelectedId(1, juce::dontSendNotification);
    instrumentSelector_.onChange = [this]
    {
        const auto index = instrumentSelector_.getSelectedId() - 1;
        if (!engine_.selectInstrument(index))
            statusLabel_.setText("Audio command queue is full", juce::dontSendNotification);
    };

    for (int channel = 1; channel <= 16; ++channel)
        channelSelector_.addItem(juce::String(channel), channel);
    channelSelector_.setSelectedId(engine_.getCurrentChannel(), juce::dontSendNotification);
    channelSelector_.onChange = [this]
    {
        const auto channel = channelSelector_.getSelectedId();
        if (channel > 0)
            engine_.setCurrentChannel(channel);
    };

    for (const auto& device : juce::MidiInput::getAvailableDevices())
    {
        midiInputNames_.add(device.name);
        midiInputIdentifiers_.add(device.identifier);
    }

    if (midiInputNames_.isEmpty())
    {
        midiInputSelector_.addItem("No MIDI input found", 1);
        midiInputSelector_.setEnabled(false);
    }
    else
    {
        for (int index = 0; index < midiInputNames_.size(); ++index)
            midiInputSelector_.addItem(midiInputNames_[index], index + 1);
        midiInputSelector_.onChange = [this]
        {
            selectMidiInput(midiInputSelector_.getSelectedId());
        };
        midiInputSelector_.setSelectedId(1);
    }

    if (deviceError.isNotEmpty())
        statusLabel_.setText("Audio device error: " + deviceError, juce::dontSendNotification);
    else
        statusLabel_.setText("Audio ready · click the piano or choose a MIDI input",
                             juce::dontSendNotification);
}

DemoComponent::~DemoComponent()
{
    if (activeMidiInput_.isNotEmpty())
    {
        auto& devices = engine_.getDeviceManager();
        devices.removeMidiInputDeviceCallback(activeMidiInput_, this);
        devices.setMidiInputDeviceEnabled(activeMidiInput_, false);
    }
}

void DemoComponent::resized()
{
    auto bounds = getLocalBounds().reduced(16);
    bounds.removeFromTop(28);
    statusLabel_.setBounds(bounds.removeFromTop(24));
    bounds.removeFromTop(8);

    auto controls = bounds.removeFromTop(56);
    instrumentLabel_.setBounds(controls.removeFromLeft(76));
    instrumentSelector_.setBounds(controls.removeFromLeft(150).reduced(0, 8));
    controls.removeFromLeft(14);
    channelLabel_.setBounds(controls.removeFromLeft(58));
    channelSelector_.setBounds(controls.removeFromLeft(72).reduced(0, 8));
    controls.removeFromLeft(14);
    midiInputLabel_.setBounds(controls.removeFromLeft(78));
    midiInputSelector_.setBounds(controls.removeFromLeft(240).reduced(0, 8));

    bounds.removeFromTop(10);
    keyboard_.setBounds(bounds);
}

void DemoComponent::paint(juce::Graphics& graphics)
{
    graphics.fillAll(juce::Colour::fromRGB(19, 25, 35));
    graphics.setColour(juce::Colour::fromRGB(131, 224, 177));
    graphics.setFont(juce::Font(16.0f, juce::Font::bold));
    graphics.drawText("RagbaarHCI · JUCE Synth Prototype",
                      16, 8, getWidth() - 32, 24, juce::Justification::centredLeft);
}

void DemoComponent::handleIncomingMidiMessage(juce::MidiInput*,
                                              const juce::MidiMessage& message)
{
    const auto channel = message.getChannel();
    if (message.isNoteOn())
        engine_.noteOn(channel, message.getNoteNumber(), message.getFloatVelocity());
    else if (message.isNoteOff())
        engine_.noteOff(channel, message.getNoteNumber());
    else if (message.isPitchWheel())
        engine_.pitchBend(channel, message.getPitchWheelValue());
    else if (message.isController()
             && (message.getControllerNumber() == 120 || message.getControllerNumber() == 123))
        engine_.allNotesOff(channel);
}

void DemoComponent::selectMidiInput(int itemId)
{
    auto& devices = engine_.getDeviceManager();
    if (activeMidiInput_.isNotEmpty())
    {
        devices.removeMidiInputDeviceCallback(activeMidiInput_, this);
        devices.setMidiInputDeviceEnabled(activeMidiInput_, false);
        activeMidiInput_.clear();
    }
    engine_.allNotesOff();

    const auto index = itemId - 1;
    if (index < 0 || index >= midiInputNames_.size())
        return;

    activeMidiInput_ = midiInputIdentifiers_[index];
    devices.setMidiInputDeviceEnabled(activeMidiInput_, true);
    devices.addMidiInputDeviceCallback(activeMidiInput_, this);
    statusLabel_.setText("Listening to MIDI input: " + midiInputNames_[index],
                         juce::dontSendNotification);
}

} // namespace ragbaar::audio::demo
