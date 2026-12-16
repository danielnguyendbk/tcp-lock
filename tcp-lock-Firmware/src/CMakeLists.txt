idf_component_register(
    SRCS "main.cpp" "hardware.cpp" "transport.cpp" "lcd.cpp" "as608.cpp"
    INCLUDE_DIRS "../include"
    REQUIRES driver esp_driver_i2c esp_driver_uart esp_event esp_netif esp_timer esp_wifi json lwip mbedtls mqtt nvs_flash
)
