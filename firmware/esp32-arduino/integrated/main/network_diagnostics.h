#pragma once
#include "iot_client.h"
#include <string_view>

namespace tcp_lock::integrated {
// Called only by the network task. No credentials, NVS writes or access decisions.
void network_diagnostics(const Client& client, std::string_view broker_host);
void stop_network_diagnostics();
}
