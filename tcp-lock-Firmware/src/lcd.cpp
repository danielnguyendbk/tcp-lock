#include <algorithm>

#include "driver/i2c_master.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "board.hpp"
#include "lcd.hpp"

namespace tcp_lock {
namespace {
class Display {
    i2c_master_dev_handle_t device_ = nullptr;

    bool nibble(uint8_t value, bool data) const {
        const auto bits = static_cast<uint8_t>((value << 4) | 0x08 | data);
        const uint8_t pulse[] = {bits, static_cast<uint8_t>(bits | 4), bits};
        return i2c_master_transmit(device_, pulse, sizeof(pulse), 100) == ESP_OK;
    }

public:
    bool write(uint8_t value, bool data = false) const {
        const auto hi = static_cast<uint8_t>(((value >> 4) << 4) | 0x08 | data);
        const auto lo = static_cast<uint8_t>(((value & 15) << 4) | 0x08 | data);
        const uint8_t pulse[] = {
            hi, static_cast<uint8_t>(hi | 4), hi,
            lo, static_cast<uint8_t>(lo | 4), lo,
        };
        return i2c_master_transmit(device_, pulse, sizeof(pulse), 100) == ESP_OK;
    }

    bool attach(i2c_master_bus_handle_t bus) {
        if (!device_) {
            i2c_device_config_t cfg{};
            cfg.dev_addr_length = I2C_ADDR_BIT_LEN_7;
            cfg.device_address = board::LcdAddress;
            cfg.scl_speed_hz = 100000;
            if (i2c_master_bus_add_device(bus, &cfg, &device_) != ESP_OK) return false;
        }
        if (!nibble(3, false)) return false;
        vTaskDelay(pdMS_TO_TICKS(20));
        if (!nibble(3, false)) return false;
        vTaskDelay(pdMS_TO_TICKS(20));
        return nibble(3, false) && nibble(2, false) && write(0x28) && write(0x0c) && write(0x06);
    }

    bool show(const std::array<char, 32>& frame) const {
        for (int i = 0; i < 32; ++i) {
            if (i % 16 == 0 && !write(i ? 0xc0 : 0x80)) return false;
            if (!write(frame[i], true)) return false;
        }
        return true;
    }
};
}

void Lcd::start() {
    queue_ = xQueueCreate(1, sizeof(Frame));
    if (queue_ && xTaskCreate(worker, "lcd", 3072, this, 2, nullptr) != pdPASS) {
        vQueueDelete(queue_);
        queue_ = nullptr;
    }
}

void Lcd::show(std::string_view first, std::string_view second) {
    Frame frame;
    frame.fill(' ');
    std::copy_n(first.begin(), std::min<size_t>(16, first.size()), frame.begin());
    std::copy_n(second.begin(), std::min<size_t>(16, second.size()), frame.begin() + 16);
    if (!queue_ || frame == last_) return;
    last_ = frame;
    xQueueOverwrite(queue_, &frame);
}

void Lcd::worker(void* arg) {
    auto& self = *static_cast<Lcd*>(arg);
    i2c_master_bus_config_t cfg{};
    cfg.i2c_port = I2C_NUM_0;
    cfg.sda_io_num = board::LcdSda;
    cfg.scl_io_num = board::LcdScl;
    cfg.clk_source = I2C_CLK_SRC_DEFAULT;
    cfg.glitch_ignore_cnt = 7;
    cfg.flags.enable_internal_pullup = !board::IsHardware;
    i2c_master_bus_handle_t bus = nullptr;
    if (i2c_new_master_bus(&cfg, &bus) != ESP_OK) {
        vTaskDelete(nullptr);
        return;
    }
    Display lcd;
    Frame frame;
    bool initialized = false;
    for (;;) {
        xQueueReceive(self.queue_, &frame, portMAX_DELAY);
        while ((!initialized && !(initialized = lcd.attach(bus))) || !lcd.show(frame)) {
            initialized = false;
            vTaskDelay(pdMS_TO_TICKS(1000));
            xQueueReceive(self.queue_, &frame, 0);
        }
    }
}
}
