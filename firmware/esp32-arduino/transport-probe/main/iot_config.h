#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>

#include "iot_wire.h"

namespace tcp_lock {

struct Config {
    std::string device_id;
    std::string wifi_ssid;
    std::string wifi_password;
    std::string broker_host;
    std::uint16_t broker_port = 8883;
    std::string device_password;
    std::string signing_key;
    std::string ca_pem;
    std::string firmware_version;
    std::size_t payload_limit = wire_limit;
    unsigned wifi_timeout_ms = 15'000;
    unsigned broker_timeout_ms = 10'000;

    // UTC microseconds from a trusted provisioned source with elapsed time applied.
    std::optional<std::int64_t> (*bootstrap_utc)() = nullptr;
};

}  // namespace tcp_lock
