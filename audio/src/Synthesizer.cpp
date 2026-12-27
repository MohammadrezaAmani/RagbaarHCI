#include "ragbaar/audio/Synthesizer.h"

#include <algorithm>
#include <cmath>
#include <utility>

namespace ragbaar::audio
{

namespace
{
constexpr float attackSeconds = 0.008f;
constexpr float decaySeconds = 0.16f;
constexpr float sustainLevel = 0.72f;
constexpr float releaseSeconds = 0.24f;
constexpr float outputGain = 0.14f;
constexpr double pi = 3.14159265358979323846;
}

Synthesizer::Synthesizer(juce::String name, float secondHarmonicLevel,
                         ToneProfile toneProfile)
    : name_(std::move(name)),
      secondHarmonicLevel_(std::clamp(secondHarmonicLevel, 0.0f, 0.5f)),
      toneProfile_(toneProfile)
{
}

juce::String Synthesizer::getName() const
{
    return name_;
}

void Synthesizer::prepare(double sampleRate, int maximumBlockSize)
{
    sampleRate_ = sampleRate > 0.0 ? sampleRate : 44100.0;
    const juce::dsp::ProcessSpec spec {
        sampleRate_,
        static_cast<std::uint32_t>(juce::jmax(1, maximumBlockSize)),
        1
    };

    for (auto& voice : voices_)
    {
        voice.prepare(spec);
        voice.reset();
    }
}

void Synthesizer::handleCommand(const AudioCommand& command) noexcept
{
    switch (command.type)
    {
        case CommandType::noteOn:
            if (command.velocity <= 0.0f)
            {
                for (auto& voice : voices_)
                    if (voice.active && voice.channel == command.channel
                        && voice.note == command.note)
                        voice.stop(true);
            }
            else
            {
                startVoice(command);
            }
            break;

        case CommandType::noteOff:
            for (auto& voice : voices_)
                if (voice.active && voice.channel == command.channel
                    && voice.note == command.note)
                    voice.stop(true);
            break;

        case CommandType::pitchBend:
            updatePitchBend(command.channel, command.pitchWheel);
            break;

        case CommandType::allNotesOff:
            allNotesOff(command.channel);
            break;

        case CommandType::selectInstrument:
        case CommandType::selectSoundFontPreset:
            break;
    }
}

void Synthesizer::render(juce::AudioBuffer<float>& output, int numSamples) noexcept
{
    for (auto& voice : voices_)
        if (voice.active)
            voice.render(output, numSamples, secondHarmonicLevel_, toneProfile_);
}

bool Synthesizer::hasActiveVoices() const noexcept
{
    return std::any_of(voices_.begin(), voices_.end(),
                       [](const Voice& voice) { return voice.active; });
}

void Synthesizer::allNotesOff(int channel) noexcept
{
    for (auto& voice : voices_)
        if (voice.active && (channel <= 0 || voice.channel == channel))
            voice.stop(true);
}

void Synthesizer::reset() noexcept
{
    for (auto& voice : voices_)
        voice.reset();
}

void Synthesizer::Voice::prepare(const juce::dsp::ProcessSpec& spec)
{
    fundamental.initialise([](float phase) { return std::sin(phase); }, 1024);
    secondHarmonic.initialise([](float phase) { return std::sin(phase); }, 1024);
    fundamental.prepare(spec);
    secondHarmonic.prepare(spec);
    filter.prepare(spec);
    filter.setType(juce::dsp::StateVariableTPTFilterType::lowpass);
    filter.setResonance(0.70710678f);
    filter.reset();
    sampleRate = spec.sampleRate;
    envelope.setSampleRate(sampleRate);
    envelope.setParameters({ attackSeconds, decaySeconds, sustainLevel, releaseSeconds });
}

void Synthesizer::Voice::start(int midiChannel, int midiNote, float noteVelocity,
                               float pitchBend, std::uint64_t voiceAge,
                               ToneProfile toneProfile) noexcept
{
    envelope.reset();
    if (toneProfile == ToneProfile::toneFmBass)
    {
        envelope.setParameters({
            0.02f,
            0.20f + noteVelocity * 0.15f,
            0.45f + noteVelocity * 0.25f,
            0.50f,
        });
    }
    else
    {
        envelope.setParameters({ attackSeconds, decaySeconds, sustainLevel, releaseSeconds });
    }
    note = midiNote;
    channel = midiChannel;
    velocity = std::clamp(noteVelocity, 0.0f, 1.0f);
    baseFrequency = Synthesizer::midiNoteToFrequency(note);
    age = voiceAge;

    const auto pan = std::clamp((static_cast<float>(note) - 60.0f) / 64.0f + 0.5f,
                                0.08f, 0.92f);
    panLeft = std::cos(pan * static_cast<float>(pi * 0.5));
    panRight = std::sin(pan * static_cast<float>(pi * 0.5));

    setPitchBend(pitchBend);
    filter.reset();
    filter.setCutoffFrequency(700.0f);
    envelope.noteOn();
    active = true;
}

void Synthesizer::Voice::stop(bool allowTailOff) noexcept
{
    if (allowTailOff)
    {
        envelope.noteOff();
        return;
    }

    reset();
}

void Synthesizer::Voice::setPitchBend(float semitones) noexcept
{
    const auto frequency = baseFrequency * std::pow(2.0, static_cast<double>(semitones) / 12.0);
    fundamental.setFrequency(static_cast<float>(frequency));
    secondHarmonic.setFrequency(static_cast<float>(frequency * 2.0));
}

void Synthesizer::Voice::render(juce::AudioBuffer<float>& output, int numSamples,
                                float secondHarmonicLevel,
                                ToneProfile toneProfile) noexcept
{
    if (output.getNumChannels() < 1 || numSamples <= 0)
        return;

    auto* left = output.getWritePointer(0);
    auto* right = output.getNumChannels() > 1 ? output.getWritePointer(1) : nullptr;
    const auto harmonicIsInBand = baseFrequency * 2.0 < sampleRate * 0.45;
    const auto harmonicGain = harmonicIsInBand ? secondHarmonicLevel : 0.0f;

    for (int sample = 0; sample < numSamples && active; ++sample)
    {
        auto tone = fundamental.processSample(0.0f)
                  + harmonicGain * secondHarmonic.processSample(0.0f);
        auto gain = outputGain;
        if (toneProfile == ToneProfile::toneFmBass)
        {
            const auto modulator = secondHarmonic.processSample(0.0f);
            tone = fundamental.processSample(modulator * (1.8f + velocity * 0.6f));
            const auto envelopeValue = envelope.getNextSample();
            const auto filterCutoff = juce::jlimit(
                70.0f, 5000.0f,
                70.0f + envelopeValue * envelopeValue * (900.0f + velocity * 1100.0f));
            filter.setCutoffFrequency(filterCutoff);
            tone = filter.processSample(0, tone);
            gain = 0.30f;
            const auto value = tone * envelopeValue * velocity * gain;
            left[sample] += value * panLeft;
            if (right != nullptr)
                right[sample] += value * panRight;
            if (!envelope.isActive())
                reset();
            continue;
        }
        const auto envelopeValue = envelope.getNextSample();
        const auto value = tone * envelopeValue * velocity * gain;
        left[sample] += value * panLeft;
        if (right != nullptr)
            right[sample] += value * panRight;

        if (!envelope.isActive())
            reset();
    }
}

void Synthesizer::Voice::reset() noexcept
{
    envelope.reset();
    active = false;
    note = -1;
    velocity = 0.0f;
    baseFrequency = 0.0;
}

void Synthesizer::startVoice(const AudioCommand& command) noexcept
{
    auto* selectedVoice = &voices_.front();
    for (auto& voice : voices_)
    {
        if (!voice.active)
        {
            selectedVoice = &voice;
            break;
        }
        if (voice.age < selectedVoice->age)
            selectedVoice = &voice;
    }

    const auto channel = clampChannel(command.channel);
    selectedVoice->start(channel, command.note, command.velocity,
                         pitchBendSemitones_[static_cast<std::size_t>(channel - 1)],
                         ++voiceAge_, toneProfile_);
}

void Synthesizer::updatePitchBend(int channel, std::uint16_t value) noexcept
{
    const auto midiChannel = clampChannel(channel);
    const auto bend = (static_cast<float>(value) - 8192.0f) / 8192.0f * 2.0f;
    pitchBendSemitones_[static_cast<std::size_t>(midiChannel - 1)] = bend;

    for (auto& voice : voices_)
        if (voice.active && voice.channel == midiChannel)
            voice.setPitchBend(bend);
}

int Synthesizer::clampChannel(int channel) noexcept
{
    return juce::jlimit(1, 16, channel);
}

double Synthesizer::midiNoteToFrequency(int note) noexcept
{
    return 440.0 * std::pow(2.0, (static_cast<double>(note) - 69.0) / 12.0);
}

} // namespace ragbaar::audio
