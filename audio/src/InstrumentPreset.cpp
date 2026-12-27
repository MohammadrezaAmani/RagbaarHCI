#include "ragbaar/audio/InstrumentPreset.h"

namespace ragbaar::audio
{

InstrumentPreset makeAcousticPianoPreset()
{
    return {
        "Acoustic Piano", 0, 0, 0.68f,
        28.0f, 260.0f, -0.6f, 0.75f,
        0.36f, 0.0f, 0.25f, 0.12f
    };
}

std::vector<InstrumentPreset> makeGeneralMidiInstrumentPresets()
{
    return {
        { "Fingered Electric Bass", 0, 33, 0.56f,
          25.0f, 0.0f, 0.0f, 0.8f, 0.03f, 0.0f, 0.25f, 0.12f },
        { "Picked Electric Bass", 0, 34, 0.52f,
          28.0f, 0.0f, 0.0f, 0.8f, 0.03f, 0.0f, 0.25f, 0.12f },
        { "Violin", 0, 40, 0.66f,
          78.0f, 3100.0f, -1.2f, 1.1f, 0.34f, 0.0f, 0.25f, 0.12f, 15.0f },
        { "Clean Electric Guitar", 0, 27, 0.58f,
          62.0f, 3000.0f, -0.5f, 0.9f, 0.19f, 0.035f, 0.22f, 0.11f },
        { "Warm Electric Guitar", 0, 27, 0.55f,
          58.0f, 2600.0f, -1.7f, 0.8f, 0.17f, 0.025f, 0.20f, 0.10f },
        { "Rhodes Electric Piano", 0, 4, 0.60f,
          42.0f, 2100.0f, -0.4f, 0.9f, 0.23f, 0.075f, 0.24f, 0.12f },
        { "Wurlitzer-style Electric Piano (E.Piano 2)", 0, 5, 0.58f,
          42.0f, 3600.0f, -1.0f, 0.85f, 0.20f, 0.055f, 0.22f, 0.11f },
        { "Sweep Pad", 0, 95, 0.48f,
          90.0f, 0.0f, 0.0f, 0.8f, 0.26f, 0.07f, 0.18f, 0.14f }
    };
}

} // namespace ragbaar::audio
