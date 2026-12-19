#pragma once
#include <cstddef>
#include <cstdint>
using byte = unsigned char;
using boolean = bool;
constexpr int LOW=0, HIGH=1, INPUT=0, OUTPUT=1;
#define INPUT_PULLUP 2
#define bitRead(value, bit) (((value) >> (bit)) & 1UL)
#define bitWrite(value, bit, bitvalue) ((bitvalue) ? ((value) |= (1UL << (bit))) : ((value) &= ~(1UL << (bit))))
void pinMode(byte, byte);
void digitalWrite(byte, int);
int digitalRead(byte);
unsigned long millis();
struct SerialMock {
    void println(const char *) {}
    template<class... Args> void printf(const char *, Args...) {}
};
inline SerialMock Serial;
using QueueHandle_t = void *;
constexpr int pdTRUE=1, pdFALSE=0, pdPASS=1;
constexpr unsigned pdMS_TO_TICKS(unsigned ms) { return ms; }
QueueHandle_t xQueueCreate(unsigned, unsigned);
int xQueueSend(QueueHandle_t, const void *, unsigned);
int xQueueReceive(QueueHandle_t, void *, unsigned);
int xQueueReset(QueueHandle_t);
int xTaskCreate(void (*)(void *), const char *, unsigned, void *, int, void *);
void vTaskDelay(unsigned);
uint32_t getCpuFrequencyMhz();
bool setCpuFrequencyMhz(uint32_t);
