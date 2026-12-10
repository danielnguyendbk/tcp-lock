#include "access.h"
#include "codec.h"
#include <cstdlib>
#include <iostream>

using namespace tcp_lock;
using namespace tcp_lock::integrated;

void check(bool valid, const char* label) {
    std::cout << (valid ? "PASS " : "FAIL ") << label << '\n';
    if (!valid) std::exit(1);
}

int main() {
    const std::string nonce = "11234567-89ab-4def-8123-456789abcdef", device = "ESP32-001";
    const std::string other = "21234567-89ab-4def-8123-456789abcdef", key = "test-key-only-for-protocol-123";
    const std::int64_t micros = 1796864400000000LL;
    const auto body = "tcp-lock-utc-v1|" + device + "|" + nonce + "|" + std::to_string(micros);
    const auto reply = body + "|" + *hmac_hex(body, key);
    check(verify_bootstrap(reply, device, nonce, key, 400'000) == micros + 200'000, "Signed UTC RTT midpoint");
    check(!verify_bootstrap(reply, device, other, key, 1), "New nonce rejects replay");
    check(!verify_bootstrap(reply, "ESP32-002", nonce, key, 1), "Wrong device rejected");
    check(!verify_bootstrap(reply, device, nonce, key, 800'001), "RTT limit");
    auto forged = reply;
    forged.back() = forged.back() == 'a' ? 'b' : 'a';
    check(!verify_bootstrap(forged, device, nonce, key, 1), "Invalid HMAC");
    const auto foreign = "another-domain|" + body.substr(body.find('|') + 1);
    check(!verify_bootstrap(foreign + "|" + *hmac_hex(foreign, key), device, nonce, key, 1), "Domain separation");
    const std::string base =
        R"({"device_id":"ESP32-001","ssid":"lab","wifi_password":"sample-not-secret","host":"192.168.0.10","port":18887,"mqtt_password":"test-credential-only-12345","signing_key":"test-signing-key-not-secret","ca_pem":"fake-for-parser")";
    const auto plan = base + R"(,"persist":true,"time_host":"192.168.0.10"})";
    check(decode_provision(plan, true).has_value(), "Stored form requires a bootstrap host");
    check(!decode_provision(base + R"(,"persist":true})", false), "Persistent credentials need bootstrap");
    const auto dev = base + R"(,"utc":"2026-12-10T11:15:00Z"})";
    check(decode_provision(dev, false).has_value() && !decode_provision(dev, true), "USB UTC cannot restore after reboot");
    check(!decode_provision(plan + std::string(8192, ' '), false), "Bounds provisioning payload");
    const auto dated = base + R"(,"persist":true,"time_host":"192.168.0.10","utc":"2026-12-10T11:15:00Z"})";
    check(!decode_provision(dated, true), "Persistent frame with timestamp fails closed");
    check(canonical_unsigned("{\"data\":\"" + std::string(4090 - 11, 'x') + "\"}").has_value(), "Policy-sized JSON parses");
    check(!canonical_unsigned("{\"data\":\"" + std::string(8192, 'x') + "\"}"), "Wire byte limit rejects oversize");
    std::string dense = "[0";
    for (int i = 0; i < 1500; ++i) dense += ",0";
    check(!canonical_unsigned(dense + "]"), "Wire node limit rejects dense JSON");
    const auto stamp = format_wire_utc(micros);
    const auto later = format_wire_utc(micros + 60'000'000);
    const std::string prefix = "{\"schema_version\":1,\"device_id\":\"" + device +
        "\",\"connection_id\":\"" + nonce + "\",\"timestamp\":\"" + stamp +
        "\",\"issued_at\":\"" + stamp + "\",\"expires_at\":\"" + later +
        "\",\"policy_version\":1,\"mode\":\"NORMAL\",\"dual\":false,\"offline_allowed\":true,"
        "\"cooldown_until\":null,\"entries\":{";
    const auto signed_policy = [&](std::string entries) {
        const auto raw = prefix + entries + "}}";
        const auto canon = canonical_unsigned(raw);
        if (!canon) return std::string{};
        return raw.substr(0, raw.size() - 1) + ",\"signature\":\"" + *hmac_hex(*canon, key) + "\"}";
    };
    const std::string window = "{\"days\":[0,1,2,3,4,5,6],\"start\":\"00:00:00\",\"end\":\"23:59:59\"}";
    const auto entry = [&](int slot, std::string windows) {
        return "\"" + std::to_string(slot) + "\":{\"active\":true,\"allow\":true,\"user_id\":\"" + other +
            "\",\"windows\":[" + windows + "],\"temporary\":[{\"start\":\"" + stamp + "\",\"end\":\"" + later + "\"}]}";
    };
    std::string entries;
    int slots = 0;
    for (int next = 1; ; ++next) {
        const auto combined = entries + (entries.empty() ? "" : ",") + entry(next, window);
        const auto candidate = signed_policy(combined);
        if (candidate.empty() || candidate.size() > 4096) break;
        entries = combined;
        slots = next;
    }
    const auto parsed = decode_policy(signed_policy(entries), device, key);
    check(parsed && parsed->entries.size() == static_cast<std::size_t>(slots) && slots > 10,
          "Full signed policy near MQTT payload limit preserves all slots");
    std::string windows = window;
    for (int i = 1; i < 33; ++i) windows += "," + window;
    check(!decode_policy(signed_policy(entry(1, windows)), device, key), "Reject excess schedule windows");
}
