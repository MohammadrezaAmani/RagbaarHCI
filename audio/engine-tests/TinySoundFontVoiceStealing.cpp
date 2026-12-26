#define TSF_IMPLEMENTATION
#include "tsf.h"

#include <iostream>

int main(int argumentCount, char* arguments[])
{
    if (argumentCount != 2)
    {
        std::cerr << "Expected a General MIDI SoundFont path\n";
        return 2;
    }

    auto* soundfont = tsf_load_filename(arguments[1]);
    if (soundfont == nullptr)
    {
        std::cerr << "Could not load the test SoundFont\n";
        return 2;
    }

    if (!tsf_set_max_voices(soundfont, 128))
    {
        tsf_close(soundfont);
        std::cerr << "Could not preallocate the test voice pool\n";
        return 2;
    }

    tsf_set_output(soundfont, TSF_STEREO_INTERLEAVED, 44100, 0.0f);
    if (!tsf_channel_set_bank_preset(soundfont, 0, 0, 95))
    {
        tsf_close(soundfont);
        std::cerr << "Sweep Pad (GM program 95) is missing from the SoundFont\n";
        return 2;
    }

    for (int index = 0; index < 256; ++index)
        tsf_channel_note_on(soundfont, 0, 36 + index % 48, 0.8f);

    if (tsf_active_voice_count(soundfont) != 128)
    {
        tsf_close(soundfont);
        std::cerr << "The test did not fill the preallocated voice pool\n";
        return 1;
    }

    constexpr int newestNote = 96;
    tsf_channel_note_on(soundfont, 0, newestNote, 0.8f);
    bool newestNoteHasVoices = false;
    for (int index = 0; index < soundfont->voiceNum; ++index)
    {
        const auto& voice = soundfont->voices[index];
        if (voice.playingPreset != -1
            && voice.playingChannel == 0
            && voice.playingKey == newestNote)
        {
            newestNoteHasVoices = true;
            break;
        }
    }

    const auto voiceCount = tsf_active_voice_count(soundfont);
    tsf_close(soundfont);
    if (!newestNoteHasVoices || voiceCount > 128)
    {
        std::cerr << "A new pad note was dropped at the fixed voice limit\n";
        return 1;
    }

    std::cout << "Sweep Pad note admitted at the 128-voice limit\n";
    return 0;
}
