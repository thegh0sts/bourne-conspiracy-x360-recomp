# tbc - ReXGlue Recompiled Project
#
# SDK boilerplate lives in generated/rexglue.cmake.

cmake_minimum_required(VERSION 3.25)
# The release number. Shown in the log's first line (version_log.cpp); keep it the same as VERSION in
# installer/tbc_launcher.py.
project(tbc VERSION 0.4.4 LANGUAGES CXX)
# The release name, which can carry a suffix CMake's VERSION can't (0.2.4-1).
set(TBC_RELEASE "0.4.4")

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# The game's edition (the disc it's built for: editions/README.md), picked from default.xex. Before rexglue.cmake:
# it says which manifest codegen runs on.
include(cmake/edition.cmake)
tbc_edition_setup(sp tbc_manifest.toml)

include(generated/rexglue.cmake)

# Sources
set(TBC_SOURCES
    src/main.cpp
    src/gpu_preload.cpp
    src/fps_unlock.cpp
    src/frame_pacing.cpp
    src/fps_overlay.cpp
    src/crash_win.cpp
    src/gpu_lost.cpp
    src/aftermath.cpp
    src/gpu_wait_hook.cpp
    src/display_refresh.cpp
    src/debug_tools.cpp
    src/prompt_trace.cpp
    src/keyboard_prompts.cpp
    src/input_trace.cpp
    src/version_log.cpp
    src/script_trace.cpp
    src/scripted_moves.cpp
    src/audio_options.cpp
    src/discord_presence.cpp
    src/msaa.cpp
    src/ultrawide.cpp
    src/qte.cpp
    src/n1_probe.cpp
    src/scene_feed.cpp
    src/hybrid.cpp
    src/glyph_probe.cpp
    src/mouse_look.cpp
    src/key_glyphs.cpp
    src/achievement_list.cpp
    src/vibration.cpp
    src/menu_quit.cpp
    src/kbm_config.cpp
    src/kbm_move.cpp
    src/input_mode.cpp
    src/osd.cpp
    src/cheats.cpp
)
# Another edition than the original: its copies of the sources, with its addresses.
tbc_edition_sources(TBC_SOURCES)

if(WIN32)
    add_executable(tbc WIN32 ${TBC_SOURCES})
else()
    add_executable(tbc ${TBC_SOURCES})
endif()

# AMD FidelityFX runtime DLL (amd_fidelityfx_dx12*.dll, 5 MB). With SDK patch 0020 the runtime
# delay-loads it and only present_effect=fsr2/fsr3 (not offered by the launcher) would use it, falling
# back to fsr without it; fsr and cas are the SDK's own shaders. So it's left out of the game folder,
# and copies left there by earlier builds are removed (GitHub issue 24). An older SDK imports it at
# start-up: then it's still copied. The stock SDK download doesn't have it at all.
# The SDK's bin folder (its DLLs: FidelityFX below, the native renderer further down). Set for every SDK: it was set
# only on the older-SDK branch below, so builds with SDK patch 0020 didn't copy the native renderer (the installer
# copied it afterwards; a developer build failed with "Failed to load GPU plugin 'native'").
get_filename_component(TBC_SDK_BIN "${rexglue_DIR}/../../../bin" ABSOLUTE)
file(STRINGS "${rexglue_DIR}/rexglue_helpers.cmake" TBC_FFX_OPTIONAL REGEX "REXGLUE_COPY_FIDELITYFX")
if(TBC_FFX_OPTIONAL)
    set(REXGLUE_COPY_FIDELITYFX OFF)
endif()

# No GPU plugin staged by the SDK: the game uses only the native renderer, copied beside tbc.exe below
# (the SDK is built without its Xenos plugin, tools\sdk-patches\0018).
rexglue_setup_target(tbc)
target_compile_definitions(tbc PRIVATE TBC_VERSION="${TBC_RELEASE}")
tbc_edition_include_dirs(tbc)

if(WIN32 AND TBC_FFX_OPTIONAL)
    # Leftovers of earlier builds in the game folder: the FidelityFX DLLs, and the Xenos plugin (0.3.8).
    add_custom_command(TARGET tbc POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E rm -f
            $<TARGET_FILE_DIR:tbc>/amd_fidelityfx_dx12.dll
            $<TARGET_FILE_DIR:tbc>/amd_fidelityfx_dx12drel.dll
            $<TARGET_FILE_DIR:tbc>/rexgpu-xenos.dll
            $<TARGET_FILE_DIR:tbc>/rexgpu-xenosrd.dll
        COMMENT "Removing unused DLLs from earlier builds")
elseif(WIN32)
    file(GLOB TBC_FFX_DLLS "${TBC_SDK_BIN}/amd_fidelityfx_dx12*.dll")
    if(TBC_FFX_DLLS)
        add_custom_command(TARGET tbc POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different ${TBC_FFX_DLLS} $<TARGET_FILE_DIR:tbc>
            COMMENT "Copying FidelityFX runtime")
    endif()
endif()

# Skullburglar's native renderer plugin (--gpu_plugin=native), when the SDK was built with it
# (tools/build_native.bat). Checked when the build runs, so building the plugin later needs no
# reconfigure. The copy script is written into the build folder, so the installer's copy of the
# project (src and CMakeLists only, no native-plugin/) builds too.
file(WRITE ${CMAKE_BINARY_DIR}/copy_if_exists.cmake
    "if(EXISTS \"\${SRC}\")\n  file(COPY \"\${SRC}\" DESTINATION \"\${DST}\")\nendif()\n")
if(WIN32)
    set(TBC_NATIVE_PLUGIN "${TBC_SDK_BIN}/rexgpu-native$<$<CONFIG:RelWithDebInfo>:rd>$<$<CONFIG:Debug>:d>.dll")
else()
    # Linux: shared libraries are installed to the SDK's lib/ (librexgpu-native[rd].so).
    get_filename_component(TBC_SDK_LIB "${rexglue_DIR}/../.." ABSOLUTE)
    set(TBC_NATIVE_PLUGIN "${TBC_SDK_LIB}/librexgpu-native$<$<CONFIG:RelWithDebInfo>:rd>$<$<CONFIG:Debug>:d>.so")
endif()
add_custom_command(TARGET tbc POST_BUILD
    COMMAND ${CMAKE_COMMAND}
        "-DSRC=${TBC_NATIVE_PLUGIN}"
        "-DDST=$<TARGET_FILE_DIR:tbc>"
        -P ${CMAKE_BINARY_DIR}/copy_if_exists.cmake
    VERBATIM)
# NVIDIA Nsight Aftermath (src/aftermath.cpp: GPU crash dumps with Graphics crash checks on), when the SDK bundle
# has it in bin/ (installer/build_installer.bat puts it there). NVIDIA's DLL, never in this repository.
if(WIN32)
    add_custom_command(TARGET tbc POST_BUILD
        COMMAND ${CMAKE_COMMAND}
            "-DSRC=${TBC_SDK_BIN}/GFSDK_Aftermath_Lib.x64.dll"
            "-DDST=$<TARGET_FILE_DIR:tbc>"
            -P ${CMAKE_BINARY_DIR}/copy_if_exists.cmake
        VERBATIM)
endif()

# Linux: the game finds its shared libraries next to itself (the SDK sets the RPATH to $ORIGIN),
# but the SDK's setup only copies them there on Windows and macOS. Copy the runtime (and Tracy,
# when the SDK has it as a shared library) next to tbc, as on Windows.
if(UNIX AND NOT APPLE)
    foreach(_tbc_lib rex::runtime rexruntime rex::TracyClient TracyClient)
        if(TARGET ${_tbc_lib})
            add_custom_command(TARGET tbc POST_BUILD
                COMMAND ${CMAKE_COMMAND} -E copy_if_different $<TARGET_FILE:${_tbc_lib}> $<TARGET_FILE_DIR:tbc>
                VERBATIM)
        endif()
    endforeach()
endif()

# Key glyphs (assets/keys/*.png, key_glyphs.cpp) go beside the game as keys/.
if(EXISTS "${CMAKE_SOURCE_DIR}/assets/keys")
    add_custom_command(TARGET tbc POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_directory "${CMAKE_SOURCE_DIR}/assets/keys" "$<TARGET_FILE_DIR:tbc>/keys")
endif()
# PlayStation button images (assets/ps/*.png, key_glyphs.cpp's pad prompts) go beside it as ps/.
if(EXISTS "${CMAKE_SOURCE_DIR}/assets/ps")
    add_custom_command(TARGET tbc POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_directory "${CMAKE_SOURCE_DIR}/assets/ps" "$<TARGET_FILE_DIR:tbc>/ps")
endif()
# Shipped shader refs (assets/pipelines/565507D4.refs, tools/shader_refs/make_refs.bat) go beside it as pipelines/:
# the native renderer rebuilds those shaders and pipelines from the player's own disc files at the first start.
# An edition with its own shader refs (editions/<name>/565507D4.refs) gets those instead.
if(EXISTS "${CMAKE_SOURCE_DIR}/assets/pipelines")
    tbc_edition_refs_command(TBC_EDITION_REFS "$<TARGET_FILE_DIR:tbc>/pipelines")
    add_custom_command(TARGET tbc POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_directory "${CMAKE_SOURCE_DIR}/assets/pipelines" "$<TARGET_FILE_DIR:tbc>/pipelines"
        ${TBC_EDITION_REFS})
endif()
