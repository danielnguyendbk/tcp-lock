#pragma once

#include <atomic>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "mqtt_client.h"

#include "board.hpp"
#include "wire.hpp"
#include "as608.hpp"
#include "lcd.hpp"

namespace tcp_lock {

inline const std::string TopicPrefix = std::string("iot/v1/devices/") + board::DeviceId + "/";

struct Frame {
    enum class Type { Connected, Disconnected, Data };
    Type type;
    std::string topic;
    std::string payload;
};

class Device {
public:
    void start();
    void run();

private:
    Storage storage_;
    Json queue_ = array(), receipts_ = array(), policy_ = json(nullptr);
    bool queue_ok_ = true, receipts_ok_ = true, connected_ = false, policy_active_ = false, enroll_ok_ = true;
    std::atomic_bool wifi_allowed_{true};
    Clock clock_;
    Actuator motor_;
    Button reed_, exit_, buttons_[3];
    Lcd lcd_;
    As608 fingerprint_;
    std::string fingerprint_job_;
    std::string_view display_notice_;
    Millis notice_until_ = 0, fingerprint_deadline_ = 0, wifi_started_at_ = 0;
    bool held_alarm_ = false;
    Millis opened_ = 0, retry_ = 0;
    std::atomic_bool transport_up_{false};
    bool wifi_started_ = false, tls_time_ready_ = false;
    std::string broker_ = board::LocalBroker;
    std::string wifi_ssid_ = board::IsHardware ? "" : "Wokwi-GUEST";
    std::string wifi_password_;
    QueueHandle_t inbox_ = nullptr;
    esp_mqtt_client_handle_t mqtt_ = nullptr;
    std::string rx_topic_, rx_, password_, key_, connection_, nonce_, pending_, serial_;
    std::string pin_buf_;
    Millis uncertainty_ = 0, challenge_ = 0, heartbeat_ = 0, applied_ = 0, sync_ = 0, request_deadline_ = 0;
    Millis cooldown_until_ = 0, buzzer_until_ = 0, pin_activity_ = 0, keypad_since_ = 0;
    int pending_slot_ = 0;
    bool pending_is_pin_ = false;
    char keypad_candidate_ = 0, keypad_stable_ = 0;
    std::vector<Millis> failures_;

    void io_begin();
    void io_tick(Millis tick);
    char scan_keypad();
    void on_key(char key, Millis now);
    void grant(Millis tick);
    void render_actuator();
    void alarm(Millis tick);
    void display_tick(Millis tick);
    void notice(std::string_view text, Millis duration = 2000);
    void fingerprint_tick(Millis tick);
    void command_ack(const std::string& id, const char* status, const char* reason = nullptr);
    bool configure_wifi(std::string_view values);
    void egress(Millis tick);
    bool persist_event(Json item);
    void mqtt_begin();
    void buzz(Millis tick, Millis cooldown);
    void signal(const char* topic);
    void transport_begin();
    void transport_tick(Millis tick);
    void poll_serial();
    void scan(int slot);
    void submit_pin(std::string_view pin);
    void cancel_scan();
    void receive(Frame& frame);
    void clock_response(const cJSON* body);
    void policy_response(const cJSON* body);
    void access_response(const cJSON* body);
    void command(const cJSON* body);
    void queue_ack(const cJSON* body);
    bool persist_scan(const std::string& id, int slot, Millis at, int version,
                      std::string_view reason, std::string_view actor, bool is_pin = false);
    bool remember(const std::string& id, Millis expires, Millis now);
    bool live() const;
    Json envelope() const;
    bool send(const char* topic, const cJSON* body);
    static void mqtt_event(void* arg, esp_event_base_t, int32_t id, void* data);
    static void wifi_event(void* arg, esp_event_base_t, int32_t, void*);
    static void ip_event(void*, esp_event_base_t, int32_t, void*);
};

}
