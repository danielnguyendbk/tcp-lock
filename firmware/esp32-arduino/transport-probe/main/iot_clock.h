#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>

namespace tcp_lock {

bool valid_wire_uuid(std::string_view value);
std::optional<std::int64_t> parse_wire_utc(std::string_view value);
std::string format_wire_utc(std::int64_t utc_us);

struct ClockEstimate {
    std::int64_t utc_us;
    std::int64_t uncertainty_us;
};

struct SessionView {
    std::string device;
    std::string connection;
    ClockEstimate time;
};

class Clock {
public:
    bool begin(std::string_view session, std::string_view nonce, std::int64_t sent_us);
    bool refresh(std::string_view session, std::string_view nonce, std::int64_t sent_us);
    bool refresh_due(std::int64_t now_us) const;

    // The caller verifies the device ID and the HMAC before invoking this method.
    bool accept_verified(std::string_view session, std::string_view nonce,
                         std::int64_t server_utc_us, std::int64_t received_us);
    std::optional<ClockEstimate> estimate(std::int64_t now_us) const;
    void invalidate();

private:
    static constexpr std::int64_t timeout_us = 2'000'000;
    static constexpr std::int64_t maximum_age_us = 120'000'000;
    static constexpr std::int64_t assumed_max_drift_ppm = 100;
    char session_[36]{};
    char nonce_[36]{};
    std::int64_t sent_us_ = -1;
    std::int64_t received_us_ = -1;
    ClockEstimate anchor_{};
};

}  // namespace tcp_lock
