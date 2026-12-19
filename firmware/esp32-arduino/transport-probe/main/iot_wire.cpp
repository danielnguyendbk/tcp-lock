#include "iot_wire.h"

#include <algorithm>
#include <cmath>
#include <memory>
#include <vector>

#include <cJSON.h>
#if defined(ESP_PLATFORM)
#include <mbedtls/md.h>
#else
#include <openssl/hmac.h>
#endif

#include "iot_clock.h"

namespace tcp_lock {
namespace {

using Json = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;
constexpr int maximum_depth = 16;
constexpr unsigned maximum_nodes = 384;

bool valid_utf8(std::string_view value) {
    for (std::size_t i = 0; i < value.size(); ++i) {
        const auto first = static_cast<unsigned char>(value[i]);
        if (first < 128) continue;
        const int count = first >= 0xF0 ? 3 : first >= 0xE0 ? 2 : 1;
        if (first < 0xC2 || first > 0xF4 || i + count >= value.size()) return false;
        auto code = static_cast<unsigned>(first & (0x7F >> (count + 1)));
        for (int j = 0; j < count; ++j) {
            const auto byte = static_cast<unsigned char>(value[++i]);
            if ((byte & 0xC0) != 0x80) return false;
            code = (code << 6) | (byte & 0x3F);
        }
        constexpr unsigned minimum[] = {0, 0x80, 0x800, 0x10000};
        if (code < minimum[count] || code > 0x10FFFF || (code >= 0xD800 && code <= 0xDFFF)) return false;
    }
    return true;
}

bool valid_input(std::string_view json) {
    if (json.empty() || json.size() > wire_limit || !valid_utf8(json)) return false;
    bool string = false;
    int depth = 0;
    unsigned nodes = 1;
    for (std::size_t i = 0; i < json.size(); ++i) {
        const char ch = json[i];
        if (static_cast<unsigned char>(ch) < 32 && (string || (ch != '\t' && ch != '\r' && ch != '\n'))) {
            return false;
        }
        if (string && ch == '\\' && i + 1 < json.size()) {
            if (json.substr(i, 6) == "\\u0000" || static_cast<unsigned char>(json[i + 1]) < 32) return false;
            ++i;
        } else if (ch == '"') {
            string = !string;
        } else if (!string && (ch == '{' || ch == '[')) {
            if (++depth > maximum_depth || ++nodes > maximum_nodes) return false;
        } else if (!string && ch == ',') {
            if (++nodes > maximum_nodes) return false;
        } else if (!string && (ch == '}' || ch == ']')) {
            if (--depth < 0) return false;
        } else if (!string && ch >= '0' && ch <= '9' && i + 1 < json.size()) {
            const char next = json[i + 1];
            if (next == '.' || next == 'e' || next == 'E') return false;
        }
    }
    return depth == 0 && !string;
}

Json parse(std::string_view text) {
    if (!valid_input(text)) return {nullptr, cJSON_Delete};
    const std::string terminated(text);
    return {cJSON_ParseWithLengthOpts(terminated.c_str(), terminated.size() + 1, nullptr, true), cJSON_Delete};
}

bool quote(const char* value, std::string& output) {
    const Json node(cJSON_CreateString(value), cJSON_Delete);
    const std::unique_ptr<char, decltype(&cJSON_free)> json(cJSON_PrintUnformatted(node.get()), cJSON_free);
    if (!json) return false;
    output += json.get();
    return output.size() <= wire_limit;
}

bool encode(const cJSON* node, std::string& result, bool root = false) {
    if (cJSON_IsString(node)) return quote(node->valuestring, result);
    if (cJSON_IsNumber(node)) {
        // Current signed messages contain integers only. Reject loss of precision.
        const double num = node->valuedouble;
        if (!std::isfinite(num) || std::abs(num) > 9'007'199'254'740'991.0 || std::trunc(num) != num) return false;
        result += std::to_string(static_cast<std::int64_t>(num));
    } else if (cJSON_IsNull(node)) {
        result += "null";
    } else if (cJSON_IsBool(node)) {
        result += cJSON_IsTrue(node) ? "true" : "false";
    } else if (cJSON_IsArray(node) || cJSON_IsObject(node)) {
        const bool object = cJSON_IsObject(node);
        std::vector<const cJSON*> children;
        for (auto* child = node->child; child; child = child->next) children.push_back(child);
        if (object) {
            const auto key = [](const cJSON* item) { return std::string_view(item->string); };
            std::sort(children.begin(), children.end(), [&](auto* a, auto* b) { return key(a) < key(b); });
            for (std::size_t i = 1; i < children.size(); ++i) {
                if (key(children[i - 1]) == key(children[i])) return false;
            }
        }
        result += object ? '{' : '[';
        bool comma = false;
        for (const auto* child : children) {
            if (root && std::string_view(child->string) == "signature") continue;
            if (comma) result += ',';
            comma = true;
            if (object) {
                if (!quote(child->string, result)) return false;
                result += ':';
            }
            if (!encode(child, result)) return false;
        }
        result += object ? '}' : ']';
    } else {
        return false;
    }
    return result.size() <= wire_limit;
}

const char* field(const cJSON* object, const char* key) {
    const auto* child = cJSON_GetObjectItemCaseSensitive(object, key);
    return cJSON_IsString(child) ? child->valuestring : "";
}

bool matches_envelope(const cJSON* node, std::string_view device, std::string_view session) {
    if (!cJSON_IsObject(node) || !valid_device_id(device) || !valid_wire_uuid(session) ||
        device != field(node, "device_id") || session != field(node, "connection_id")) return false;
    const auto* version = cJSON_GetObjectItemCaseSensitive(node, "schema_version");
    return cJSON_IsNumber(version) && version->valuedouble == 1;
}

bool valid_signature(const cJSON* node, std::string_view key) {
    const std::string_view signature = field(node, "signature");
    std::string canonical;
    if (signature.size() != 64 || !encode(node, canonical, true)) return false;
    const auto expected = hmac_hex(canonical, key);
    if (!expected) return false;
    unsigned difference = 0;
    for (std::size_t i = 0; i < signature.size(); ++i) difference |= signature[i] ^ (*expected)[i];
    return difference == 0;
}

}  // namespace

bool valid_device_id(std::string_view value) {
    return !value.empty() && value.size() <= 64 && std::all_of(value.begin(), value.end(), [](char ch) {
        return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') ||
               (ch >= '0' && ch <= '9') || ch == '-' || ch == '_';
    });
}

std::optional<std::string> canonical_unsigned(std::string_view json) {
    const auto node = parse(json);
    std::string result;
    if (!cJSON_IsObject(node.get()) || !encode(node.get(), result, true)) return std::nullopt;
    return result;
}

std::optional<std::string> hmac_hex(std::string_view payload, std::string_view key) {
    if (payload.size() > wire_limit || key.empty() || key.size() > 128) return std::nullopt;
    unsigned char digest[32];
    const auto* bytes = reinterpret_cast<const unsigned char*>(payload.data());
#if defined(ESP_PLATFORM)
    const auto* algorithm = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
    if (!algorithm || mbedtls_md_hmac(algorithm, reinterpret_cast<const unsigned char*>(key.data()), key.size(),
                                     bytes, payload.size(), digest) != 0) return std::nullopt;
#else
    unsigned int size = 0;
    if (!HMAC(EVP_sha256(), key.data(), static_cast<int>(key.size()), bytes, payload.size(), digest, &size) ||
        size != sizeof(digest)) return std::nullopt;
#endif
    constexpr char hex[] = "0123456789abcdef";
    std::string result;
    result.reserve(64);
    for (const auto byte : digest) {
        result += hex[byte >> 4];
        result += hex[byte & 15];
    }
    return result;
}

std::optional<std::string> clock_request(std::string_view device, std::string_view session, std::string_view nonce) {
    if (!valid_device_id(device) || !valid_wire_uuid(session) || !valid_wire_uuid(nonce)) return std::nullopt;
    return "{\"connection_id\":\"" + std::string(session) + "\",\"device_id\":\"" + std::string(device) +
           "\",\"nonce\":\"" + std::string(nonce) + "\",\"schema_version\":1}";
}

std::optional<std::int64_t> envelope_utc(std::string_view json, std::string_view device, std::string_view session) {
    const auto node = parse(json);
    std::string canonical;
    if (!matches_envelope(node.get(), device, session) || !encode(node.get(), canonical, true)) return std::nullopt;
    return parse_wire_utc(field(node.get(), "timestamp"));
}

bool valid_downlink(std::string_view json, std::string_view suffix, std::int64_t latest_utc_us) {
    const auto node = parse(json);
    if (!cJSON_IsObject(node.get())) return false;
    if (suffix == "command") {
        if (!valid_wire_uuid(field(node.get(), "command_id"))) return false;
        const std::string_view kind = field(node.get(), "kind");
        if (kind != "REMOTE_UNLOCK" && kind != "ENROLL" && kind != "DELETE_PRINT" &&
            kind != "EDGE" && kind != "KEYPAD_DENIED" && kind != "SET_KEYPAD_CODE") return false;
    } else if (suffix == "access/response") {
        if (!valid_wire_uuid(field(node.get(), "request_id"))) return false;
        const std::string_view result = field(node.get(), "result");
        if (result != "GRANTED") return result == "DENIED" || result == "PENDING" || result == "ERROR";
    } else {
        if (suffix == "enrollment/ack")
            return valid_wire_uuid(field(node.get(), "command_id")) &&
                   valid_wire_uuid(field(node.get(), "original_connection_id"));
        return suffix == "policy/sync" || suffix == "events/ack";
    }
    const auto expiry = parse_wire_utc(field(node.get(), "expires_at"));
    return expiry && latest_utc_us < *expiry;
}

std::optional<std::int64_t> verified_clock_utc(std::string_view json, std::string_view device,
                                              std::string_view session, std::string_view nonce, std::string_view key) {
    const auto node = parse(json);
    if (!matches_envelope(node.get(), device, session) || !valid_wire_uuid(nonce) ||
        nonce != field(node.get(), "nonce") || cJSON_GetArraySize(node.get()) != 6) return std::nullopt;
    if (!valid_signature(node.get(), key)) return std::nullopt;
    return parse_wire_utc(field(node.get(), "timestamp"));
}

std::optional<int> verified_policy_version(std::string_view json, const SessionView& session, std::string_view key) {
    const auto node = parse(json);
    if (!matches_envelope(node.get(), session.device, session.connection) || !valid_signature(node.get(), key)) {
        return std::nullopt;
    }
    const auto stamp = parse_wire_utc(field(node.get(), "timestamp"));
    const auto issued = parse_wire_utc(field(node.get(), "issued_at"));
    const auto expires = parse_wire_utc(field(node.get(), "expires_at"));
    const auto* version = cJSON_GetObjectItemCaseSensitive(node.get(), "policy_version");
    const auto uncertainty = session.time.uncertainty_us;
    const auto now = session.time.utc_us;
    if (!stamp || !issued || !expires || !cJSON_IsNumber(version) ||
        version->valuedouble < 1 || version->valuedouble > 2'147'483'647 ||
        now < 946'684'800'000'000 || now >= 4'102'444'800'000'000 || uncertainty < 0 ||
        uncertainty >= 5'000'000 || std::abs(*stamp - now) + uncertainty >= 5'000'000 ||
        *issued > now + uncertainty || *expires <= now + uncertainty ||
        *expires <= *issued || *expires - *issued > 120'000'000 ||
        !cJSON_IsObject(cJSON_GetObjectItemCaseSensitive(node.get(), "entries"))) return std::nullopt;
    return version->valueint;
}

}  // namespace tcp_lock
