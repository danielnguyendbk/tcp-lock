#pragma once
#include "embedded.h"
#include "iot_clock.h"
#include <string>

namespace tcp_lock::integrated {
bool start_edge();
bool edge_slot_available(int slot);
bool edge_transport_live();
void edge_key(char key);
bool edge_screen(char (&top)[17], char (&bottom)[17]);
void edge_held_open(bool active);
void edge_exit();
void edge_setup_button();
bool edge_pairing_enabled();
bool edge_provision_allowed();
void edge_network(bool connected, std::int64_t utc, std::int64_t uncertainty);
std::string edge_report(std::string_view heartbeat);
void edge_downlink(std::string_view json, std::string_view channel, const SessionView &);
unsigned edge_changes();
} // namespace tcp_lock::integrated
