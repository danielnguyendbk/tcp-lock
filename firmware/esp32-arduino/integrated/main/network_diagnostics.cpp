#include "network_diagnostics.h"
#include <Arduino.h>
#include <WiFi.h>
#include <esp_timer.h>
#include <esp_wifi.h>
#include <ping/ping_sock.h>
#include <atomic>
#include <array>
#include <cstring>
#include <lwip/etharp.h>
#include <lwip/tcpip.h>

namespace tcp_lock::integrated {
namespace {
esp_ping_handle_t ping;
std::atomic<bool> finished{false};
bool probe_host = false;
std::int64_t next_log = 0, next_probe = 0;
std::string serial_command;
bool discard_command = false, ps_overridden = false;
wifi_ps_type_t previous_ps = WIFI_PS_MIN_MODEM;
std::int64_t restore_ps_at = 0;

void restore_power_save() {
    if (!ps_overridden) return;
    const auto result = esp_wifi_set_ps(previous_ps);
    Serial.printf("NET_DIAG ps_restore=%d mode=%u\n", int(result), unsigned(previous_ps));
    if (result == ESP_OK) ps_overridden = false;
}

void diagnostic_commands(std::int64_t now) {
    if (ps_overridden && now >= restore_ps_at) restore_power_save();
    // Opt-in local USB diagnostics only. No arbitrary config, access or NVS commands.
    for (unsigned i = 0; i < 64 && Serial.available(); ++i) {
        const auto ch = Serial.read();
        if (ch == '\r') continue;
        if (ch != '\n') {
            if (serial_command.size() < 32 && !discard_command) serial_command += char(ch);
            else discard_command = true;
            continue;
        }
        if (!discard_command && serial_command == "NET_DIAG_PS_OFF") {
            wifi_ps_type_t current;
            const auto read = esp_wifi_get_ps(&current);
            const auto changed = read == ESP_OK ? esp_wifi_set_ps(WIFI_PS_NONE) : read;
            if (changed == ESP_OK) {
                if (!ps_overridden) previous_ps = current;
                ps_overridden = true;
                restore_ps_at = now + 120'000'000;
            }
            Serial.printf("NET_DIAG ps_off=%d auto_restore_seconds=120\n", int(changed));
            next_log = 0;
        } else if (!discard_command && serial_command == "NET_DIAG_PS_RESTORE") {
            restore_power_save();
            next_log = 0;
        } else if (!discard_command && serial_command == "NET_DIAG_RECONNECT") {
            WiFi.disconnect(); // Existing Client state machine reconnects with unchanged settings.
            Serial.println("NET_DIAG requested_reconnect_same_settings");
            next_log = 0;
        } else if (!discard_command && serial_command == "NET_DIAG_STATUS") {
            next_log = 0;
        }
        serial_command.clear();
        discard_command = false;
    }
}
struct ArpObservation {
    std::atomic<bool> finished{false};
    bool pending = false, gateway_known = false, host_known = false;
    ip4_addr_t gateway{}, host{};
    std::array<unsigned char, 6> gateway_mac{}, host_mac{};
} arp;

void inspect_arp(void*) {
    // lwIP neighbor state belongs to the TCP/IP thread. Only read stable entries.
    arp.gateway_known = arp.host_known = false;
    for (std::size_t i = 0; i < ARP_TABLE_SIZE; ++i) {
        ip4_addr_t* address = nullptr;
        netif* interface = nullptr;
        eth_addr* mac = nullptr;
        if (!etharp_get_entry(i, &address, &interface, &mac)) continue;
        if (ip4_addr_cmp(address, &arp.gateway)) {
            std::memcpy(arp.gateway_mac.data(), mac->addr, 6);
            arp.gateway_known = true;
        }
        if (ip4_addr_cmp(address, &arp.host)) {
            std::memcpy(arp.host_mac.data(), mac->addr, 6);
            arp.host_known = true;
        }
    }
    arp.finished.store(true);
}

std::string mac_text(bool known, const std::array<unsigned char, 6>& mac) {
    if (!known) return "unresolved";
    char value[18];
    snprintf(value, sizeof(value), "%02x:%02x:%02x:%02x:%02x:%02x",
             unsigned(mac[0]), unsigned(mac[1]), unsigned(mac[2]),
             unsigned(mac[3]), unsigned(mac[4]), unsigned(mac[5]));
    return value;
}

const char* state_name(Client::State state) {
    switch (state) {
    case Client::State::stopped: return "stopped";
    case Client::State::backoff: return "backoff";
    case Client::State::wifi: return "wifi";
    case Client::State::waiting_for_utc: return "waiting_for_utc";
    case Client::State::connecting: return "connecting";
    case Client::State::subscribing: return "subscribing";
    case Client::State::clock: return "clock";
    case Client::State::ready: return "ready";
    }
    return "unknown";
}

void ping_end(esp_ping_handle_t handle, void*) {
    std::uint32_t sent = 0, received = 0;
    esp_ping_get_profile(handle, ESP_PING_PROF_REQUEST, &sent, sizeof(sent));
    esp_ping_get_profile(handle, ESP_PING_PROF_REPLY, &received, sizeof(received));
    Serial.printf("NET_DIAG ping=%s sent=%lu received=%lu\n", probe_host ? "broker" : "gateway",
                  (unsigned long)sent, (unsigned long)received);
    finished.store(true);
}
}

void stop_network_diagnostics() { restore_power_save(); }

void network_diagnostics(const Client& client, std::string_view broker_host) {
    const auto now = esp_timer_get_time();
    diagnostic_commands(now);
    if (arp.pending && arp.finished.load()) {
        Serial.printf("NET_DIAG arp_gateway=%s arp_broker=%s\n",
                      mac_text(arp.gateway_known, arp.gateway_mac).c_str(),
                      mac_text(arp.host_known, arp.host_mac).c_str());
        arp.pending = false;
    }
    if (now >= next_log) {
        next_log = now + 30'000'000;
        wifi_ps_type_t ps;
        const auto ps_result = esp_wifi_get_ps(&ps);
        Serial.printf("NET_DIAG power_save=%d read_result=%d\n", ps_result == ESP_OK ? int(ps) : -1, int(ps_result));
        Serial.printf("NET_DIAG state=%s fault=%u wifi=%u ip=%s gateway=%s mask=%s rssi=%ld bssid=%s heap=%lu stack=%u\n",
                      state_name(client.state()), unsigned(client.fault()), unsigned(WiFi.status()),
                      WiFi.localIP().toString().c_str(), WiFi.gatewayIP().toString().c_str(),
                      WiFi.subnetMask().toString().c_str(), (long)WiFi.RSSI(), WiFi.BSSIDstr().c_str(),
                      (unsigned long)ESP.getFreeHeap(), unsigned(uxTaskGetStackHighWaterMark(nullptr)));
        if (!arp.pending && WiFi.status() == WL_CONNECTED &&
            ip4addr_aton(std::string(broker_host).c_str(), &arp.host) &&
            ip4addr_aton(WiFi.gatewayIP().toString().c_str(), &arp.gateway)) {
            arp.finished.store(false);
            arp.pending = true;
            if (tcpip_try_callback(inspect_arp, nullptr) != ERR_OK) arp.pending = false;
        }
    }
    if (ping) {
        if (!finished.load()) return;
        esp_ping_delete_session(ping);
        ping = nullptr;
        finished.store(false);
        probe_host = !probe_host;
        if (!probe_host) next_probe = now + 60'000'000;
    }
    // Two packets each to gateway and configured host, at most one pair per minute
    // while offline. ICMP failure is evidence only, never an authorization input.
    if (now < next_probe || WiFi.status() != WL_CONNECTED || client.state() == Client::State::ready) return;
    const auto target = probe_host ? std::string(broker_host) : std::string(WiFi.gatewayIP().toString().c_str());
    esp_ping_config_t config = ESP_PING_DEFAULT_CONFIG();
    config.count = 2;
    config.interval_ms = 500;
    config.timeout_ms = 1000;
    if (!ipaddr_aton(target.c_str(), &config.target_addr)) {
        next_probe = now + 60'000'000;
        return;
    }
    esp_ping_callbacks_t callbacks{};
    callbacks.on_ping_end = ping_end;
    auto result = esp_ping_new_session(&config, &callbacks, &ping);
    if (result == ESP_OK) result = esp_ping_start(ping);
    if (result != ESP_OK) {
        Serial.printf("NET_DIAG ping_start_error=%d\n", int(result));
        if (ping) esp_ping_delete_session(ping);
        ping = nullptr;
        next_probe = now + 60'000'000;
    }
}
}
