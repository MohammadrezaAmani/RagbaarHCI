#include "ragbaar/audio/AudioEngine.h"
#include "ragbaar/audio/SoundFontPiano.h"

#include <array>
#include <cmath>
#include <iostream>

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

        constexpr std::array<const char*, 10> expectedNames {
            "Acoustic Piano",
            "Fingered Electric Bass",
            "Picked Electric Bass",
            "Violin",
            "Clean Electric Guitar",
            "Warm Electric Guitar",
            "Rhodes Electric Piano",
            "Wurlitzer-style Electric Piano (E.Piano 2)",
            "Soft Sine",
            "Warm Sine"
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
    }
    catch (const std::exception& error)
    {
        std::cerr << "Could not create configured instruments: " << error.what() << '\n';
        return 1;
    }

    std::cout << "All configured SoundFont presets load and resolve\n";
    return 0;
}
