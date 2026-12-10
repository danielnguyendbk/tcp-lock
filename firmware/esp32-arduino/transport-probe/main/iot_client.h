#pragma once

#include <atomic>
#include <mutex>
#include <mqtt_client.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

#include "iot_buffer.h"
#include "iot_clock.h"
#include "iot_config.h"

namespace tcp_lock {

struct Message {
    std::string suffix;
    std::string payload;
};

// All public operations run in one communications task. MQTT callbacks only queue events.
class Client {
public:
    enum class State { stopped, backoff, wifi, waiting_for_utc, connecting, subscribing, clock, ready };
    enum class Fault { none, configuration, wifi, bootstrap, mqtt, tls, suback, clock, queue };

    ~Client();
    bool begin(Config config);
    void stop();
    void service();
    State state() const { return owned() ? state_ : State::stopped; }
    Fault fault() const { return fault_.load(); }
    // Callback-safe read by the hardware owner immediately before accepting an online intent.
    bool interrupted() const { return failed_.load() || !session_alive_.load(); }
    bool policy_drop() const { return policy_drop_.load(); }
    bool take_policy_drop() { return policy_drop_.exchange(false); }
    std::optional<SessionView> session() const;
    std::optional<ClockEstimate> clock() const;
    bool publish(std::string_view suffix, std::string_view envelope, unsigned expiry_seconds);
    bool receive(Message& message);

private:
    struct Event {
        esp_mqtt_event_id_t kind = MQTT_EVENT_ANY;
        int id = 0;
        Message message;
        std::int64_t received_us = 0;
    };

    static void callback(void* context, esp_event_base_t, int32_t, void* data);
    void on_event(const esp_mqtt_event_t& event);
    bool start_mqtt();
    void abandon(std::int64_t now);
    void close_mqtt();
    bool handle(Event& event, std::int64_t now);
    bool ask_clock(std::int64_t now);
    bool enqueue(std::string_view suffix, std::string_view json, unsigned expiry);
    bool fresh(std::string_view json) const;
    bool owned() const { return owner_.load() == xTaskGetCurrentTaskHandle(); }

    Config config_;
    State state_ = State::stopped;
    esp_mqtt_client_handle_t mqtt_ = nullptr;
    std::string prefix_;
    std::string session_;
    std::string nonce_;
    Clock clock_;
    std::int64_t tls_utc_ = 0, tls_at_ = 0, tls_uncertainty_ = 0;
    std::int64_t deadline_ = 0;
    std::int64_t retry_at_ = 0;
    unsigned backoff_ms_ = 1000;
    std::array<int, 6> subacks_{};
    std::atomic<TaskHandle_t> owner_{nullptr};
    std::atomic<esp_mqtt_client_handle_t> callback_client_{nullptr};
    std::atomic<Fault> fault_{Fault::none};
    std::atomic<bool> failed_{false};
    std::atomic<bool> session_alive_{false};
    std::atomic<bool> policy_drop_{false};
    std::mutex mutex_;
    FragmentBuffer<wire_limit> fragments_;
    std::string incoming_suffix_;
    BoundedQueue<Event, 8, 16'384> events_;
    BoundedQueue<Message, 4, 16'384> received_;
};

}  // namespace tcp_lock
