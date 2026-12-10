#include <Arduino.h>
#include <WiFi.h>
#include <esp_timer.h>
#include <mbedtls/md.h>
#include <mqtt_client.h>
#include <mqtt5_client.h>

#include "iot_clock.h"
#include "iot_client.h"

#ifndef CONFIG_MQTT_PROTOCOL_5
#error "TCP Lock transport probe requires MQTT 5"
#endif

namespace {
volatile bool link_transport = false;
}

void setup() {
    if (link_transport) {
        static tcp_lock::Client client;
        (void)client.begin({});
        client.service();
        (void)client.publish({}, {}, 1);
        tcp_lock::Message message;
        (void)client.receive(message);
        client.stop();
    }
    // Compile and link against the real libraries. The client stays stopped and Wi-Fi never associates.
    (void)WiFi.getMode();
    esp_mqtt_client_config_t config{};
    config.broker.address.uri = "mqtts://transport-probe.invalid:8883";
    config.broker.verification.certificate = "CA placeholder for link probe";
    config.broker.verification.skip_cert_common_name_check = false;
    config.session.protocol_ver = MQTT_PROTOCOL_V_5;
    config.session.disable_clean_session = false;
    config.buffer.size = 1024;
    config.buffer.out_size = 1024;
    config.outbox.limit = 4096;
    config.network.disable_auto_reconnect = true;

    if (auto mqtt = esp_mqtt_client_init(&config)) {
        esp_mqtt5_publish_property_config_t publish{};
        publish.message_expiry_interval = 2;
        (void)esp_mqtt5_client_set_publish_property(mqtt, &publish);
        (void)esp_mqtt_client_publish(mqtt, "tcp-lock/build-probe", "{}", 2, 1, 0);
        (void)esp_mqtt_client_subscribe_single(mqtt, "tcp-lock/build-probe", 1);
        (void)esp_mqtt_client_destroy(mqtt);
    }

    const unsigned char input[] = "public build probe";
    unsigned char digest[32]{};
    (void)mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256),
                          input, sizeof(input) - 1, input, sizeof(input) - 1, digest);
    tcp_lock::Clock clock;
    (void)clock.begin("01234567-89ab-4def-8123-456789abcdef", "11234567-89ab-4def-8123-456789abcdef",
                      esp_timer_get_time());
    (void)clock.estimate(esp_timer_get_time());
}

void loop() {
    delay(1000);
}
