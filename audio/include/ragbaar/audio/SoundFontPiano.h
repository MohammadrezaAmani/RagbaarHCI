#pragma once

#include "Instrument.h"

#include <juce_audio_basics/juce_audio_basics.h>

#include <memory>
#include <vector>

struct tsf;

namespace ragbaar::audio
{

class SoundFontPiano final : public Instrument
{
public:
    explicit SoundFontPiano(const juce::File& soundfontFile,
                            juce::String name = "FreePats Upright Piano",
                            int preset = 0);
    SoundFontPiano(const SoundFontPiano& source, juce::String name,
                   int bank, int preset);
    ~SoundFontPiano() override;

    SoundFontPiano(const SoundFontPiano&) = delete;
    SoundFontPiano& operator=(const SoundFontPiano&) = delete;

    juce::String getName() const override;
    void prepare(double sampleRate, int maximumBlockSize) override;
    void handleCommand(const AudioCommand& command) noexcept override;
    void render(juce::AudioBuffer<float>& output, int numSamples) noexcept override;
    bool hasActiveVoices() const noexcept override;
    void allNotesOff(int channel) noexcept override;
    void reset() noexcept override;

private:
    std::unique_ptr<tsf, void (*)(tsf*)> soundfont_;
    juce::String name_;
    std::vector<float> renderScratch_;
    double sampleRate_ = 44100.0;
    int maximumBlockSize_ = 0;
};

using SoundFontInstrument = SoundFontPiano;

} // namespace ragbaar::audio
