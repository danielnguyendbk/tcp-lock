#pragma once

#include <algorithm>
#include <cstdint>
#include <string_view>
#include <vector>

namespace tcp_lock {
using Millis = std::int64_t;
constexpr Millis kTimerMs = 5000;
constexpr Millis kCacheMs = 120000;

inline int digits(std::string_view text, size_t at, size_t count) {
    if (at + count > text.size()) return -1;
    int value = 0;
    for (size_t i = at; i < at + count; ++i) {
        if (text[i] < '0' || text[i] > '9') return -1;
        value = value * 10 + text[i] - '0';
    }
    return value;
}

inline bool leap(int year) { return year % 4 == 0 && (year % 100 != 0 || year % 400 == 0); }

inline int seconds_of_day(std::string_view text) {
    if ((text.size() != 5 && text.size() != 8) || text[2] != ':') return -1;
    if (text.size() == 8 && text[5] != ':') return -1;
    int hour = digits(text, 0, 2), min = digits(text, 3, 2);
    int sec = text.size() == 8 ? digits(text, 6, 2) : 0;
    if (hour < 0 || hour > 23 || min < 0 || min > 59 || sec < 0 || sec > 59) return -1;
    return hour * 3600 + min * 60 + sec;
}

// Wire timestamps use UTC and may carry fractional seconds.
inline Millis parse_utc(std::string_view text) {
    if (text.size() < 20 || text[4] != '-' || text[7] != '-' || text[10] != 'T') return 0;
    const int year = digits(text, 0, 4), month = digits(text, 5, 2), day = digits(text, 8, 2);
    const int seconds = seconds_of_day(text.substr(11, 8));
    if (year < 2020 || year > 2100 || month < 1 || month > 12 || seconds < 0) return 0;
    const int lengths[] = {31, leap(year) ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    if (day < 1 || day > lengths[month - 1]) return 0;
    size_t suffix = 19;
    Millis micros = 0;
    if (text[suffix] == '.') {
        size_t start = ++suffix;
        while (suffix < text.size() && text[suffix] >= '0' && text[suffix] <= '9') {
            if (suffix - start < 6) micros = micros * 10 + text[suffix] - '0';
            ++suffix;
        }
        if (suffix == start || suffix - start > 6) return 0;
        for (size_t n = suffix - start; n < 6; ++n) micros *= 10;
    }
    if (text.substr(suffix) != "Z" && text.substr(suffix) != "+00:00") return 0;
    Millis days = day - 1;
    for (int y = 1970; y < year; ++y) days += leap(y) ? 366 : 365;
    for (int m = 1; m < month; ++m) days += lengths[m - 1];
    return (days * 86400 + seconds) * 1000 + micros / 1000;
}

struct Clock {
    Millis utc = 0;
    Millis anchor = 0;

    Millis now(Millis monotonic) const {
        if (utc == 0 || monotonic < anchor || monotonic - anchor > kCacheMs) return 0;
        return utc + monotonic - anchor;
    }
};

struct WeeklyWindow {
    unsigned days = 0;
    int start = 0;
    int end = 0;
};

struct GrantWindow {
    Millis start = 0;
    Millis end = 0;
};

struct Credential {
    bool active = false;
    int allow = -1;
    std::vector<WeeklyWindow> weekly;
    std::vector<GrantWindow> temporary;
};

inline bool pin_format(std::string_view pin) {
    if (pin.size() < 4 || pin.size() > 8) return false;
    for (const char ch : pin) {
        if (ch < '0' || ch > '9') return false;
    }
    return true;
}

inline std::string_view decide(const Credential* user, bool offline_allowed,
                               Millis cooldown, Millis expires, Millis now, Millis latest = 0,
                               std::string_view unknown_reason = "UNKNOWN_FINGERPRINT") {
    if (!latest) latest = now;
    if (!now || latest < now) return "CLOCK_UNTRUSTED";
    if (latest >= expires) return "OFFLINE_POLICY_EXPIRED";
    if (!offline_allowed) return "OFFLINE_POLICY_BLOCKED";
    if (now < cooldown) return "DEVICE_LOCKOUT";
    if (!user) return unknown_reason;
    if (!user->active) return "USER_DISABLED";
    if (user->allow == 0) return "NO_PERMISSION";
    for (const auto& grant : user->temporary) {
        if (grant.start <= now && latest <= grant.end) return "ACCESS_GRANTED";
    }
    if (user->allow == 1) {
        const Millis ict = now / 1000 + 7 * 3600;
        unsigned day = (ict / 86400 + 4) % 7;
        const Millis upper = latest / 1000 + 7 * 3600;
        int time = ict % 86400;
        for (const auto& window : user->weekly) {
            if (ict / 86400 == upper / 86400 && (window.days & (1U << day)) &&
                window.start <= time && upper % 86400 < window.end) {
                return "ACCESS_GRANTED";
            }
        }
        return "OUTSIDE_SCHEDULE";
    }
    for (const auto& grant : user->temporary) {
        if (now > grant.end) return "TEMP_ACCESS_EXPIRED";
    }
    return "NO_PERMISSION";
}

struct Actuator {
    bool unlocked = false;
    Millis relock = 0;

    void grant(Millis now, Millis delay = kTimerMs) { unlocked = true; relock = now + delay; }

    bool lock() {
        if (!unlocked) return false;
        unlocked = false;
        relock = 0;
        return true;
    }

    bool tick(Millis now, bool door_open = false) {
        return !door_open && now >= relock && lock();
    }
};

struct Button {
    bool stable = false;
    bool last = false;
    Millis changed = 0;

    bool poll(bool value, Millis now) {
        if (value != last) {
            last = value;
            changed = now;
        }
        if (last == stable || now - changed < 30) return false;
        stable = last;
        return true;
    }
};
}
