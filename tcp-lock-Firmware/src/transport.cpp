#include <cstring>

#include "esp_crt_bundle.h"
#include "esp_netif.h"
#include "esp_sntp.h"
#include "esp_wifi.h"

#include "device.hpp"

namespace tcp_lock {
using namespace board;

void Device::wifi_event(void* arg, esp_event_base_t, int32_t, void*) {
    if (static_cast<Device*>(arg)->wifi_allowed_) esp_wifi_connect();
}

void Device::ip_event(void*, esp_event_base_t, int32_t, void*) {
    std::puts("WIFI GOT IP");
}

void Device::transport_begin() {
    if (wifi_started_ || !inbox_ || wifi_ssid_.empty()) return;
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    if (!esp_netif_create_default_wifi_sta()) return;
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_DISCONNECTED, wifi_event, this));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, ip_event, this));
    wifi_config_t wifi{};
    if (wifi_ssid_.size() > sizeof(wifi.sta.ssid) || wifi_password_.size() >= sizeof(wifi.sta.password)) return;
    std::memcpy(wifi.sta.ssid, wifi_ssid_.data(), wifi_ssid_.size());
    std::memcpy(wifi.sta.password, wifi_password_.data(), wifi_password_.size());
    wifi.sta.channel = IsHardware ? 0 : 6;
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi));
    ESP_ERROR_CHECK(esp_wifi_start());
    wifi_started_ = true;
    wifi_started_at_ = mono();
    ESP_ERROR_CHECK(esp_wifi_connect());

    if (broker_ != LocalBroker) {
        esp_sntp_setoperatingmode(SNTP_OPMODE_POLL);
        esp_sntp_setservername(0, "time.google.com");
        esp_sntp_init();
        std::puts("TLS CLOCK WAIT");
    }
    retry_ = mono();
}

void Device::mqtt_begin() {
    connection_ = uuid();
    auto will = envelope();
    put(will.get(), "status", "OFFLINE");
    const auto will_topic = TopicPrefix + "availability";
    const auto will_payload = dump(will.get());
    esp_mqtt_client_config_t cfg{};
    cfg.broker.address.uri = broker_.c_str();
    if (broker_ != LocalBroker) cfg.broker.verification.crt_bundle_attach = esp_crt_bundle_attach;
    cfg.session.last_will.topic = will_topic.c_str();
    cfg.session.last_will.msg = will_payload.c_str();
    cfg.session.last_will.qos = 1;
    cfg.credentials.username = DeviceId;
    cfg.credentials.client_id = connection_.c_str();
    cfg.credentials.authentication.password = password_.c_str();
    cfg.session.protocol_ver = MQTT_PROTOCOL_V_5;
    cfg.session.keepalive = 30;
    cfg.network.timeout_ms = 5000;
    cfg.network.disable_auto_reconnect = true;
    cfg.buffer.size = 4096;
    mqtt_ = esp_mqtt_client_init(&cfg);
    if (!mqtt_) {
        retry_ = mono() + 2000;
        return;
    }
    ESP_ERROR_CHECK(esp_mqtt_client_register_event(mqtt_, MQTT_EVENT_ANY, mqtt_event, this));
    ESP_ERROR_CHECK(esp_mqtt_client_start(mqtt_));
}

void Device::mqtt_event(void* arg, esp_event_base_t, int32_t id, void* data) {
    auto& self = *static_cast<Device*>(arg);
    auto event = static_cast<esp_mqtt_event_handle_t>(data);
    std::unique_ptr<Frame> frame;
    if (id == MQTT_EVENT_CONNECTED) {
        for (const char* suffix : {"clock/response", "policy/sync", "access/response", "command", "events/ack"}) {
            esp_mqtt_client_subscribe(event->client, (std::string(TopicPrefix) + suffix).c_str(), 1);
        }
        self.transport_up_ = true;
        frame = std::make_unique<Frame>(Frame{Frame::Type::Connected, {}, {}});
    } else if (id == MQTT_EVENT_DISCONNECTED) {
        self.transport_up_ = false;
        self.rx_topic_.clear();
        self.rx_.clear();
        frame = std::make_unique<Frame>(Frame{Frame::Type::Disconnected, {}, {}});
    } else if (id == MQTT_EVENT_DATA) {
        if (event->retain || event->total_data_len <= 0 || event->current_data_offset < 0 ||
            event->data_len < 0 || static_cast<size_t>(event->total_data_len) > MAX_PACKET) return;
        if (event->current_data_offset == 0) {
            self.rx_topic_.assign(event->topic, event->topic_len);
            self.rx_.clear();
        }
        if (static_cast<size_t>(event->current_data_offset) != self.rx_.size() ||
            event->data_len > event->total_data_len - event->current_data_offset) return;
        self.rx_.append(event->data, event->data_len);
        if (self.rx_.size() != static_cast<size_t>(event->total_data_len)) return;
        frame = std::make_unique<Frame>(Frame{Frame::Type::Data, std::move(self.rx_topic_), std::move(self.rx_)});
    }
    if (frame) {
        Frame* raw = frame.get();
        if (xQueueSend(self.inbox_, &raw, 0) == pdTRUE) frame.release();
    }
}

Json Device::envelope() const {
    auto body = object();
    cJSON_AddNumberToObject(body.get(), "schema_version", 1);
    put(body.get(), "device_id", DeviceId);
    put(body.get(), "connection_id", connection_);
    if (auto now = clock_.now(mono())) put(body.get(), "timestamp", utc(now));
    return body;
}

bool Device::send(const char* suffix, const cJSON* body) {
    if (!connected_ || !transport_up_ || !wifi_allowed_ || !mqtt_) return false;
    if (std::string_view(suffix) != "clock/request" && !clock_.now(mono())) return false;
    auto bytes = dump(body);
    if (bytes.empty() || bytes.size() > MAX_PACKET) return false;
    return esp_mqtt_client_enqueue(mqtt_, (std::string(TopicPrefix) + suffix).c_str(),
        bytes.c_str(), bytes.size(), 1, 0, true) >= 0;
}

void Device::transport_tick(Millis tick) {
    if (!tls_time_ready_ && broker_ != LocalBroker && sntp_get_sync_status() == SNTP_SYNC_STATUS_COMPLETED) {
        tls_time_ready_ = true;
        std::puts("TLS CLOCK READY");
    }
    if (wifi_allowed_ && retry_ && tick >= retry_ && (broker_ == LocalBroker || tls_time_ready_)) {
        retry_ = 0;
        if (mqtt_) esp_mqtt_client_destroy(mqtt_);
        mqtt_ = nullptr;
        mqtt_begin();
    }
}
}
