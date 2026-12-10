#pragma once

#include <functional>
#include "iot_clock.h"

namespace tcp_lock {

enum class DoorPosition { open, closed };
enum class ActuatorCommand { locked, unlocked };

// Sample from the embedded task. The actuator value comes from the command state.
struct Observation {
    bool initialized = false;
    std::optional<DoorPosition> position;
    std::optional<ActuatorCommand> actuator;
    std::optional<bool> sensor_ok;
    std::optional<bool> actuator_ok;
    std::optional<std::int64_t> sampled_at_us;
};

using PublishTelemetry = std::function<bool(std::string_view, std::string_view, unsigned)>;
using NewEventId = std::function<std::string()>;

class Telemetry {
public:
    void service(const std::optional<SessionView>& session, const Observation& sample,
                 std::string_view firmware, std::int64_t monotonic_us,
                 const NewEventId& event_id, const PublishTelemetry& publish);
private:
    std::string session_;
    std::optional<Observation> sent_;
    std::optional<Observation> last_heartbeat_;
    std::int64_t heartbeat_at_ = 0;
    std::int64_t retry_at_ = 0;
};

std::optional<std::string> heartbeat_json(const SessionView&, const Observation&, std::string_view firmware,
                                          std::string_view event_id);
std::optional<std::string> door_state_json(const SessionView&, const Observation&, std::string_view event_id);
std::optional<std::string> policy_rejection(const SessionView&, std::string_view policy, std::string_view key);

}  // namespace tcp_lock
