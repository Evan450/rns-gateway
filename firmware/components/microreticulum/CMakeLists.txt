# microreticulum - the Reticulum stack (microReticulum + its libraries) as an ESP-IDF component.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#
# The sources are not in this repo: third_party/fetch.py clones each one at a
# pinned commit and applies our patches. build.py runs it before every build.
# This mirrors upstream's own CMake build (the one our host interop tests use),
# minus the Arduino assumptions.

set(TP "${CMAKE_CURRENT_LIST_DIR}/../../third_party/src")
if(NOT EXISTS "${TP}/microReticulum/src/microReticulum/Reticulum.h")
    message(FATAL_ERROR "microReticulum sources missing: run  python third_party/fetch.py")
endif()

file(GLOB_RECURSE RNS_SRCS "${TP}/microReticulum/src/*.cpp" "${TP}/microReticulum/src/*.c")
file(GLOB CRYPTO_SRCS "${TP}/Crypto/*.cpp")

idf_component_register(
    SRCS ${RNS_SRCS} ${CRYPTO_SRCS} "gw_rns.cpp" "gw_node.cpp" "gw_posix.c"
    INCLUDE_DIRS "include"
    PRIV_INCLUDE_DIRS
        "${TP}/microReticulum/src"
        "${TP}/Crypto"
        "${TP}/MsgPack"
        "${TP}/ArxContainer"
        "${TP}/ArxTypeTraits"
        "${TP}/DebugLog"
        "${TP}/microStore/include"
        "${TP}/ArduinoJson/src"
    REQUIRES gw_core nvs_flash esp_hw_support esp_timer lwip bootloader_support
)

# Crypto picks its entropy source by platform macro. Our patch
# (patches/Crypto/0001) makes ESP_PLATFORM select the hardware RNG
# (esp_random) and an NVS-saved seed. With no source matched, Crypto has NO
# hardware entropy and only says so in a #warning, so that warning is an
# error here: a build must never ship weak keys quietly. (Don't define ESP32
# instead: it also changes AES.h's class layout for Crypto but not for the
# microReticulum code that uses it.)
set_source_files_properties(${CRYPTO_SRCS} PROPERTIES COMPILE_OPTIONS "-Werror=cpp")

# Log levels compiled in. Upstream warns when they're left to default, and
# ESP-IDF makes that warning fatal; INFO keeps the binary smaller than VERBOSE.
target_compile_definitions(${COMPONENT_LIB} PRIVATE
    RNS_LOG_LEVEL=RNS_LOG_LEVEL_INFO DEBUGLOG_DEFAULT_LOG_LEVEL_WARN)

# microReticulum's bundled TLSF allocator is renamed so it can't collide with
# (or silently bind to) ESP-IDF's heap TLSF. See tlsf_rename.h.
target_compile_options(${COMPONENT_LIB} PRIVATE
    "-include${CMAKE_CURRENT_LIST_DIR}/tlsf_rename.h")

# Upstream code the ESP-IDF compiler warns about, reviewed 2026-12-09:
# - parentheses: Link.cpp "a + b & mask" parses as Python's original does;
# - unused-result: Packet.cpp's debug dump drops one string (cosmetic);
# - implicit-fallthrough: heatshrink's state machine falls through by design.
target_compile_options(${COMPONENT_LIB} PRIVATE
    -Wno-missing-field-initializers -Wno-format -Wno-unused-parameter
    -Wno-unused-variable -Wno-unused-but-set-variable -Wno-sign-compare
    -Wno-parentheses -Wno-error=unused-result -Wno-implicit-fallthrough
    -Wno-error=deprecated-declarations)
