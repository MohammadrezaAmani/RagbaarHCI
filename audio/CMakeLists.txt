cmake_minimum_required(VERSION 3.22)
project(RagbaarAudio VERSION 0.1.0 LANGUAGES CXX)

# The static engine is linked into the shared bridge, so it must be PIC
# (required for .so/.dylib on Linux/macOS; harmless on MSVC).
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
# Keep the bridge RUNPATH clean: only $ORIGIN/@loader_path, never the
# build machine's link directories.
set(CMAKE_BUILD_RPATH_USE_ORIGIN ON)

include(CTest)
include(FetchContent)

set(JUCE_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(JUCE_BUILD_EXTRAS OFF CACHE BOOL "" FORCE)

# The standalone GUI demo needs desktop window-system dev libraries (X11 on
# Linux, Cocoa on macOS, Win32 on Windows). It is optional: only the shared
# bridge library below is required by the desktop application.
option(RAGBAAR_BUILD_DEMO "Build the standalone Ragbaar audio demo application" OFF)

FetchContent_Declare(
    JUCE
    GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
    GIT_TAG 8.0.8
    GIT_SHALLOW TRUE
    # Point this at a local JUCE checkout to build without network access:
    #   cmake -S audio -B audio/build-linux -DFETCHCONTENT_SOURCE_DIR_JUCE=/path/to/JUCE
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

# Keep the shipped bridge self-contained next to any bundled runtime
# dependencies (for example libasound.so.2 in the portable Linux build).
if(APPLE)
    set_target_properties(ragbaar_audio_bridge PROPERTIES
        BUILD_WITH_INSTALL_RPATH ON
        INSTALL_RPATH "@loader_path"
    )
elseif(UNIX)
    set_target_properties(ragbaar_audio_bridge PROPERTIES
        BUILD_WITH_INSTALL_RPATH ON
        INSTALL_RPATH "$ORIGIN"
    )
endif()

if(RAGBAAR_BUILD_DEMO)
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
endif()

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
