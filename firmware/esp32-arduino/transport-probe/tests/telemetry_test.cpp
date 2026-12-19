#include "iot_buffer.h"
#include "iot_telemetry.h"
#include "iot_wire.h"

#include <cstdlib>
#include <iostream>
#include <vector>

using namespace tcp_lock;

const std::string session = "01234567-89ab-4def-8123-456789abcdef";
const std::string event = "11234567-89ab-4def-8123-456789abcdef";
const std::string renewed = "21234567-89ab-4def-8123-456789abcdef";
constexpr std::string_view key = "public-m55a-test-vector";
constexpr auto date = "2026-12-08T12:00:00.123456Z";

void check(bool pass, const char* label) {
    std::cout << (pass ? "PASS " : "FAIL ") << label << '\n';
    if (!pass) std::exit(1);
}

int main() {
    const auto utc = *parse_wire_utc(date);
    const SessionView live{"ESP32-001", session, {utc, 1000}};
    const Observation sample{true, DoorPosition::closed, ActuatorCommand::unlocked, true, true, 0};
    auto unhealthy = sample;
    unhealthy.actuator_ok = false;
    const auto heartbeat = heartbeat_json(live, unhealthy, "m55a-host", event);
    check(heartbeat == R"({"actuator":"UNLOCKED","actuator_ok":false,"connection_id":"01234567-89ab-4def-8123-456789abcdef","device_id":"ESP32-001","event_id":"11234567-89ab-4def-8123-456789abcdef","firmware":"m55a-host","position":"CLOSED","schema_version":1,"sensor_ok":true,"timestamp":"2026-12-08T12:00:00.123456Z"})",
          "Heartbeat exact UTC, UUID and boolean serialization");
    check(door_state_json(live, sample, event) == R"({"actuator":"UNLOCKED","connection_id":"01234567-89ab-4def-8123-456789abcdef","device_id":"ESP32-001","event_id":"11234567-89ab-4def-8123-456789abcdef","position":"CLOSED","schema_version":1,"timestamp":"2026-12-08T12:00:00.123456Z"})",
          "Door state exact independent position and actuator fields");
    auto startup = sample;
    startup.position = DoorPosition::open;
    startup.actuator.reset();
    check(heartbeat_json(live,startup,"startup",event)->find("\"actuator\":null") != std::string::npos,
          "Boot with an open door publishes an unknown actuator");
    auto broken = sample;
    broken.actuator_ok.reset();
    check(!heartbeat_json(live, broken, "m55a-host", event) && !door_state_json(live, {}, event),
          "Unknown hardware health and uninitialized hardware suppress telemetry");
    check(door_state_json(live, unhealthy, event).has_value(), "Reed reports remain available when actuator health fails");
    auto invalid = live;
    invalid.connection = "invalid";
    check(!heartbeat_json(invalid, sample, "m55a-host", event) && !door_state_json(live, sample, "invalid"),
          "Invalid session and event ID rejected");
    invalid = live;
    invalid.time.uncertainty_us = 5'000'000;
    check(!heartbeat_json(invalid, sample, "m55a-host", event), "Untrusted clock error bound");

    Telemetry telemetry;
    std::vector<std::pair<std::string, std::string>> packets;
    bool available = true;
    const auto uuid = [] { return event; };
    const auto publish = [&](std::string_view suffix, std::string_view json, unsigned expiry) {
        if (!available || expiry != 5) return false;
        packets.emplace_back(suffix, json);
        return true;
    };
    auto tick = [&](std::optional<SessionView> state, Observation reading, std::int64_t now) {
        reading.sampled_at_us = now;
        telemetry.service(state, reading, "m55a-host", now, uuid, publish);
    };
    telemetry.service(std::nullopt, sample, "m55a-host", 0, uuid, publish);
    telemetry.service(live, {}, "m55a-host", 0, uuid, publish);
    check(packets.empty(), "No send without ready session and initialized hardware");
    telemetry.service(live, sample, "m55a-host", 2'000'000, uuid, publish);
    check(packets.empty(), "Stale hardware sample is not republished");
    tick(live, sample, 0);
    tick(live, sample, 9'999'999);
    check(packets.size() == 1 && packets.back().first == "heartbeat", "First heartbeat and 10 second boundary");
    auto changed = sample;
    changed.position = DoorPosition::open;
    tick(live, changed, 10'000'000);
    check(packets.size() == 3 && packets[1].first == "heartbeat" && packets[2].first == "door/state",
          "Changed reed emits state and heartbeat on its own schedule");
    available = false;
    tick(live, sample, 10'100'000);
    available = true;
    tick(live, sample, 10'349'999);
    check(packets.size() == 3, "Full publisher is rate limited");
    tick(live, sample, 10'350'000);
    check(packets.size() == 4 && packets.back().first == "door/state", "Retry fresh observation after pressure");
    tick(live, unhealthy, 10'355'000);
    check(packets.size() == 5 && packets.back().first == "heartbeat" &&
          packets.back().second.find("\"actuator_ok\":false") != packets.back().second.npos,
          "Health transition publishes immediate heartbeat");
    tick(std::nullopt, sample, 10'360'000);
    const SessionView next{"ESP32-001", renewed, {utc, 1000}};
    tick(next, changed, 10'370'000);
    check(packets.size() == 6 && packets.back().first == "heartbeat" &&
              envelope_utc(packets.back().second, next.device, renewed) == utc &&
              !envelope_utc(packets.back().second, next.device, session),
          "Reconnect sends new-session observation only");

    Clock clock;
    if (!clock.begin(session, event, 0) || !clock.accept_verified(session, event, utc, 100)) return 1;
    constexpr std::int64_t due = 100'000'100;
    check(!clock.refresh_due(due - 1) && clock.refresh_due(due), "Refresh starts before 120 second lease expiry");
    check(!clock.refresh(renewed, renewed, due) && clock.refresh(session, renewed, due) &&
          clock.estimate(due).has_value(), "Renewal keeps old anchor only for same session");
    check(!clock.accept_verified(session, event, utc, due + 1) &&
          !clock.accept_verified(session, renewed, utc, due + 2'000'000), "Renewal rejects replay and timeout");
    check(clock.accept_verified(session, renewed, utc + 100'000'000, due + 300) &&
          clock.estimate(due + 20'000'100).has_value(), "Signed renewal extends lease");
    clock.invalidate();
    check(!clock.estimate(due + 400) && !clock.refresh_due(due + 400), "Disconnect invalidates synced UTC");

    FragmentBuffer<8> fragments;
    check(fragments.append(0, 4, "ab", 10) == FragmentBuffer<8>::Result::partial &&
          fragments.append(2, 4, "cd", 11) == FragmentBuffer<8>::Result::rejected &&
          fragments.message().empty(), "Fragment from different MQTT packet rejected");
    BoundedQueue<int, 4, 12> queue;
    int popped = 0;
    check(queue.push(1, 8) && !queue.push(2, 5) && queue.pop(popped) && popped == 1 &&
          queue.push(3, 12) && !queue.push(4, 1), "Queue byte budget and reclaim");
    queue.clear();
    check(!queue.pop(popped) && queue.push(5, 12), "Reset clears queued data and byte weights");

    const auto body = canonical_unsigned(
        R"({"device_id":"ESP32-001","schema_version":1,"connection_id":"01234567-89ab-4def-8123-456789abcdef","timestamp":"2026-12-08T12:00:00.123456Z","issued_at":"2026-12-08T12:00:00.123456Z","expires_at":"2026-12-08T12:02:00.123456Z","policy_version":4,"entries":{},"offline_allowed":true,"dual":false,"mode":"NORMAL","cooldown_until":null})");
    if (!body) return 1;
    const auto signature = hmac_hex(*body, key);
    if (!signature) return 1;
    const auto policy = body->substr(0, body->size() - 1) + ",\"signature\":\"" + *signature + "\"}";
    const auto rejection = policy_rejection(live, policy, key);
    check(rejection && rejection->find("\"status\":\"REJECTED\"") != rejection->npos &&
              rejection->find("\"policy_version\":4") != rejection->npos &&
              rejection->find("APPLIED") == rejection->npos, "Verified policy can only produce REJECTED");
    check(!policy_rejection(next, policy, key) && !policy_rejection(live, policy, "incorrect"),
          "Invalid policy session or signature produces no ACK");
    std::string many = "{\"array\":[";
    for (unsigned i = 0; i < 384; ++i) many += "0,";
    many += "0]}";
    check(many.size() < wire_limit && !canonical_unsigned(many), "cJSON node budget rejects dense small packets");
}
