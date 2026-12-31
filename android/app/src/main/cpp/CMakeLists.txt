cmake_minimum_required(VERSION 3.22)
project(ragbaar_audio_android VERSION 0.1.0 LANGUAGES CXX)

add_library(ragbaar_audio SHARED
    ragbaar_audio.cpp
    tsf_impl.cpp
)

target_include_directories(ragbaar_audio PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
    ${CMAKE_CURRENT_SOURCE_DIR}/third_party/tinysoundfont
)

find_library(android-lib android)
find_library(log-lib log)

target_link_libraries(ragbaar_audio
    aaudio
    ${android-lib}
    ${log-lib}
)

target_compile_features(ragbaar_audio PRIVATE cxx_std_17)
target_compile_options(ragbaar_audio PRIVATE -Wall -Wextra -O3 -fvisibility=hidden)
