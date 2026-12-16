#pragma once

#include <array>
#include <string_view>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

namespace tcp_lock {
class Lcd {
public:
    void start();
    void show(std::string_view first, std::string_view second);

private:
    using Frame = std::array<char, 32>;
    Frame last_{};
    QueueHandle_t queue_ = nullptr;
    static void worker(void* self);
};
}
