#include "iot_telemetry.h"

#include <cJSON.h>
#include <memory>
#include "iot_wire.h"

namespace tcp_lock {
namespace {

using Json = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;

bool valid(const Observation& sample) {
    return sample.initialized && sample.sensor_ok.has_value() && sample.actuator_ok.has_value() &&
           (sample.position == DoorPosition::open || sample.position == DoorPosition::closed) &&
           (!sample.actuator || sample.actuator == ActuatorCommand::locked || sample.actuator == ActuatorCommand::unlocked);
}

Json envelope(const SessionView& session) {
    Json json(nullptr, cJSON_Delete);
    const auto date = format_wire_utc(session.time.utc_us);
    if (!valid_device_id(session.device) || !valid_wire_uuid(session.connection) || date.empty() ||
        session.time.uncertainty_us < 0 || session.time.uncertainty_us >= 5'000'000) return json;
    json.reset(cJSON_CreateObject());
    if (!json || !cJSON_AddNumberToObject(json.get(), "schema_version", 1) ||
        !cJSON_AddStringToObject(json.get(), "device_id", session.device.c_str()) ||
        !cJSON_AddStringToObject(json.get(), "connection_id", session.connection.c_str()) ||
        !cJSON_AddStringToObject(json.get(), "timestamp", date.c_str())) json.reset();
    return json;
}

std::optional<std::string> encode(const Json& json) {
    const std::unique_ptr<char, decltype(&cJSON_free)> encoded(cJSON_PrintUnformatted(json.get()), cJSON_free);
    if (!encoded) return std::nullopt;
    return canonical_unsigned(encoded.get());
}

bool add_door(cJSON* json, const Observation& sample, std::string_view event_id) {
    if (!json || !valid(sample) || !valid_wire_uuid(event_id)) return false;
    const std::string id(event_id);
    return cJSON_AddStringToObject(json, "event_id", id.c_str()) &&
           cJSON_AddStringToObject(json, "position", sample.position == DoorPosition::open ? "OPEN" : "CLOSED") &&
           (sample.actuator ? cJSON_AddStringToObject(json, "actuator", sample.actuator == ActuatorCommand::locked ? "LOCKED" : "UNLOCKED") :
                              cJSON_AddNullToObject(json, "actuator"));
}

}  // namespace

std::optional<std::string> heartbeat_json(const SessionView& session, const Observation& sample,
                                          std::string_view firmware, std::string_view event_id) {
    auto json = envelope(session);
    if (firmware.empty() || firmware.size() > 64 || firmware.find('\0') != firmware.npos ||
        !add_door(json.get(), sample, event_id)) return std::nullopt;
    const std::string version(firmware);
    if (!cJSON_AddStringToObject(json.get(), "firmware", version.c_str()) ||
        !cJSON_AddBoolToObject(json.get(), "sensor_ok", *sample.sensor_ok) ||
        !cJSON_AddBoolToObject(json.get(), "actuator_ok", *sample.actuator_ok)) return std::nullopt;
    return encode(json);
}

std::optional<std::string> door_state_json(const SessionView& session, const Observation& sample,
                                           std::string_view event_id) {
    const auto json = envelope(session);
    if (!add_door(json.get(), sample, event_id)) return std::nullopt;
    return encode(json);
}

std::optional<std::string> policy_rejection(const SessionView& session, std::string_view policy, std::string_view key) {
    const auto json = envelope(session);
    if (!json) return std::nullopt;
    const auto version = verified_policy_version(policy, session, key);
    if (!version || !cJSON_AddNumberToObject(json.get(), "policy_version", *version) ||
        !cJSON_AddStringToObject(json.get(), "status", "REJECTED")) return std::nullopt;
    return encode(json);
}

void Telemetry::service(const std::optional<SessionView>& session, const Observation& sample,
                        std::string_view firmware, std::int64_t now,
                        const NewEventId& event_id, const PublishTelemetry& publish) {
    if (!session || session_ != session->connection) {
        session_ = session ? session->connection : "";
        sent_.reset();
        last_heartbeat_.reset();
        heartbeat_at_ = retry_at_ = 0;
    }
    if (!session || !valid(sample) || now < retry_at_ || !sample.sampled_at_us ||
        *sample.sampled_at_us < 0 || *sample.sampled_at_us > now || now - *sample.sampled_at_us >= 2'000'000) return;
    const bool health_changed = !last_heartbeat_ || last_heartbeat_->sensor_ok != sample.sensor_ok ||
                                last_heartbeat_->actuator_ok != sample.actuator_ok;
    const bool changed = sent_ && (sent_->position != sample.position || sent_->actuator != sample.actuator);
    bool success = true;
    if (health_changed || now >= heartbeat_at_) {
        const auto heartbeat = heartbeat_json(*session, sample, firmware, event_id());
        if (heartbeat && publish("heartbeat", *heartbeat, 5)) {
            heartbeat_at_ = now + 10'000'000;
            last_heartbeat_ = sample;
            if (!sent_) sent_ = sample;
        } else {
            success = false;
        }
    }
    // DoorReport has no health flags; publish the reed/actuator state independently of peripheral health.
    if (changed && (success || !health_changed)) {
        const auto door = door_state_json(*session, sample, event_id());
        if (door && publish("door/state", *door, 5)) sent_ = sample;
        else success = false;
    }
    if (!success) retry_at_ = now + 250'000;
}

}  // namespace tcp_lock
