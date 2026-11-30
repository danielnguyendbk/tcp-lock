#include "edge.hpp"
#include <cassert>
#include <cstdio>
#include <limits>

using namespace tcp_lock;

int main() {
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

    Button button;
    assert(!button.poll(true, 10));
    assert(!button.poll(false, 15));
    assert(!button.poll(true, 20));
    assert(!button.poll(true, 49));
    assert(button.poll(true, 50) && button.stable);
    assert(!button.poll(false, 51));
    assert(button.poll(false, 81) && !button.stable);

    std::puts("PASS UTC, policy boundaries, deny precedence, clock, actuator and debounce");
}
