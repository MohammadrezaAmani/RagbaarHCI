#pragma once

#include <cstdint>

namespace ragbaar::audio
{

enum class CommandType : std::uint8_t
{
    noteOn,
    noteOff,
    pitchBend,
    allNotesOff,
    selectInstrument,
    selectSoundFontPreset
};

struct AudioCommand
{
    CommandType type = CommandType::noteOn;
    std::uint8_t channel = 1;
    std::uint8_t note = 0;
    std::uint16_t pitchWheel = 8192;
    float velocity = 0.0f;
    int instrumentIndex = 0;
};

} // namespace ragbaar::audio
