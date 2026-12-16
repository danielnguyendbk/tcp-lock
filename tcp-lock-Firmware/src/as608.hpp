#pragma once

#include <atomic>

#include "board.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

namespace tcp_lock {
class As608 {
public:
    enum class Mode { Enroll, Delete };
    enum class Event { Scan, Scanning, PlaceFinger, LiftFinger, Complete, Fault };
    struct Result {
        Event event;
        uint16_t slot = 0;
        const char* reason = nullptr;
    };

    void start();
    bool begin(Mode mode, uint16_t slot, Millis deadline);
    void cancel() { cancelled_ = true; }
    bool poll(Result& result) const;

private:
    struct Job { Mode mode; uint16_t slot; Millis deadline; };
    QueueHandle_t jobs_ = nullptr, results_ = nullptr;
    std::atomic_bool cancelled_{false};
    void emit(Result result);
    static void worker(void* self);
    const char* execute(const Job& job, uint16_t capacity);
};
}
