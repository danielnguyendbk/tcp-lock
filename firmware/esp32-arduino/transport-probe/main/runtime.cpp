#include <Arduino.h>
#include <cJSON.h>
#include <esp_timer.h>
#include <memory>

#include "iot_client.h"
#include "iot_telemetry.h"

namespace {

using tcp_lock::Client;
constexpr auto version = "m5.5a-runtime";
constexpr std::size_t frame_limit = 12'288;
constexpr std::int64_t provisioning_window = 120'000'000;
constexpr std::int64_t bootstrap_lifetime = 1'800'000'000;
Client client;
tcp_lock::Telemetry telemetry;
std::string input;
std::int64_t provisioned_at = 0;
std::int64_t provisioned_utc = 0;
std::int64_t receive_until = 0;
bool receiving = true;
bool overflow = false;

std::optional<std::int64_t> bootstrap() {
    const auto age = esp_timer_get_time() - provisioned_at;
    if (!provisioned_utc || age < 0 || age >= bootstrap_lifetime) return std::nullopt;
    return provisioned_utc + age;
}

std::string text(cJSON* json, const char* key) {
    const auto* field = cJSON_GetObjectItemCaseSensitive(json, key);
    return cJSON_IsString(field) ? field->valuestring : "";
}

bool provision() {
    if (input.find('\0') != input.npos || input.find("\\u0000") != input.npos) return false;
    const std::unique_ptr<cJSON, decltype(&cJSON_Delete)> json(
        cJSON_ParseWithLengthOpts(input.c_str(), input.size() + 1, nullptr, true), cJSON_Delete);
    if (!cJSON_IsObject(json.get()) || cJSON_GetArraySize(json.get()) != 9) return false;
    const auto* port = cJSON_GetObjectItemCaseSensitive(json.get(), "port");
    const auto* wifi_password = cJSON_GetObjectItemCaseSensitive(json.get(), "wifi_password");
    if (!cJSON_IsNumber(port) || port->valueint != port->valuedouble || port->valueint < 1 ||
        port->valueint > 65535 || !cJSON_IsString(wifi_password)) return false;
    const auto utc = tcp_lock::parse_wire_utc(text(json.get(), "utc"));
    if (!utc) return false;
    tcp_lock::Config config;
    config.device_id = text(json.get(), "device_id");
    if (config.device_id != "ESP32-001") return false;
    config.wifi_ssid = text(json.get(), "ssid");
    config.wifi_password = wifi_password->valuestring;
    config.broker_host = text(json.get(), "host");
    config.broker_port = static_cast<std::uint16_t>(port->valueint);
    config.device_password = text(json.get(), "mqtt_password");
    config.signing_key = text(json.get(), "signing_key");
    config.ca_pem = text(json.get(), "ca_pem");
    config.firmware_version = version;
    config.payload_limit = 4096;
    config.bootstrap_utc = bootstrap;
    provisioned_utc = *utc;
    provisioned_at = esp_timer_get_time();
    return client.begin(std::move(config));
}

void read_usb() {
    if (esp_timer_get_time() >= receive_until) {
        receiving = false;
        input.clear();
        Serial.println("PROVISIONING_TIMEOUT");
        return;
    }
    // Bound UART work per poll. There is no echo, even on malformed input.
    for (unsigned i = 0; i < 256 && Serial.available(); ++i) {
        const auto ch = Serial.read();
        if (ch < 0) break;
        if (ch == '\n') {
            receiving = false;
            const auto accepted = !overflow && provision();
            input.clear();
            Serial.println(accepted ? "PROVISIONING_ACCEPTED" : "PROVISIONING_REJECTED");
            return;
        }
        if (ch == '\r') continue;
        if (input.size() >= frame_limit) overflow = true;
        if (!overflow) input += static_cast<char>(ch);
    }
}

constexpr const char* states[] = {
    "STOPPED", "BACKOFF", "WIFI", "WAITING_FOR_UTC", "CONNECTING", "SUBSCRIBING", "CLOCK", "READY"
};
constexpr const char* faults[] = {
    "NONE", "CONFIGURATION", "WIFI", "BOOTSTRAP", "MQTT", "TLS", "SUBACK", "CLOCK", "QUEUE"
};

}  // namespace

void setup() {
    Serial.setRxBufferSize(2048);
    Serial.begin(115200);
    receive_until = esp_timer_get_time() + provisioning_window;
    Serial.println("USB_PROVISIONING_WINDOW");
}

void loop() {
    if (receiving) read_usb();
    client.service();
    static auto previous = tcp_lock::Client::State::stopped;
    static auto previous_fault = tcp_lock::Client::Fault::none;
    const auto state = client.state();
    const auto fault = client.fault();
    if (previous != state || previous_fault != fault) {
        Serial.printf("TRANSPORT %s FAULT %s HEAP %lu MIN_HEAP %lu\n", states[static_cast<unsigned>(state)],
                      faults[static_cast<unsigned>(fault)], static_cast<unsigned long>(ESP.getFreeHeap()),
                      static_cast<unsigned long>(ESP.getMinFreeHeap()));
        previous = state;
        previous_fault = fault;
    }
    // No driver is bound in the runtime test. This never publishes telemetry.
    telemetry.service(client.session(), {}, version, esp_timer_get_time(),
                      [] { return std::string{}; },
                      [](auto, auto, auto) { return false; });
    tcp_lock::Message discarded;
    while (client.receive(discarded)) {}
    delay(10);
}
