set(transport "${CMAKE_CURRENT_LIST_DIR}/../../transport-probe/main")
set(vendor "${CMAKE_CURRENT_LIST_DIR}/../build/vendor" CACHE PATH "Verified Arduino Library Manager packages")
foreach(package adafruit servo keypad lcd)
    if(NOT EXISTS "${vendor}/${package}/.archive-sha256")
        message(FATAL_ERROR "Missing verified TV3 package: ${package}")
    endif()
endforeach()
file(GLOB servo_src "${vendor}/servo/src/*.cpp")
file(GLOB keypad_src "${vendor}/keypad/src/*.cpp")
idf_component_register(
    SRCS "local_app.cpp" "edge.cpp" "embedded.cpp" "provision.cpp" "codec.cpp" "network_diagnostics.cpp"
         "${transport}/iot_clock.cpp" "${transport}/iot_wire.cpp"
         "${transport}/iot_client.cpp" "${transport}/iot_telemetry.cpp"
         "${vendor}/adafruit/Adafruit_Fingerprint.cpp" "${vendor}/lcd/LiquidCrystal_I2C.cpp"
         ${servo_src} ${keypad_src}
    INCLUDE_DIRS "." "${transport}" "${vendor}/adafruit" "${vendor}/servo/src"
                 "${vendor}/keypad/src" "${vendor}/lcd"
    PRIV_REQUIRES mqtt mbedtls esp_timer esp_hw_support esp_driver_gpio json nvs_flash
)
target_compile_features(${COMPONENT_LIB} PRIVATE cxx_std_20)
# PIN KDF must meet the local response target while retaining 100,000 rounds.
# Optimize only its translation unit and the SDK SHA implementation it calls.
set_source_files_properties(edge.cpp PROPERTIES COMPILE_OPTIONS "-O3")
if(CONFIG_IDF_TARGET_ESP32 AND CONFIG_MBEDTLS_HARDWARE_SHA)
    set_property(SOURCE "$ENV{IDF_PATH}/components/mbedtls/port/sha/parallel_engine/esp_sha256.c"
        TARGET_DIRECTORY mbedcrypto APPEND PROPERTY COMPILE_OPTIONS -O3 -funroll-loops)
endif()
