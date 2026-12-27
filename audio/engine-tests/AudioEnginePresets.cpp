#include "ragbaar/audio/AudioEngine.h"
#include "ragbaar/audio/SoundFontPiano.h"
#include "ragbaar/audio/Synthesizer.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <memory>
#include <utility>
#include <vector>

int main(int argumentCount, char* arguments[])
{
    if (argumentCount != 3)
    {
        std::cerr << "Expected piano and General MIDI SoundFont paths\n";
        return 2;
    }

    try
    {
        using namespace ragbaar::audio;
        AudioEngine engine(
            juce::File(juce::String::fromUTF8(arguments[1])),
            juce::File(juce::String::fromUTF8(arguments[2])));

        constexpr std::array<const char*, 12> expectedNames {
            "Acoustic Piano",
            "Fingered Electric Bass",
            "Picked Electric Bass",
            "Violin",
            "Clean Electric Guitar",
            "Warm Electric Guitar",
            "Rhodes Electric Piano",
            "Wurlitzer-style Electric Piano (E.Piano 2)",
            "Sweep Pad",
            "Soft Sine",
            "Warm Sine",
            "Tone FM Bass"
        };

        if (engine.getInstrumentCount() != static_cast<int>(expectedNames.size()))
        {
            std::cerr << "Unexpected built-in instrument count\n";
            return 1;
        }

        for (std::size_t index = 0; index < expectedNames.size(); ++index)
        {
            if (engine.getInstrumentName(static_cast<int>(index)) != expectedNames[index])
            {
                std::cerr << "Unexpected instrument preset at index " << index << ": "
                          << engine.getInstrumentName(static_cast<int>(index)) << '\\n';
                return 1;
            }
        }

        const juce::File generalMidiFile(juce::String::fromUTF8(arguments[2]));
        const SoundFontInstrument soundfontTemplate(generalMidiFile, "TimGM test template");
        const auto verifyNoteOutput = [](SoundFontInstrument& instrument,
                                         const juce::String& presetName)
        {
            constexpr int sampleCount = 2048;
            instrument.prepare(44100.0, sampleCount);

            AudioCommand noteOn;
            noteOn.type = CommandType::noteOn;
            noteOn.channel = 1;
            noteOn.note = 60;
            noteOn.velocity = 0.7f;
            instrument.handleCommand(noteOn);

            juce::AudioBuffer<float> rendered(2, sampleCount);
            rendered.clear();
            instrument.render(rendered, sampleCount);
            auto peak = 0.0f;
            bool finite = true;
            for (int channel = 0; channel < rendered.getNumChannels(); ++channel)
            {
                const auto* samples = rendered.getReadPointer(channel);
                for (int sample = 0; sample < sampleCount; ++sample)
                {
                    finite = finite && std::isfinite(samples[sample]);
                    peak = juce::jmax(peak, std::abs(samples[sample]));
                }
            }

            if (!finite || peak < 1.0e-8f)
            {
                std::cerr << "Preset rendered silence or invalid samples: "
                          << presetName << '\\n';
                return false;
            }
            return true;
        };

        SoundFontInstrument piano(juce::File(juce::String::fromUTF8(arguments[1])));
        if (!verifyNoteOutput(piano, "Acoustic Piano"))
            return 1;

        for (const auto& preset : makeGeneralMidiInstrumentPresets())
        {
            SoundFontInstrument instrument(
                soundfontTemplate, preset.name, preset.bank, preset.program);
            if (!verifyNoteOutput(instrument, preset.name))
                return 1;
        }

        const auto renderFmBassNotes = [](std::vector<int> notes)
        {
            constexpr int sampleCount = 4096;
            Synthesizer bass(
                "Tone FM Bass",
                0.0f,
                Synthesizer::ToneProfile::toneFmBass);
            bass.prepare(44100.0, sampleCount);
            for (const auto note : notes)
            {
                AudioCommand noteOn;
                noteOn.type = CommandType::noteOn;
                noteOn.channel = 2;
                noteOn.note = static_cast<std::uint8_t>(note);
                noteOn.velocity = 0.75f;
                bass.handleCommand(noteOn);
            }

            juce::AudioBuffer<float> rendered(2, sampleCount);
            rendered.clear();
            bass.render(rendered, sampleCount);
            std::vector<float> samples(static_cast<std::size_t>(sampleCount) * 2U);
            for (int channel = 0; channel < 2; ++channel)
                std::copy_n(rendered.getReadPointer(channel), sampleCount,
                            samples.begin() + static_cast<std::size_t>(channel) * sampleCount);
            return samples;
        };

        const auto singleFmBassNote = renderFmBassNotes({ 36 });
        const auto overlappingFmBassNotes = renderFmBassNotes({ 36, 48 });
        auto bassPolyphonyDifference = 0.0;
        for (std::size_t sample = 0; sample < singleFmBassNote.size(); ++sample)
            bassPolyphonyDifference += std::abs(
                overlappingFmBassNotes[sample] - singleFmBassNote[sample]);
        if (bassPolyphonyDifference < 1.0e-5)
        {
            std::cerr << "Tone FM bass did not render overlapping notes\n";
            return 1;
        }

        const auto presetList = makeGeneralMidiInstrumentPresets();
        const auto bassPreset = *std::find_if(
            presetList.begin(), presetList.end(),
            [](const InstrumentPreset& preset) { return preset.program == 33; });
        const auto renderBassNotes = [&soundfontTemplate, bassPreset](std::vector<int> notes)
        {
            constexpr int sampleCount = 4096;
            InstrumentManager manager;
            auto bass = std::make_unique<SoundFontInstrument>(
                soundfontTemplate, bassPreset.name, bassPreset.bank, bassPreset.program);
            manager.addInstrument(std::move(bass), bassPreset);
            manager.prepare(44100.0, sampleCount);
            for (const auto note : notes)
            {
                AudioCommand noteOn;
                noteOn.type = CommandType::noteOn;
                noteOn.channel = 1;
                noteOn.note = static_cast<std::uint8_t>(note);
                noteOn.velocity = 0.75f;
                manager.processCommand(noteOn);
            }

            juce::AudioBuffer<float> rendered(2, sampleCount);
            juce::AudioBuffer<float> reverbSend(2, sampleCount);
            rendered.clear();
            reverbSend.clear();
            manager.render(rendered, reverbSend, sampleCount);
            std::vector<float> samples(static_cast<std::size_t>(sampleCount) * 2U);
            for (int channel = 0; channel < 2; ++channel)
                std::copy_n(rendered.getReadPointer(channel), sampleCount,
                            samples.begin() + static_cast<std::size_t>(channel) * sampleCount);
            return samples;
        };

        const auto singleBassNote = renderBassNotes({ 36 });
        const auto overlappingBassNotes = renderBassNotes({ 36, 48 });
        auto polyphonyDifference = 0.0;
        for (std::size_t sample = 0; sample < singleBassNote.size(); ++sample)
            polyphonyDifference += std::abs(
                overlappingBassNotes[sample] - singleBassNote[sample]);
        if (polyphonyDifference < 1.0e-5)
        {
            std::cerr << "Fingered bass did not render overlapping notes\n";
            return 1;
        }
    }
    catch (const std::exception& error)
    {
        std::cerr << "Could not create configured instruments: " << error.what() << '\n';
        return 1;
    }

    std::cout << "All configured SoundFont presets load and resolve\n";
    return 0;
}
