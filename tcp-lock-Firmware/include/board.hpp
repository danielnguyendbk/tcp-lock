#pragma once

#include "driver/gpio.h"
#include "edge.hpp"

namespace tcp_lock::board {
#if defined(TCP_LOCK_HARDWARE)
inline constexpr bool IsHardware = true;
inline constexpr char DeviceId[] = "ESP32-AS608";
#else
inline constexpr bool IsHardware = false;
inline constexpr char DeviceId[] = "SIM-WOKWI";
#endif
#if defined(TCP_LOCK_WOKWI_MOCK)
inline constexpr bool MockFingerprint = true;
inline constexpr char Firmware[] = "wokwi-esp32/1.2";
#elif defined(TCP_LOCK_HARDWARE)
inline constexpr bool MockFingerprint = false;
inline constexpr char Firmware[] = "as608-esp32/1.2";
#else
inline constexpr bool MockFingerprint = false;
inline constexpr char Firmware[] = "wokwi-esp32/as608-1.2";
#endif
inline constexpr char LocalBroker[] = "mqtt://host.wokwi.internal:18886";
inline constexpr gpio_num_t Reed = GPIO_NUM_27;
inline constexpr gpio_num_t Exit = GPIO_NUM_23;
inline constexpr gpio_num_t Servo = GPIO_NUM_18;
inline constexpr gpio_num_t Buzzer = GPIO_NUM_26;
inline constexpr gpio_num_t LockedLed = GPIO_NUM_19;
inline constexpr gpio_num_t UnlockedLed = GPIO_NUM_25;
inline constexpr gpio_num_t ScanPins[] = {GPIO_NUM_32, GPIO_NUM_33, GPIO_NUM_14};
inline constexpr gpio_num_t KeypadRows[] = {GPIO_NUM_4, GPIO_NUM_5, GPIO_NUM_15, GPIO_NUM_2};
inline constexpr gpio_num_t KeypadCols[] = {GPIO_NUM_32, GPIO_NUM_33, GPIO_NUM_14, GPIO_NUM_13};
inline constexpr char KeypadMap[4][4] = {
    {'1', '2', '3', 'A'},
    {'4', '5', '6', 'B'},
    {'7', '8', '9', 'C'},
    {'*', '0', '#', 'D'},
};
inline constexpr gpio_num_t FingerRx = GPIO_NUM_16;
inline constexpr gpio_num_t FingerTx = GPIO_NUM_17;
inline constexpr gpio_num_t LcdSda = GPIO_NUM_21;
inline constexpr gpio_num_t LcdScl = GPIO_NUM_22;
inline constexpr unsigned LcdAddress = 0x27;
inline constexpr int ScanIds[] = {12, 13, 0};
inline constexpr Millis AutoLockMs = 5000;
inline constexpr Millis DoorOpenMs = 20000;
}
