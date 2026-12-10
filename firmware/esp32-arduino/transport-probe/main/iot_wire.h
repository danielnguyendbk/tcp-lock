#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include "iot_clock.h"

namespace tcp_lock {

inline constexpr std::size_t wire_limit = 8192;

bool valid_device_id(std::string_view value);
std::optional<std::string> canonical_unsigned(std::string_view json);
std::optional<std::string> hmac_hex(std::string_view payload, std::string_view key);
std::optional<std::string> clock_request(std::string_view device, std::string_view session, std::string_view nonce);
std::optional<std::int64_t> envelope_utc(std::string_view json, std::string_view device, std::string_view session);
bool valid_downlink(std::string_view json, std::string_view suffix, std::int64_t latest_utc_us);
std::optional<std::int64_t> verified_clock_utc(std::string_view json, std::string_view device,
                                              std::string_view session, std::string_view nonce, std::string_view key);
std::optional<int> verified_policy_version(std::string_view json, const SessionView& session, std::string_view key);

}  // namespace tcp_lock
