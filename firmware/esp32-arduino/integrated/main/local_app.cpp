#include "edge.h"
#include "provision.h"
#include "iot_client.h"
#include "iot_telemetry.h"
#include "network_diagnostics.h"
#include <Arduino.h>
#include <esp_random.h>
#include <esp_timer.h>
#include <nvs_flash.h>

namespace tcp_lock::integrated {
namespace {
Client client;

std::string event_id() {
    uint32_t words[4];
    esp_fill_random(words, sizeof(words));
    char out[37];
    snprintf(out, sizeof(out), "%08lx-%04x-4%03x-8%03x-%04x%08lx", (unsigned long)words[0],
             unsigned(words[1] >> 16), unsigned(words[1] & 4095), unsigned(words[2] >> 16) & 4095,
             unsigned(words[2] & 65535), (unsigned long)words[3]);
    return out;
}
void network(void *) {
    auto settings = usb_provision();
    for (;;) {
        if (!settings) {
            settings = usb_provision();
            continue;
        }
        if (!edge_pairing_enabled()) {
            vTaskDelay(pdMS_TO_TICKS(200));
            continue;
        }
        if (!client.begin(*settings)) {
            vTaskDelay(pdMS_TO_TICKS(2000));
            continue;
        }
        int64_t sent = 0;
        unsigned changes = 0;
        std::string connection;
        std::optional<Observation> previous;
        while (edge_pairing_enabled()) {
            client.service();
            network_diagnostics(client, settings->broker_host);
            const auto view = client.session();
            edge_network(bool(view), view ? view->time.utc_us : 0, view ? view->time.uncertainty_us : 0);
            if (view) {
                Message message;
                while (client.receive(message))
                    edge_downlink(message.payload, message.suffix, *view);
                const auto now = esp_timer_get_time();
                Observation sample{};
                if (sample_observation(sample)) {
                    const bool moved = !previous || previous->position != sample.position ||
                                       previous->actuator != sample.actuator;
                    unsigned version = edge_changes();
                    if (connection != view->connection || now - sent >= 10000000 ||
                        ((changes != version || moved) && now - sent >= 150000)) {
                        const auto body = edge_report(
                            heartbeat_json(*view, sample, firmware_version, event_id()).value_or(""));
                        if (!body.empty() && client.publish("heartbeat", body, 5)) {
                            connection = view->connection;
                            sent = now;
                            changes = version;
                            previous = sample;
                        }
                    }
                }
            } else
                connection.clear();
            vTaskDelay(pdMS_TO_TICKS(20));
        }
        edge_network(false, 0, 0);
        stop_network_diagnostics();
        client.stop();
    }
}
} // namespace
bool edge_transport_live() { return !client.interrupted(); }
} // namespace tcp_lock::integrated

void setup() {
    using namespace tcp_lock::integrated;
    Serial.setRxBufferSize(2048);
    Serial.begin(115200);
    if (!start_embedded() || !start_edge()) {
        Serial.println("LOCAL_INIT_UNAVAILABLE");
        return;
    }
    xTaskCreate(network, "optional-mqtt", 12288, nullptr, 1, nullptr);
}
void loop() { tcp_lock::integrated::embedded_loop(); }
extern "C" void app_main() {
    // Avoid Arduino's automatic default-NVS erase. The credential partition has its own initializer.
    if (nvs_flash_init() == ESP_OK)
        initArduino();
    setup();
    for (;;)
        loop();
}
