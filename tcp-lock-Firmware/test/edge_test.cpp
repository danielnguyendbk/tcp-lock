#include "edge.hpp"
#include "as608_packet.hpp"
#include <cassert>
#include <cstdio>
#include <limits>

using namespace tcp_lock;

int main() {
    const uint8_t capture[] = {0x01};
    const std::array<uint8_t, 12> expected{0xef, 1, 255, 255, 255, 255, 1, 0, 3, 1, 0, 5};
    auto packet = as608::command(capture, 1);
    assert(packet.size == expected.size());
    assert(std::equal(expected.begin(), expected.end(), packet.bytes.begin()));

    std::array<uint8_t, 12> ack{0xef, 1, 255, 255, 255, 255, 7, 0, 3, 2, 0, 12};
    as608::Reply reply;
    for (size_t i = 0; i + 1 < ack.size(); ++i) assert(reply.push(ack[i]) == as608::Reply::More);
    assert(reply.push(ack.back()) == as608::Reply::Complete);
    assert(reply.size() == 1 && reply.payload()[0] == 2);
    as608::Reply corrupt;
    ack.back() ^= 1;
    for (size_t i = 0; i + 1 < ack.size(); ++i) corrupt.push(ack[i]);
    assert(corrupt.push(ack.back()) == as608::Reply::Invalid);

    const uint8_t search_cmd[] = {0x04, 1, 0, 0, 0x01, 0x2c};
    auto search_pkt = as608::command(search_cmd, sizeof(search_cmd));
    assert(search_pkt.size == 17);
    assert(search_pkt.bytes[8] == 8);
    assert(as608::word(search_pkt.bytes.data() + 13) == 300);

    const uint8_t del_cmd[] = {0x0c, 0, 12, 0, 1};
    auto del_pkt = as608::command(del_cmd, sizeof(del_cmd));
    assert(del_pkt.size == 16);
    assert(as608::word(del_pkt.bytes.data() + 14) == 0x01 + 0x07 + 0x0c + 12 + 1);

    const std::array<uint8_t, 28> sys_para{
        0xef, 1, 255, 255, 255, 255, 7, 0, 19,
        0, 0, 0, 0, 0, 0x01, 0x2c, 0, 3, 255, 255, 255, 255, 0, 0, 0, 6,
        0x04, 0x4c
    };
    as608::Reply sys_reply;
    for (size_t i = 0; i + 1 < sys_para.size(); ++i) assert(sys_reply.push(sys_para[i]) == as608::Reply::More);
    assert(sys_reply.push(sys_para.back()) == as608::Reply::Complete);
    assert(sys_reply.size() == 17 && as608::word(sys_reply.payload() + 5) == 300);

    const auto monday = parse_utc("2026-11-30T01:00:00Z");
    assert(monday > 0);
    assert(parse_utc("2026-11-30T01:00:00.024921+00:00") == monday + 24);
    assert(parse_utc("2026-02-29T01:00:00Z") == 0);
    assert(parse_utc("2028-02-29T01:00:00Z") > 0);
    assert(parse_utc("2026-11-30T01:00:00+07:00") == 0);
    assert(parse_utc("2026-11-30T01:00:00.") == 0);

    Credential user{true, 1, {{1U << 1, 8 * 3600, 12 * 3600}}, {}};
    const auto noon = monday + 4 * 3600 * 1000;
    assert(decide(&user, true, 0, noon + 1, monday) == "ACCESS_GRANTED");
    assert(decide(&user, true, 0, noon + 1, noon) == "OUTSIDE_SCHEDULE");
    assert(decide(&user, true, 0, noon + 10, noon - 1, noon + 1) == "OUTSIDE_SCHEDULE");
    user.temporary.push_back({monday, noon});
    user.allow = 0;
    assert(decide(&user, true, 0, noon + 1, monday) == "NO_PERMISSION");
    user.allow = -1;
    assert(decide(&user, true, 0, noon + 2, noon) == "ACCESS_GRANTED");
    assert(decide(&user, true, 0, noon + 2, noon + 1) == "TEMP_ACCESS_EXPIRED");
    assert(decide(&user, false, 0, noon + 1, monday) == "OFFLINE_POLICY_BLOCKED");
    assert(decide(&user, true, noon, noon + 1, monday) == "DEVICE_LOCKOUT");
    assert(decide(nullptr, true, 0, noon, monday) == "UNKNOWN_FINGERPRINT");
    assert(decide(&user, true, 0, noon, noon) == "OFFLINE_POLICY_EXPIRED");
    assert(decide(&user, true, 0, noon, 0) == "CLOCK_UNTRUSTED");

    Clock clock{monday, 10};
    assert(clock.now(9) == 0);
    assert(clock.now(15) == monday + 5);
    assert(clock.now(10 + kCacheMs + 1) == 0);

    Actuator motor;
    assert(!motor.unlocked);
    motor.grant(100);
    assert(motor.unlocked && !motor.tick(5099));
    assert(motor.tick(5100) && !motor.unlocked);
    assert(!motor.tick(9000));
    motor.grant(10000, 2000);
    assert(!motor.tick(12000, true) && motor.unlocked);
    assert(motor.tick(12001, false) && !motor.unlocked);
    motor.grant(13000);
    assert(motor.lock() && !motor.lock() && !motor.tick(18000));

    Button button;
    assert(!button.poll(true, 10));
    assert(!button.poll(false, 15));
    assert(!button.poll(true, 20));
    assert(!button.poll(true, 49));
    assert(button.poll(true, 50) && button.stable);
    assert(!button.poll(false, 51));
    assert(button.poll(false, 81) && !button.stable);

    assert(pin_format("1234"));
    assert(pin_format("12345678"));
    assert(!pin_format("123"));
    assert(!pin_format("123456789"));
    assert(!pin_format("12a4"));
    assert(decide(nullptr, true, 0, noon, monday, 0, "UNKNOWN_PIN") == "UNKNOWN_PIN");

    std::puts("PASS UTC, policy boundaries, deny precedence, clock, actuator and debounce");
}
