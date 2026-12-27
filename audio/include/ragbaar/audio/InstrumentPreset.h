#pragma once

#include <juce_core/juce_core.h>

#include <vector>

namespace ragbaar::audio
{

struct InstrumentPreset
{
    juce::String name;
    int bank = 0;
    int program = 0;
    float outputGain = 1.0f;
    float highPassHz = 0.0f;
    float peakFrequencyHz = 0.0f;
    float peakGainDb = 0.0f;
    float peakQ = 0.8f;
    float reverbSend = 0.0f;
    float chorusMix = 0.0f;
    float chorusRateHz = 0.25f;
    float chorusDepth = 0.12f;
    float maximumHeldNoteSeconds = 0.0f;
};

InstrumentPreset makeAcousticPianoPreset();
std::vector<InstrumentPreset> makeGeneralMidiInstrumentPresets();

} // namespace ragbaar::audio
