#pragma once

#include "CommandQueue.h"
#include "InstrumentManager.h"

#include <juce_audio_devices/juce_audio_devices.h>

#include <atomic>
#include <cstdint>
#include <memory>

namespace ragbaar::audio
{

class AudioEngine final : private juce::AudioIODeviceCallback
{
public:
    explicit AudioEngine(juce::File pianoSoundfont = {}, juce::File generalMidiSoundfont = {});
    ~AudioEngine() override;

    AudioEngine(const AudioEngine&) = delete;
    AudioEngine& operator=(const AudioEngine&) = delete;

    juce::String initialise();
    void shutdown();
    bool isInitialised() const noexcept;

    bool noteOn(int note, float velocity) noexcept;
    bool noteOn(int channel, int note, float velocity) noexcept;
    bool noteOff(int note) noexcept;
    bool noteOff(int channel, int note) noexcept;
    bool pitchBend(int channel, int value) noexcept;
    bool allNotesOff(int channel = 0) noexcept;
    bool selectInstrument(int index) noexcept;
    bool selectSoundFontPreset(int preset) noexcept;
    void setMasterVolume(float volume) noexcept;
    bool addInstrument(std::unique_ptr<Instrument> instrument);

    void setCurrentChannel(int channel) noexcept;
    int getCurrentChannel() const noexcept;
    int getInstrumentCount() const noexcept;
    juce::String getInstrumentName(int index) const;
    std::uint64_t getDroppedCommandCount() const noexcept;
    juce::AudioDeviceManager& getDeviceManager() noexcept;

private:
    void audioDeviceAboutToStart(juce::AudioIODevice* device) override;
    void audioDeviceIOCallbackWithContext(
        const float* const* inputChannelData,
        int numInputChannels,
        float* const* outputChannelData,
        int numOutputChannels,
        int numSamples,
        const juce::AudioIODeviceCallbackContext& context) override;
    void audioDeviceStopped() override;
    bool enqueue(const AudioCommand& command) noexcept;

    juce::AudioDeviceManager deviceManager_;
    InstrumentManager instruments_;
    CommandQueue<AudioCommand, 1024> commands_;
    std::atomic<int> currentChannel_ { 1 };
    std::atomic<float> masterVolume_ { 1.0f };
    std::atomic<std::uint64_t> droppedCommands_ { 0 };
    juce::AudioBuffer<float> renderBuffer_;
    int maximumBlockSize_ = 0;
    bool initialised_ = false;
};

} // namespace ragbaar::audio
