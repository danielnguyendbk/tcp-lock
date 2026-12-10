if(TCP_LOCK_RUNTIME)
    set(entry runtime.cpp)
else()
    set(entry probe.cpp)
endif()
idf_component_register(
    SRCS "${entry}" "iot_clock.cpp" "iot_wire.cpp" "iot_client.cpp" "iot_telemetry.cpp"
    INCLUDE_DIRS "."
    PRIV_REQUIRES mqtt mbedtls esp_timer esp_hw_support json
)
target_compile_features(${COMPONENT_LIB} PRIVATE cxx_std_20)
