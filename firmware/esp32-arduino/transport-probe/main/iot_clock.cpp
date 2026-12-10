#include "iot_clock.h"

#include <algorithm>
#include <cstdio>
#include <ctime>

namespace tcp_lock {

namespace {
constexpr int first_year = 2000;
constexpr int end_year = 2100;
constexpr std::int64_t first_utc_us = 946'684'800'000'000;
constexpr std::int64_t end_utc_us = 4'102'444'800'000'000;

bool leap(int year) {
    return year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
}

int decimal(std::string_view value) {
    int result = 0;
    for (const auto ch : value) {
        if (ch < '0' || ch > '9') return -1;
        result = result * 10 + ch - '0';
    }
    return result;
}
}  // namespace

std::string format_wire_utc(std::int64_t utc_us) {
    if (utc_us < first_utc_us || utc_us >= end_utc_us) return {};
    const std::time_t seconds = utc_us / 1'000'000;
    std::tm utc{};
#ifdef _WIN32
    if (gmtime_s(&utc, &seconds) != 0) return {};
#else
    if (!gmtime_r(&seconds, &utc)) return {};
#endif
    char date[24]{};
    if (!std::strftime(date, sizeof(date), "%Y-%m-%dT%H:%M:%S", &utc)) return {};
    char suffix[10]{};
    std::snprintf(suffix, sizeof(suffix), ".%06dZ", static_cast<int>(utc_us % 1'000'000));
    return std::string(date) + suffix;
}

std::optional<std::int64_t> parse_wire_utc(std::string_view value) {
    if (value.size() < 20 || value.size() > 32 ||
        value[4] != '-' || value[7] != '-' || value[10] != 'T' ||
        value[13] != ':' || value[16] != ':') return std::nullopt;

    const int year = decimal(value.substr(0, 4));
    const int month = decimal(value.substr(5, 2));
    const int day = decimal(value.substr(8, 2));
    const int hour = decimal(value.substr(11, 2));
    const int minute = decimal(value.substr(14, 2));
    const int second = decimal(value.substr(17, 2));
    if (year < first_year || year >= end_year || month < 1 || month > 12 ||
        hour < 0 || hour > 23 || minute < 0 || minute > 59 || second < 0 || second > 59) {
        return std::nullopt;
    }
    const int month_days[] = {31, leap(year) ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    if (day < 1 || day > month_days[month - 1]) return std::nullopt;

    auto suffix = value.substr(19);
    int micros = 0;
    if (suffix.front() == '.') {
        suffix.remove_prefix(1);
        const auto end = suffix.find_first_not_of("0123456789");
        if (end == std::string_view::npos || end < 1 || end > 6) return std::nullopt;
        micros = decimal(suffix.substr(0, end));
        for (auto places = end; places < 6; ++places) micros *= 10;
        suffix.remove_prefix(end);
    }
    if (suffix != "Z" && suffix != "+00:00") return std::nullopt;

    std::int64_t days = day - 1;
    for (int y = first_year; y < year; ++y) days += leap(y) ? 366 : 365;
    for (int m = 1; m < month; ++m) days += month_days[m - 1];
    return first_utc_us + ((days * 24 + hour) * 3600 + minute * 60 + second) * 1'000'000 + micros;
}

bool valid_wire_uuid(std::string_view value) {
    if (value.size() != 36) return false;
    for (std::size_t index = 0; index < value.size(); ++index) {
        const auto ch = value[index];
        const bool separator = index == 8 || index == 13 || index == 18 || index == 23;
        const bool hex = (ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f') || (ch >= 'A' && ch <= 'F');
        if (separator ? ch != '-' : !hex) return false;
    }
    return true;
}

bool Clock::begin(std::string_view session, std::string_view nonce, std::int64_t sent_us) {
    invalidate();
    if (sent_us < 0 || !valid_wire_uuid(session) || !valid_wire_uuid(nonce)) return false;
    std::copy(session.begin(), session.end(), session_);
    std::copy(nonce.begin(), nonce.end(), nonce_);
    sent_us_ = sent_us;
    return true;
}

bool Clock::refresh(std::string_view session, std::string_view nonce, std::int64_t sent_us) {
    if (!refresh_due(sent_us) || session != std::string_view(session_, sizeof(session_)) ||
        !valid_wire_uuid(nonce) || nonce == std::string_view(nonce_, sizeof(nonce_))) return false;
    std::copy(nonce.begin(), nonce.end(), nonce_);
    sent_us_ = sent_us;
    return true;
}

bool Clock::refresh_due(std::int64_t now_us) const {
    constexpr std::int64_t refresh_age_us = 100'000'000;
    return sent_us_ < 0 && estimate(now_us) && now_us - received_us_ >= refresh_age_us;
}

bool Clock::accept_verified(std::string_view session, std::string_view nonce,
                            std::int64_t server_utc_us, std::int64_t received_us) {
    if (sent_us_ < 0 || received_us < sent_us_ || received_us - sent_us_ >= timeout_us ||
        session != std::string_view(session_, sizeof(session_)) || nonce != std::string_view(nonce_, sizeof(nonce_)) ||
        server_utc_us < first_utc_us || server_utc_us >= end_utc_us) return false;

    const auto round_trip = received_us - sent_us_;
    // Server processing happened within this RTT. No assumption of symmetric network delays is needed.
    anchor_ = {server_utc_us + round_trip / 2, (round_trip + 1) / 2};
    received_us_ = received_us;
    sent_us_ = -1;
    return true;
}

std::optional<ClockEstimate> Clock::estimate(std::int64_t now_us) const {
    if (received_us_ < 0 || now_us < received_us_ || now_us - received_us_ >= maximum_age_us) {
        return std::nullopt;
    }
    const auto elapsed = now_us - received_us_;
    const auto drift = ((elapsed + 2 * anchor_.uncertainty_us) * assumed_max_drift_ppm + 999'999) / 1'000'000;
    return ClockEstimate{anchor_.utc_us + elapsed, anchor_.uncertainty_us + drift};
}

void Clock::invalidate() {
    sent_us_ = -1;
    received_us_ = -1;
}

}  // namespace tcp_lock
