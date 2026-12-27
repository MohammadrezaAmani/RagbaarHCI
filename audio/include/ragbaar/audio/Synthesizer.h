#pragma once

#include "Instrument.h"

#include <juce_dsp/juce_dsp.h>

#include <array>
#include <cstdint>

namespace ragbaar::audio
{

class Synthesizer final : public Instrument
{
public:
    static constexpr int maximumPolyphony = 32;

    Synthesizer(juce::String name, float secondHarmonicLevel);

    juce::String getName() const override;
    void prepare(double sampleRate, int maximumBlockSize) override;
    void handleCommand(const AudioCommand& command) noexcept override;
    void render(juce::AudioBuffer<float>& output, int numSamples) noexcept override;
    bool hasActiveVoices() const noexcept override;
    void allNotesOff(int channel) noexcept override;
    void reset() noexcept override;

private:
    struct Voice
    {
        juce::dsp::Oscillator<float> fundamental;
        juce::dsp::Oscillator<float> secondHarmonic;
        juce::ADSR envelope;

        int note = -1;
        int channel = 1;
        double baseFrequency = 0.0;
        double sampleRate = 44100.0;
        float velocity = 0.0f;

        float panLeft = 0.70710678f;
        float panRight = 0.70710678f;
        std::uint64_t age = 0;
        bool active = false;

        void prepare(const juce::dsp::ProcessSpec& spec);
        void start(int midiChannel, int midiNote, float noteVelocity,
                   float pitchBend, std::uint64_t voiceAge) noexcept;
        void stop(bool allowTailOff) noexcept;
        void setPitchBend(float semitones) noexcept;
        void render(juce::AudioBuffer<float>& output, int numSamples,
                    float secondHarmonicLevel) noexcept;
        void reset() noexcept;
    };

    void startVoice(const AudioCommand& command) noexcept;
    void updatePitchBend(int channel, std::uint16_t value) noexcept;
    static int clampChannel(int channel) noexcept;
    static double midiNoteToFrequency(int note) noexcept;

    juce::String name_;
    float secondHarmonicLevel_ = 0.0f;
    double sampleRate_ = 44100.0;
    std::uint64_t voiceAge_ = 0;
    std::array<float, 16> pitchBendSemitones_ {};
    std::array<Voice, maximumPolyphony> voices_;
};

} // namespace ragbaar::audio
