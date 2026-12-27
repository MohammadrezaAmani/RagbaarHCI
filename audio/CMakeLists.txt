cmake_minimum_required(VERSION 3.22)
project(RagbaarAudio VERSION 0.1.0 LANGUAGES CXX)

include(CTest)
include(FetchContent)

set(JUCE_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(JUCE_BUILD_EXTRAS OFF CACHE BOOL "" FORCE)

FetchContent_Declare(
    JUCE
    GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
    GIT_TAG 8.0.8
    GIT_SHALLOW TRUE
)
FetchContent_MakeAvailable(JUCE)

add_library(ragbaar_audio STATIC
    src/AudioEngine.cpp
    src/InstrumentManager.cpp
    src/InstrumentPreset.cpp
    src/SoundFontPiano.cpp
    src/Synthesizer.cpp
)
target_include_directories(ragbaar_audio PUBLIC include)
target_include_directories(ragbaar_audio SYSTEM PRIVATE third_party/tinysoundfont)
target_compile_features(ragbaar_audio PUBLIC cxx_std_17)
target_compile_definitions(ragbaar_audio PUBLIC
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
)
target_link_libraries(ragbaar_audio PUBLIC
    juce::juce_audio_basics
    juce::juce_audio_devices
    juce::juce_dsp
    juce::juce_recommended_config_flags
    juce::juce_recommended_warning_flags
)

add_library(ragbaar_audio_bridge SHARED src/AudioBridge.cpp)
set_target_properties(ragbaar_audio_bridge PROPERTIES OUTPUT_NAME "RagbaarAudioBridge")
target_link_libraries(ragbaar_audio_bridge PRIVATE ragbaar_audio)

juce_add_gui_app(ragbaar_audio_demo
    PRODUCT_NAME "Ragbaar Audio Engine Test"
    COMPANY_NAME "Ragbaar"
)
set_target_properties(ragbaar_audio_demo PROPERTIES OUTPUT_NAME "RagbaarAudioDemo")
target_sources(ragbaar_audio_demo PRIVATE
    demo/DemoApplication.cpp
    demo/DemoComponent.cpp
)
target_link_libraries(ragbaar_audio_demo PRIVATE
    ragbaar_audio
    juce::juce_audio_devices
    juce::juce_gui_extra
    juce::juce_recommended_config_flags
    juce::juce_recommended_warning_flags
)
add_custom_command(TARGET ragbaar_audio_demo POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        "${CMAKE_CURRENT_SOURCE_DIR}/../ragbaarhci/assets/audio/FreePats-Upright-Piano-KW.sf2"
        "$<TARGET_FILE_DIR:ragbaar_audio_demo>/FreePats-Upright-Piano-KW.sf2"
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        "${CMAKE_CURRENT_SOURCE_DIR}/../ragbaarhci/assets/audio/TimGM6mb.sf2"
        "$<TARGET_FILE_DIR:ragbaar_audio_demo>/TimGM6mb.sf2"
)

if(BUILD_TESTING)
    add_executable(ragbaar_tsf_voice_test engine-tests/TinySoundFontVoiceStealing.cpp)
    target_include_directories(ragbaar_tsf_voice_test PRIVATE third_party/tinysoundfont)
    target_compile_features(ragbaar_tsf_voice_test PRIVATE cxx_std_17)
    add_test(
        NAME ragbaar_tsf_voice_stealing
        COMMAND ragbaar_tsf_voice_test
            "${CMAKE_CURRENT_SOURCE_DIR}/../ragbaarhci/assets/audio/TimGM6mb.sf2"
    )

    add_executable(ragbaar_instrument_lifecycle_test
        engine-tests/InstrumentManagerLifecycle.cpp
    )
    target_link_libraries(ragbaar_instrument_lifecycle_test PRIVATE ragbaar_audio)
    add_test(NAME ragbaar_instrument_lifecycle COMMAND ragbaar_instrument_lifecycle_test)

    add_executable(ragbaar_audio_preset_test
        engine-tests/AudioEnginePresets.cpp
    )
    target_link_libraries(ragbaar_audio_preset_test PRIVATE ragbaar_audio)
    add_test(
        NAME ragbaar_audio_presets
        COMMAND ragbaar_audio_preset_test
            "${CMAKE_CURRENT_SOURCE_DIR}/../ragbaarhci/assets/audio/FreePats-Upright-Piano-KW.sf2"
            "${CMAKE_CURRENT_SOURCE_DIR}/../ragbaarhci/assets/audio/TimGM6mb.sf2"
    )
endif()
