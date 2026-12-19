#include "provision.h"
#include "codec.h"
#include "embedded.h"
#include "edge.h"
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <cJSON.h>
#include <esp_timer.h>
#include <esp_random.h>
#include <mbedtls/x509_crt.h>
#include <nvs.h>
#include <nvs_flash.h>
#include <memory>

namespace tcp_lock::integrated {
namespace {
constexpr std::int64_t timeout = 800'000;
constexpr std::uint16_t time_port = 18901;
std::int64_t anchor_utc, anchor_at, sent_at, next_query;
std::string device, secret, time_host, nonce;
WiFiUDP udp;
std::uint32_t udp_sent, udp_received, udp_rejected, udp_failed;
std::int64_t next_diagnostic;

std::string random_nonce() {
    unsigned char b[16];
    esp_fill_random(b, sizeof(b));
    b[6] = (b[6] & 15) | 64;
    b[8] = (b[8] & 63) | 128;
    char out[37];
    snprintf(out, sizeof(out), "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x",
             b[0],b[1],b[2],b[3],b[4],b[5],b[6],b[7],b[8],b[9],b[10],b[11],b[12],b[13],b[14],b[15]);
    return out;
}

std::optional<std::int64_t> bootstrap() {
    const auto now = esp_timer_get_time();
    if (now >= next_diagnostic) {
        next_diagnostic = now + 30'000'000;
        Serial.printf("BOOTSTRAP_DIAG host=%s port=%u sent=%lu received=%lu rejected=%lu send_failed=%lu\n",
                      time_host.c_str(), unsigned(time_port), (unsigned long)udp_sent,
                      (unsigned long)udp_received, (unsigned long)udp_rejected, (unsigned long)udp_failed);
    }
    if (anchor_utc && now - anchor_at < 1'800'000'000LL) return anchor_utc + now - anchor_at;
    IPAddress ip;
    if (!ip.fromString(time_host.c_str()) || WiFi.status() != WL_CONNECTED) return std::nullopt;
    if (!nonce.empty()) {
        const auto size = udp.parsePacket();
        if (size > 0) ++udp_received;
        if (size > 0 && size <= 192 && udp.remoteIP() == ip && udp.remotePort() == time_port) {
            char reply[192];
            const auto len = udp.read(reinterpret_cast<std::uint8_t*>(reply), size);
            if (len == size) {
                const auto stamp = verify_bootstrap({reply, static_cast<std::size_t>(len)}, device, nonce, secret,
                                                     esp_timer_get_time() - sent_at);
                if (stamp) {
                    anchor_utc = *stamp;
                    anchor_at = esp_timer_get_time();
                    udp.stop();
                    nonce.clear();
                    return anchor_utc;
                }
            }
        }
        if (size > 0) ++udp_rejected;
        if (now - sent_at <= timeout) return std::nullopt;
        udp.stop();
        nonce.clear();
    }
    if (now < next_query) return std::nullopt;
    next_query = now + 3'000'000;
    if (!udp.begin(0) || !udp.beginPacket(ip, time_port)) { ++udp_failed; udp.stop(); return std::nullopt; }
    nonce = random_nonce();
    const auto request = device + "|" + nonce;
    sent_at = esp_timer_get_time();
    udp.write(reinterpret_cast<const std::uint8_t*>(request.data()), request.size());
    if (!udp.endPacket()) { ++udp_failed; nonce.clear(); udp.stop(); }
    else ++udp_sent;
    return std::nullopt;
}

bool valid_config(const Provision& p) {
    IPAddress ip;
    if (!p.time_host.empty() && !ip.fromString(p.time_host.c_str())) return false;
    mbedtls_x509_crt cert;
    mbedtls_x509_crt_init(&cert);
    const auto& ca = p.config.ca_pem;
    const auto result = mbedtls_x509_crt_parse(&cert, reinterpret_cast<const unsigned char*>(ca.c_str()), ca.size() + 1);
    mbedtls_x509_crt_free(&cert);
    return result == 0;
}

std::optional<std::string> line_until(std::int64_t end) {
    std::string line;
    while (esp_timer_get_time() < end) {
        for (int i = 0; i < 256 && Serial.available(); ++i) {
            const auto ch = Serial.read();
            if (ch == '\n') return line;
            if (ch >= 0 && ch != '\r') line += static_cast<char>(ch);
            if (line.size() > wire_limit) return std::nullopt;
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    return std::nullopt;
}
}

std::optional<Config> usb_provision() {
    nvs_handle_t handle{};
    const bool storage = nvs_flash_init_partition("provision") == ESP_OK &&
        nvs_open_from_partition("provision", "credentials", NVS_READWRITE, &handle) == ESP_OK;
    std::optional<Provision> config;
    std::size_t size = 0;
    if (storage && nvs_get_blob(handle, "settings", nullptr, &size) == ESP_OK && size && size <= wire_limit) {
        std::string value(size, '\0');
        if (nvs_get_blob(handle, "settings", value.data(), &size) == ESP_OK) config = decode_provision(value, true);
        if (config && !valid_config(*config)) config.reset();
    }
    Serial.printf("PROVISION nvs=%u saved=%u\n", unsigned(storage), unsigned(config.has_value()));
    if (config) {
        Serial.println("USB_OVERRIDE_WINDOW");
        const auto command = line_until(esp_timer_get_time() + 3'000'000);
        if (command == "KEYPAD_SETUP") {
            edge_setup_button();
            Serial.println("KEYPAD_SETUP_CHECK_LCD");
        }
        if (command == "BEGIN_PROVISION") {
            Serial.println("USB_PROVISIONING_WINDOW");
        } else {
            if (storage) nvs_close(handle);
            device = config->config.device_id;
            secret = config->config.signing_key;
            time_host = config->time_host;
            config->config.bootstrap_utc = bootstrap;
            config->config.firmware_version = firmware_version;
            return std::move(config->config);
        }
    } else Serial.println("USB_PROVISIONING_WINDOW");
    const auto end = esp_timer_get_time() + 120'000'000;
    while (esp_timer_get_time() < end) {
        const auto frame = line_until(end);
        if (!frame) break;
        if (*frame == "KEYPAD_SETUP") {
            edge_setup_button();
            Serial.println("KEYPAD_SETUP_CHECK_LCD");
            continue;
        }
        if (!edge_provision_allowed()) { Serial.println("CONFIRM_PAIRING_AT_LOCK"); continue; }
        auto proposed = decode_provision(*frame, false);
        if (!proposed || !valid_config(*proposed)) { Serial.println("PROVISION_INVALID"); continue; }
        if (proposed->persist) {
            // Persistent frames carry a bootstrap host only. UTC is never stored or restored.
            if (!storage || proposed->utc || nvs_set_blob(handle, "settings", frame->data(), frame->size()) != ESP_OK ||
                nvs_commit(handle) != ESP_OK) {
                Serial.println("PROVISION_PERSIST_FAILED");
                continue;
            }
        }
        Serial.println(proposed->persist ? "PROVISION_SAVED" : "PROVISION_RAM");
        config = std::move(proposed);
        break;
    }
    if (storage) nvs_close(handle);
    if (!config) return std::nullopt;
    device = config->config.device_id;
    secret = config->config.signing_key;
    time_host = config->time_host;
    anchor_utc = config->utc.value_or(0);
    anchor_at = esp_timer_get_time();
    config->config.bootstrap_utc = bootstrap;
    config->config.firmware_version = firmware_version;
    return std::move(config->config);
}
}
