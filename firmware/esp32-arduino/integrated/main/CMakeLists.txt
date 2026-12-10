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
    SRCS "app.cpp" "access.cpp" "embedded.cpp" "provision.cpp" "codec.cpp"
         "${transport}/iot_clock.cpp" "${transport}/iot_wire.cpp"
         "${transport}/iot_client.cpp" "${transport}/iot_telemetry.cpp"
         "${vendor}/adafruit/Adafruit_Fingerprint.cpp" "${vendor}/lcd/LiquidCrystal_I2C.cpp"
         ${servo_src} ${keypad_src}
    INCLUDE_DIRS "." "${transport}" "${vendor}/adafruit" "${vendor}/servo/src"
                 "${vendor}/keypad/src" "${vendor}/lcd"
    PRIV_REQUIRES mqtt mbedtls esp_timer esp_hw_support esp_driver_gpio json nvs_flash
)
target_compile_features(${COMPONENT_LIB} PRIVATE cxx_std_20)
