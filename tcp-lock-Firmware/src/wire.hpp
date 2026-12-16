#pragma once

#include <cctype>
#include <cstdio>
#include <ctime>
#include <memory>
#include <string>
#include <string_view>

#include "cJSON.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "mbedtls/md.h"
#include "nvs.h"
#include "nvs_flash.h"

#include "edge.hpp"

namespace tcp_lock {
using Json = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;
constexpr unsigned MAX_PACKET = 16384;

inline Json json(cJSON* raw) { return Json(raw, cJSON_Delete); }
inline Json object() { return json(cJSON_CreateObject()); }
inline Json array() { return json(cJSON_CreateArray()); }
inline Json copy(const cJSON* value) { return json(cJSON_Duplicate(value, true)); }
inline Json parse(const std::string& text) {
    return json(cJSON_ParseWithLengthOpts(text.c_str(), text.size() + 1, nullptr, true));
}
inline std::string dump(const cJSON* value) {
    char* raw = cJSON_PrintUnformatted(value);
    std::string result = raw ? raw : "";
    cJSON_free(raw);
    return result;
}
inline const cJSON* field(const cJSON* node, const char* key) {
    return cJSON_GetObjectItemCaseSensitive(node, key);
}
inline std::string_view text(const cJSON* node, const char* key) {
    const char* value = cJSON_GetStringValue(field(node, key));
    return value ? value : "";
}
inline bool yes(const cJSON* node, const char* key) { return cJSON_IsTrue(field(node, key)); }
inline int integer(const cJSON* node, const char* key, int max) {
    auto value = field(node, key);
    if (!cJSON_IsNumber(value) || value->valuedouble < 0 || value->valuedouble > max ||
        value->valuedouble != value->valueint) return -1;
    return value->valueint;
}
inline void put(cJSON* node, const char* key, std::string_view value) {
    cJSON_AddStringToObject(node, key, std::string(value).c_str());
}
inline Millis mono() { return esp_timer_get_time() / 1000; }
inline Millis instant(const cJSON* value, const char* key) { return parse_utc(text(value, key)); }

inline std::string utc(Millis value) {
    std::time_t seconds = value / 1000;
    std::tm date{};
    if (!gmtime_r(&seconds, &date)) return {};
    char day[24]{};
    if (!std::strftime(day, sizeof(day), "%Y-%m-%dT%H:%M:%S", &date)) return {};
    char result[40]{};
    std::snprintf(result, sizeof(result), "%s.%03dZ", day, static_cast<int>(value % 1000));
    return result;
}

inline std::string uuid() {
    std::uint8_t bytes[16];
    esp_fill_random(bytes, sizeof(bytes));
    bytes[6] = (bytes[6] & 0x0fU) | 0x40U;
    bytes[8] = (bytes[8] & 0x3fU) | 0x80U;
    std::string out;
    constexpr char hex[] = "0123456789abcdef";
    for (int i = 0; i < 16; ++i) {
        if (i == 4 || i == 6 || i == 8 || i == 10) out += '-';
        out += hex[bytes[i] >> 4];
        out += hex[bytes[i] & 0x0fU];
    }
    return out;
}

inline bool is_uuid(std::string_view value) {
    if (value.size() != 36) return false;
    for (size_t i = 0; i < value.size(); ++i) {
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (value[i] != '-') return false;
        } else if (!std::isxdigit(static_cast<unsigned char>(value[i]))) return false;
    }
    return true;
}

inline bool key_format(std::string_view value) {
    if (value.size() < 24 || value.size() > 128) return false;
    for (char ch : value) {
        if (!std::isalnum(static_cast<unsigned char>(ch)) && ch != '_' && ch != '-') return false;
    }
    return true;
}

inline std::string hmac_hex(std::string_view data, const std::string& secret) {
    if (!key_format(secret)) return {};
    unsigned char digest[32];
    const auto* algorithm = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
    if (!algorithm || mbedtls_md_hmac(algorithm, reinterpret_cast<const unsigned char*>(secret.data()),
            secret.size(), reinterpret_cast<const unsigned char*>(data.data()), data.size(), digest) != 0) return {};
    constexpr char hex[] = "0123456789abcdef";
    std::string out(sizeof(digest) * 2, '0');
    for (size_t i = 0; i < sizeof(digest); ++i) {
        out[2 * i] = hex[digest[i] >> 4];
        out[2 * i + 1] = hex[digest[i] & 0xfU];
    }
    return out;
}

inline bool verify(const cJSON* message, const std::string& secret) {
    auto signature = text(message, "signature");
    if (signature.size() != 64 || !key_format(secret)) return false;
    auto unsigned_body = copy(message);
    if (!unsigned_body) return false;
    // The backend publishes canonical key order; cJSON preserves the parsed order.
    cJSON_DeleteItemFromObjectCaseSensitive(unsigned_body.get(), "signature");
    const auto encoded = dump(unsigned_body.get());
    if (encoded.empty()) return false;
    const auto expected = hmac_hex(encoded, secret);
    if (expected.size() != 64) return false;
    unsigned difference = 0;
    for (size_t i = 0; i < 64; ++i) difference |= signature[i] ^ expected[i];
    return difference == 0;
}

class Storage {
public:
    void start() {
        opened_ = nvs_flash_init() == ESP_OK && nvs_open("tcp-lock", NVS_READWRITE, &handle_) == ESP_OK;
    }

    std::string read(const char* key, bool& valid) const {
        size_t size = 0;
        const auto result = opened_ ? nvs_get_blob(handle_, key, nullptr, &size) : ESP_ERR_INVALID_STATE;
        if (result == ESP_ERR_NVS_NOT_FOUND) return {};
        if (result != ESP_OK || size == 0 || size > MAX_PACKET) {
            valid = false;
            return {};
        }
        std::string bytes(size, '\0');
        if (nvs_get_blob(handle_, key, bytes.data(), &size) != ESP_OK) {
            valid = false;
            return {};
        }
        return bytes;
    }

    bool save(const char* key, const cJSON* value) const {
        const auto data = dump(value);
        return opened_ && !data.empty() && data.size() <= MAX_PACKET &&
               nvs_set_blob(handle_, key, data.data(), data.size()) == ESP_OK && nvs_commit(handle_) == ESP_OK;
    }

private:
    nvs_handle_t handle_ = 0;
    bool opened_ = false;
};

inline bool read_credential(const cJSON* entry, Credential& user) {
    if (!cJSON_IsObject(entry) || !is_uuid(text(entry, "user_id")) || !cJSON_IsBool(field(entry, "active"))) return false;
    user.active = yes(entry, "active");
    auto allow = field(entry, "allow");
    if (!cJSON_IsBool(allow) && !cJSON_IsNull(allow)) return false;
    user.allow = cJSON_IsTrue(allow) ? 1 : cJSON_IsFalse(allow) ? 0 : -1;
    auto weekly = field(entry, "windows");
    auto temporary = field(entry, "temporary");
    if (!cJSON_IsArray(weekly) || !cJSON_IsArray(temporary)) return false;
    const cJSON* item = nullptr;
    cJSON_ArrayForEach(item, weekly) {
        WeeklyWindow window;
        window.start = seconds_of_day(text(item, "start"));
        window.end = seconds_of_day(text(item, "end"));
        auto days = field(item, "days");
        if (!cJSON_IsArray(days) || window.start < 0 || window.end <= window.start) return false;
        const cJSON* day = nullptr;
        cJSON_ArrayForEach(day, days) {
            if (!cJSON_IsNumber(day) || day->valuedouble != day->valueint ||
                day->valueint < 0 || day->valueint > 6) return false;
            window.days |= 1U << day->valueint;
        }
        if (!window.days) return false;
        user.weekly.push_back(window);
    }
    cJSON_ArrayForEach(item, temporary) {
        auto start = instant(item, "start"), end = instant(item, "end");
        if (!start || end <= start) return false;
        user.temporary.push_back({start, end});
    }
    return true;
}
}
