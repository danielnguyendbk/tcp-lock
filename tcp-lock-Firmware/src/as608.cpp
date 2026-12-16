#include <algorithm>
#include <cstdio>
#include <initializer_list>

#include "driver/uart.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "as608.hpp"
#include "as608_packet.hpp"

namespace tcp_lock {
namespace {
constexpr uart_port_t Port = UART_NUM_2;
constexpr int Success = 0, NoFinger = 2, NoMatch = 9, Timeout = -1, BadPacket = -2;

Millis now_ms() { return esp_timer_get_time() / 1000; }

int exchange(std::initializer_list<uint8_t> payload, as608::Reply& reply) {
    const auto tx = as608::command(payload.begin(), payload.size());
    uart_flush_input(Port);
    if (uart_write_bytes(Port, tx.bytes.data(), tx.size) != static_cast<int>(tx.size)) return Timeout;
    const auto deadline = now_ms() + 1600;
    while (now_ms() < deadline) {
        uint8_t byte;
        if (uart_read_bytes(Port, &byte, 1, pdMS_TO_TICKS(20)) != 1) continue;
        const auto result = reply.push(byte);
        if (result == as608::Reply::Invalid) return BadPacket;
        if (result == as608::Reply::Complete) return reply.payload()[0];
    }
    return Timeout;
}

int exchange(std::initializer_list<uint8_t> payload) {
    as608::Reply reply;
    return exchange(payload, reply);
}

const char* failure(int code) {
    if (code == Success) return nullptr;
    if (code == Timeout) return "SENSOR_TIMEOUT";
    if (code == BadPacket || code == 1) return "SENSOR_PACKET_ERROR";
    if (code == 0x0a) return "FINGER_MISMATCH";
    return "FINGERPRINT_SENSOR_ERROR";
}

int search(uint16_t capacity, as608::Reply& reply) {
    const auto status = exchange(
        {0x04, 1, 0, 0, static_cast<uint8_t>(capacity >> 8), static_cast<uint8_t>(capacity)}, reply);
    return status == Success && reply.size() != 5 ? BadPacket : status;
}
}

void As608::start() {
    jobs_ = xQueueCreate(1, sizeof(Job));
    results_ = xQueueCreate(12, sizeof(Result));
    if (jobs_ && results_ && xTaskCreate(worker, "as608", 4096, this, 3, nullptr) == pdPASS) return;
    if (jobs_) vQueueDelete(jobs_);
    if (results_) vQueueDelete(results_);
    jobs_ = results_ = nullptr;
}

bool As608::begin(Mode mode, uint16_t slot, Millis deadline) {
    const Job job{mode, slot, deadline};
    cancelled_ = false;
    return jobs_ && xQueueSend(jobs_, &job, 0) == pdTRUE;
}

bool As608::poll(Result& result) const {
    return results_ && xQueueReceive(results_, &result, 0) == pdTRUE;
}

void As608::emit(Result result) {
    xQueueSend(results_, &result, result.event == Event::Complete ? pdMS_TO_TICKS(120) : 0);
}

const char* As608::execute(const Job& job, uint16_t capacity) {
    const auto allowed = [this, &job] { return !cancelled_ && now_ms() + 1700 < job.deadline; };
    if (!job.slot || job.slot >= capacity) return "INVALID_SLOT";
    if (!allowed()) return "ENROLL_TIMEOUT";
    const auto high = static_cast<uint8_t>(job.slot >> 8), low = static_cast<uint8_t>(job.slot);
    as608::Reply index;
    if (const auto code = exchange({0x1f, high}, index); code != Success) return failure(code);
    if (index.size() != 33) return "SENSOR_PACKET_ERROR";
    const bool exists = index.payload()[1 + low / 8] & (1U << (low % 8));
    if (job.mode == Mode::Delete) {
        if (!exists) return nullptr;
        if (!allowed()) return "ENROLL_TIMEOUT";
        return failure(exchange({0x0c, high, low, 0, 1}));
    }
    if (exists) return "DUPLICATE_SLOT";

    const auto wait_finger = [&](bool present) {
        while (allowed()) {
            const auto code = exchange({0x01});
            if (code != Success && code != NoFinger) return code;
            if ((code == Success) == present) return Success;
            vTaskDelay(pdMS_TO_TICKS(180));
        }
        return Timeout;
    };
    emit({Event::PlaceFinger});
    if (const auto code = wait_finger(true); code != Success)
        return allowed() ? failure(code) : "ENROLL_TIMEOUT";
    emit({Event::Scanning});
    if (const auto code = exchange({0x02, 1}); code != Success) return failure(code);
    if (!allowed()) return "ENROLL_TIMEOUT";
    as608::Reply match;
    const auto found = search(capacity, match);
    if (found == Success) return "DUPLICATE_FINGER";
    if (found != NoMatch) return failure(found);
    emit({Event::LiftFinger});
    if (const auto code = wait_finger(false); code != Success)
        return allowed() ? failure(code) : "ENROLL_TIMEOUT";
    emit({Event::PlaceFinger});
    if (const auto code = wait_finger(true); code != Success)
        return allowed() ? failure(code) : "ENROLL_TIMEOUT";
    emit({Event::Scanning});
    if (const auto code = exchange({0x02, 2}); code != Success) return failure(code);
    if (!allowed()) return "ENROLL_TIMEOUT";
    if (const auto code = exchange({0x05}); code != Success) return failure(code);
    if (!allowed()) return "ENROLL_TIMEOUT";
    return failure(exchange({0x06, 1, high, low}));
}

void As608::worker(void* arg) {
    auto& self = *static_cast<As608*>(arg);
    uart_config_t cfg{};
    cfg.baud_rate = 57600;
    cfg.data_bits = UART_DATA_8_BITS;
    cfg.parity = UART_PARITY_DISABLE;
    cfg.stop_bits = UART_STOP_BITS_1;
    cfg.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
    cfg.source_clk = UART_SCLK_DEFAULT;
    const bool initialized = uart_param_config(Port, &cfg) == ESP_OK &&
        uart_set_pin(Port, board::FingerTx, board::FingerRx, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE) == ESP_OK &&
        uart_driver_install(Port, 256, 0, 0, nullptr, 0) == ESP_OK;
    uint16_t capacity = 0;
    bool waiting_release = false;
    if (initialized) vTaskDelay(pdMS_TO_TICKS(250));
    for (;;) {
        if (Job job; xQueueReceive(self.jobs_, &job, 0) == pdTRUE) {
            const auto* reason = capacity ? self.execute(job, capacity) : "SENSOR_OFFLINE";
            self.emit({Event::Complete, job.slot, reason});
            waiting_release = true;
        } else if (!capacity && initialized) {
            as608::Reply params;
            const auto code = exchange({0x0f}, params);
            if (code == Success && params.size() == 17) capacity = as608::word(params.payload() + 5);
            if (capacity) std::printf("AS608 READY capacity=%u\n", static_cast<unsigned>(capacity));
            else {
                self.emit({Event::Fault, 0, code == Success ? "SENSOR_PACKET_ERROR" : failure(code)});
                vTaskDelay(pdMS_TO_TICKS(1400));
            }
        } else if (capacity) {
            auto code = exchange({0x01});
            if (code == NoFinger) waiting_release = false;
            if (code == Success && !waiting_release && !uxQueueMessagesWaiting(self.jobs_)) {
                waiting_release = true;
                self.emit({Event::Scanning});
                code = exchange({0x02, 1});
                if (code == Success) {
                    as608::Reply match;
                    code = search(capacity, match);
                    if (code == Success) self.emit({Event::Scan, as608::word(match.payload() + 1)});
                    if (code == NoMatch) self.emit({Event::Scan});
                }
            }
            if (code < 0 || code == 1) capacity = 0;
            if (code != Success && code != NoFinger && code != NoMatch) {
                self.emit({Event::Fault, 0, failure(code)});
            }
        }
        vTaskDelay(pdMS_TO_TICKS(160));
    }
}
}
