#include "codec.h"
#include <cJSON.h>
#include <charconv>
#include <memory>

namespace tcp_lock::integrated {
namespace {
bool host_ok(std::string_view host) {
    return !host.empty() && host.size() <= 253 && host.front() != '-' &&
           host.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.") == host.npos;
}
}

std::optional<Provision> decode_provision(std::string_view json, bool stored) {
    if (json.size() > wire_limit || json.find("\\u0000") != json.npos || !canonical_unsigned(json)) return std::nullopt;
    const std::unique_ptr<cJSON, decltype(&cJSON_Delete)> root(
        cJSON_ParseWithLength(json.data(), json.size()), cJSON_Delete);
    if (!cJSON_IsObject(root.get())) return std::nullopt;
    const auto field = [&](const char* name) { return cJSON_GetObjectItemCaseSensitive(root.get(), name); };
    const auto str = [&](const char* name, std::size_t min, std::size_t max) -> std::optional<std::string> {
        const auto* item = field(name);
        if (!cJSON_IsString(item)) return std::nullopt;
        std::string value(item->valuestring);
        if (value.size() < min || value.size() > max) return std::nullopt;
        return value;
    };
    const auto id = str("device_id", 1, 64), ssid = str("ssid", 1, 32), wifi = str("wifi_password", 0, 63);
    const auto host = str("host", 1, 253), mqtt = str("mqtt_password", 24, 128), key = str("signing_key", 24, 128);
    const auto ca = str("ca_pem", 1, 6144), time_host = str("time_host", 1, 253);
    const auto utc_text = str("utc", 1, 48);
    const auto utc = utc_text ? parse_wire_utc(*utc_text) : std::nullopt;
    const auto* port = field("port");
    const auto* flag = field("persist");
    const bool persist = cJSON_IsTrue(flag);
    if (id != "ESP32-001" || !ssid || !wifi || (!wifi->empty() && wifi->size() < 8) ||
        !host || !host_ok(*host) || !mqtt || !key || !ca ||
        !cJSON_IsNumber(port) || port->valuedouble != port->valueint || port->valueint < 1 ||
        port->valueint > 65535 || (flag && !cJSON_IsBool(flag)) ||
        (field("time_host") && (!time_host || !host_ok(*time_host))) ||
        (field("utc") && !utc) || (!time_host && !utc) || (persist && !time_host) ||
        (stored && (!persist || utc))) return std::nullopt;
    Provision result{};
    result.config.device_id = *id;
    result.config.wifi_ssid = *ssid;
    result.config.wifi_password = *wifi;
    result.config.broker_host = *host;
    result.config.broker_port = static_cast<std::uint16_t>(port->valueint);
    result.config.device_password = *mqtt;
    result.config.signing_key = *key;
    result.config.ca_pem = *ca;
    result.config.payload_limit = 4096;
    result.time_host = time_host.value_or("");
    result.utc = utc;
    result.persist = persist;
    return result;
}

std::optional<std::int64_t> verify_bootstrap(std::string_view reply, std::string_view device,
                                            std::string_view nonce, std::string_view key, std::int64_t rtt) {
    if (!valid_device_id(device) || !valid_wire_uuid(nonce) || key.size() < 24 ||
        rtt < 0 || rtt > 800'000 || reply.size() > 192) return std::nullopt;
    const std::string prefix = "tcp-lock-utc-v1|" + std::string(device) + "|" + std::string(nonce) + "|";
    const auto split = reply.rfind('|');
    if (reply.substr(0, prefix.size()) != prefix || split <= prefix.size() || split + 65 != reply.size())
        return std::nullopt;
    const auto stamp = reply.substr(prefix.size(), split - prefix.size());
    std::int64_t micros = 0;
    const auto parsed = std::from_chars(stamp.data(), stamp.data() + stamp.size(), micros);
    if (parsed.ec != std::errc{} || parsed.ptr != stamp.data() + stamp.size() ||
        micros < 946'684'800'000'000 || micros >= 4'102'444'800'000'000) return std::nullopt;
    const auto digest = hmac_hex(reply.substr(0, split), key);
    if (!digest) return std::nullopt;
    unsigned diff = 0;
    for (std::size_t i = 0; i < digest->size(); ++i) diff |= (*digest)[i] ^ reply[split + 1 + i];
    return diff == 0 ? std::optional(micros + rtt / 2) : std::nullopt;
}
}
