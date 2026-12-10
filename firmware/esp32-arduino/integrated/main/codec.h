#pragma once
#include "iot_config.h"

namespace tcp_lock::integrated {
struct Provision {
    Config config;
    std::string time_host;
    std::optional<std::int64_t> utc;
    bool persist;
};
std::optional<Provision> decode_provision(std::string_view, bool stored);
std::optional<std::int64_t> verify_bootstrap(std::string_view reply, std::string_view device,
                                            std::string_view nonce, std::string_view key, std::int64_t rtt);
}
