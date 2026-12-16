#include <fcntl.h>
#include <unistd.h>

#include "esp_system.h"
#include "esp_wifi.h"
#include "freertos/task.h"

#include "device.hpp"

namespace tcp_lock {
using namespace board;
constexpr int MAX_EVENTS = 50;

void Device::egress(Millis tick) {
    grant(tick);
    const auto now = clock_.now(tick);
    auto item = object();
    put(item.get(), "kind", "LOCAL_EGRESS");
    put(item.get(), "event_id", uuid());
    if (now) put(item.get(), "occurred_at", utc(now));
    else cJSON_AddNullToObject(item.get(), "occurred_at");
    std::puts(persist_event(std::move(item)) ? "EGRESS QUEUED" : "EGRESS QUEUE_FAILED");
}

void Device::start() {
    setvbuf(stdout, nullptr, _IOLBF, 0);
    fcntl(STDIN_FILENO, F_SETFL, O_NONBLOCK);
    storage_.start();
    auto load_list = [this](const char* name, bool& valid) {
        auto raw = storage_.read(name, valid);
        auto value = raw.empty() ? array() : parse(raw);
        valid = valid && cJSON_IsArray(value.get());
        if (!valid) return array();
        return value;
    };
    queue_ = load_list("events", queue_ok_);
    receipts_ = load_list("receipts", receipts_ok_);
    bool valid = true;
    auto config = parse(storage_.read("identity", valid));
    password_ = text(config.get(), "password");
    key_ = text(config.get(), "key");
    if (!text(config.get(), "broker").empty()) broker_ = text(config.get(), "broker");
    if (IsHardware) {
        auto wifi = parse(storage_.read("wifi", valid));
        wifi_ssid_ = text(wifi.get(), "ssid");
        wifi_password_ = text(wifi.get(), "password");
    }
    auto cached = parse(storage_.read("policy", valid));
    if (valid && verify(cached.get(), key_) && text(cached.get(), "device_id") == DeviceId) policy_ = std::move(cached);

    lcd_.start();
    notice("TCP-Lock", 1500);
    if (!MockFingerprint) fingerprint_.start();
    io_begin();
    inbox_ = xQueueCreate(8, sizeof(Frame*));
    if (inbox_ && key_format(password_) && key_format(key_)) transport_begin();
    else std::puts("PROVISION_REQUIRED");
}

void Device::signal(const char* suffix) {
    auto body = envelope();
    put(body.get(), "event_id", uuid());
    put(body.get(), "position", reed_.stable ? "OPEN" : "CLOSED");
    put(body.get(), "actuator", motor_.unlocked ? "UNLOCKED" : "LOCKED");
    if (std::string_view(suffix) == "heartbeat") {
        put(body.get(), "firmware", Firmware);
        cJSON_AddBoolToObject(body.get(), "sensor_ok", true);
        cJSON_AddBoolToObject(body.get(), "actuator_ok", true);
    }
    send(suffix, body.get());
}

bool Device::live() const {
    const auto tick = mono(), now = clock_.now(tick);
    return connected_ && transport_up_ && wifi_allowed_ && policy_active_ && now &&
           now + uncertainty_ < instant(policy_.get(), "expires_at") && tick - applied_ < 25000;
}

void Device::receive(Frame& frame) {
    if (frame.type == Frame::Type::Connected && wifi_allowed_) {
        connected_ = true;
        policy_active_ = false;
        nonce_.clear();
        challenge_ = heartbeat_ = 0;
        std::puts("MQTT CONNECTED");
        return;
    }
    if (frame.type == Frame::Type::Disconnected) {
        connected_ = policy_active_ = false;
        cancel_scan();
        retry_ = mono() + 2000;
        std::puts("MQTT DISCONNECTED");
        return;
    }
    if (!connected_ || !transport_up_ || !wifi_allowed_ ||
        frame.topic.compare(0, TopicPrefix.size(), TopicPrefix) != 0) return;
    auto body = parse(frame.payload);
    if (!cJSON_IsObject(body.get()) || integer(body.get(), "schema_version", 1) != 1 ||
        text(body.get(), "device_id") != DeviceId || text(body.get(), "connection_id") != connection_) return;
    std::string_view suffix(frame.topic);
    suffix.remove_prefix(TopicPrefix.size());
    if (suffix == "clock/response") clock_response(body.get());
    else if (suffix == "policy/sync") policy_response(body.get());
    else if (suffix == "access/response") access_response(body.get());
    else if (suffix == "command") command(body.get());
    else if (suffix == "events/ack") queue_ack(body.get());
}

void Device::clock_response(const cJSON* body) {
    const auto tick = mono(), timestamp = instant(body, "timestamp");
    if (nonce_.empty() || text(body, "nonce") != nonce_ ||
        tick - challenge_ > 2500 || !timestamp || !verify(body, key_)) return;
    const bool initial = !clock_.utc || !policy_active_;
    const auto rtt = tick - challenge_;
    uncertainty_ = rtt + 100;
    clock_ = {timestamp + rtt / 2, tick};
    nonce_.clear();
    if (initial) {
        heartbeat_ = tick;
        signal("heartbeat");
        std::puts("CLOCK VERIFIED");
    }
}

void Device::policy_response(const cJSON* body) {
    const auto tick = mono(), now = clock_.now(tick);
    const auto issued = instant(body, "issued_at"), expires = instant(body, "expires_at");
    const auto version = integer(body, "policy_version", 2147483647);
    if (!now || !issued || issued > now + 5000 || issued < now - 5000 ||
        expires <= now + uncertainty_ || expires <= issued || expires - issued > kCacheMs ||
        version <= std::max(0, integer(policy_.get(), "policy_version", 2147483647)) ||
        !cJSON_IsObject(field(body, "entries")) || !verify(body, key_)) return;
    auto cloned = copy(body);
    if (!cloned || !storage_.save("policy", cloned.get())) return;
    policy_ = std::move(cloned);
    policy_active_ = true;
    applied_ = tick;
    auto ack = envelope();
    cJSON_AddNumberToObject(ack.get(), "policy_version", version);
    put(ack.get(), "status", "APPLIED");
    send("policy/ack", ack.get());
    std::printf("POLICY APPLIED %d\n", version);
}

void Device::scan(int slot) {
    if (!fingerprint_job_.empty()) return;
    notice("Scanning...");
    const auto id = uuid();
    const auto tick = mono(), now = clock_.now(tick);
    if (live()) {
        if (!pending_.empty()) {
            std::puts("SCAN BUSY");
            return;
        }
        auto body = envelope();
        put(body.get(), "request_id", id);
        if (slot) cJSON_AddNumberToObject(body.get(), "fingerprint_id", slot);
        else cJSON_AddNullToObject(body.get(), "fingerprint_id");
        if (send("access/request", body.get())) {
            pending_ = id;
            pending_slot_ = slot;
            pending_is_pin_ = false;
            request_deadline_ = tick + 2000;
            std::puts("SCAN SENT");
            return;
        }
        persist_scan(id, slot, now, 0, "DEVICE_TIMEOUT", {});
        notice("Access denied");
        std::puts("SCAN DENIED DEVICE_TIMEOUT");
        return;
    }
    std::string_view reason = "OFFLINE_POLICY_MISSING", actor;
    const int version = integer(policy_.get(), "policy_version", 2147483647);
    if (policy_) {
        auto entry = field(field(policy_.get(), "entries"), std::to_string(slot).c_str());
        Credential user;
        if (entry && !read_credential(entry, user)) reason = "OFFLINE_POLICY_UNTRUSTED";
        else if (tick < cooldown_until_) reason = "DEVICE_LOCKOUT";
        else {
            const bool allow = yes(policy_.get(), "offline_allowed") && !yes(policy_.get(), "dual") &&
                               text(policy_.get(), "mode") == "NORMAL";
            reason = decide(entry ? &user : nullptr, allow, instant(policy_.get(), "cooldown_until"),
                            instant(policy_.get(), "expires_at"), now, now + uncertainty_);
            if (entry) actor = text(entry, "user_id");
        }
    }
    if (!now) reason = "CLOCK_UNTRUSTED";
    const bool saved = now && persist_scan(id, slot, now, std::max(0, version), reason, actor);
    if (now && !saved) reason = "QUEUE_FULL";
    if (reason == "ACCESS_GRANTED") {
        failures_.clear();
        grant(tick);
    }
    else if (saved && (reason == "NO_PERMISSION" || reason == "UNKNOWN_FINGERPRINT" ||
             reason == "USER_DISABLED" || reason == "OUTSIDE_SCHEDULE" || reason == "TEMP_ACCESS_EXPIRED")) {
        failures_.erase(std::remove_if(failures_.begin(), failures_.end(),
            [tick](Millis at){ return tick - at >= 60000; }), failures_.end());
        failures_.push_back(tick);
        if (failures_.size() >= 3) {
            buzz(tick, 30000);
            failures_.clear();
        }
    }
    notice(reason == "ACCESS_GRANTED" ? "Access granted" : "Access denied");
    std::printf("SCAN %s %s\n", reason == "ACCESS_GRANTED" ? "GRANTED" : "DENIED",
                std::string(reason).c_str());
}

void Device::submit_pin(std::string_view pin) {
    if (!pin_format(pin)) {
        notice("PIN too short");
        std::puts("PIN DENIED INVALID_FORMAT");
        return;
    }
    notice("Checking PIN...");
    const auto digest = hmac_hex(std::string("pin:") + std::string(pin), key_);
    if (digest.empty()) {
        notice("Access denied");
        std::puts("PIN DENIED PROVISION_REQUIRED");
        return;
    }
    const auto id = uuid();
    const auto tick = mono(), now = clock_.now(tick);
    if (live()) {
        if (!pending_.empty()) {
            std::puts("PIN BUSY");
            return;
        }
        auto body = envelope();
        put(body.get(), "request_id", id);
        cJSON_AddNullToObject(body.get(), "fingerprint_id");
        put(body.get(), "pin_digest", digest);
        if (send("access/request", body.get())) {
            pending_ = id;
            pending_slot_ = 0;
            pending_is_pin_ = true;
            request_deadline_ = tick + 2000;
            std::puts("PIN SENT");
            return;
        }
        persist_scan(id, 0, now, 0, "DEVICE_TIMEOUT", {}, true);
        notice("Access denied");
        std::puts("PIN DENIED DEVICE_TIMEOUT");
        return;
    }
    std::string_view reason = "OFFLINE_POLICY_MISSING", actor;
    const int version = integer(policy_.get(), "policy_version", 2147483647);
    if (policy_) {
        auto entry = field(field(policy_.get(), "pins"), digest.c_str());
        Credential user;
        if (entry && !read_credential(entry, user)) reason = "OFFLINE_POLICY_UNTRUSTED";
        else if (tick < cooldown_until_) reason = "DEVICE_LOCKOUT";
        else {
            const bool allow = yes(policy_.get(), "offline_allowed") && !yes(policy_.get(), "dual") &&
                               text(policy_.get(), "mode") == "NORMAL";
            reason = decide(entry ? &user : nullptr, allow, instant(policy_.get(), "cooldown_until"),
                            instant(policy_.get(), "expires_at"), now, now + uncertainty_, "UNKNOWN_PIN");
            if (entry) actor = text(entry, "user_id");
        }
    }
    if (!now) reason = "CLOCK_UNTRUSTED";
    const bool saved = now && persist_scan(id, 0, now, std::max(0, version), reason, actor, true);
    if (now && !saved) reason = "QUEUE_FULL";
    if (reason == "ACCESS_GRANTED") {
        failures_.clear();
        grant(tick);
    }
    else if (saved && (reason == "NO_PERMISSION" || reason == "UNKNOWN_PIN" ||
             reason == "USER_DISABLED" || reason == "OUTSIDE_SCHEDULE" || reason == "TEMP_ACCESS_EXPIRED")) {
        failures_.erase(std::remove_if(failures_.begin(), failures_.end(),
            [tick](Millis at){ return tick - at >= 60000; }), failures_.end());
        failures_.push_back(tick);
        if (failures_.size() >= 3) {
            buzz(tick, 30000);
            failures_.clear();
        }
    }
    notice(reason == "ACCESS_GRANTED" ? "Access granted" : "Access denied");
    std::printf("PIN %s %s\n", reason == "ACCESS_GRANTED" ? "GRANTED" : "DENIED",
                std::string(reason).c_str());
}

void Device::access_response(const cJSON* body) {
    const auto tick = mono(), now = clock_.now(tick);
    if (pending_.empty() || text(body, "request_id") != pending_ || !now) return;
    if (tick >= request_deadline_) {
        cancel_scan();
        return;
    }
    const bool is_pin = pending_is_pin_;
    pending_.clear();
    pending_is_pin_ = false;
    auto result = text(body, "result"), reason = text(body, "reason");
    if (result == "GRANTED" && now + uncertainty_ < instant(body, "expires_at")) {
        failures_.clear();
        grant(tick);
    }
    else if (result == "GRANTED") {
        result = "DENIED";
        reason = "REQUEST_EXPIRED";
    }
    buzz(tick, std::min<Millis>(30000, instant(body, "cooldown_until") - now));
    notice(result == "GRANTED" ? "Access granted" : result == "PENDING" ? "Place finger/PIN" : "Access denied");
    std::printf("%s %s %s\n", is_pin ? "PIN" : "SCAN", std::string(result).c_str(), std::string(reason).c_str());
}

void Device::cancel_scan() {
    if (pending_.empty()) return;
    const bool is_pin = pending_is_pin_;
    if (auto at = clock_.now(mono())) persist_scan(pending_, pending_slot_, at, 0, "DEVICE_TIMEOUT", {}, is_pin);
    pending_.clear();
    pending_is_pin_ = false;
    notice("Access denied");
    std::printf("%s DENIED DEVICE_TIMEOUT\n", is_pin ? "PIN" : "SCAN");
}

bool Device::persist_scan(const std::string& id, int slot, Millis at, int version,
                          std::string_view reason, std::string_view actor, bool is_pin) {
    if (!queue_ok_ || cJSON_GetArraySize(queue_.get()) >= MAX_EVENTS) return false;
    auto item = object();
    put(item.get(), "event_id", id);
    put(item.get(), "occurred_at", utc(at));
    cJSON_AddNumberToObject(item.get(), "policy_version", version);
    if (slot) cJSON_AddNumberToObject(item.get(), "fingerprint_id", slot);
    else cJSON_AddNullToObject(item.get(), "fingerprint_id");
    put(item.get(), "auth_method", is_pin ? "PIN" : "FINGERPRINT");
    if (!actor.empty()) put(item.get(), "user_id", actor);
    else cJSON_AddNullToObject(item.get(), "user_id");
    put(item.get(), "result", reason == "ACCESS_GRANTED" ? "GRANTED" : "DENIED");
    put(item.get(), "reason", reason);
    return persist_event(std::move(item));
}

bool Device::persist_event(Json item) {
    if (!item || !queue_ok_ || cJSON_GetArraySize(queue_.get()) >= MAX_EVENTS) return false;
    auto revised = copy(queue_.get());
    if (!revised) return false;
    cJSON_AddItemToArray(revised.get(), item.release());
    if (!storage_.save("events", revised.get())) return false;
    queue_ = std::move(revised);
    return true;
}

void Device::queue_ack(const cJSON* body) {
    auto ids = field(body, "event_ids");
    if (!queue_ok_ || !cJSON_IsArray(ids) || cJSON_GetArraySize(ids) > 20) return;
    auto revised = array();
    if (!revised) return;
    const cJSON* item = nullptr;
    cJSON_ArrayForEach(item, queue_.get()) {
        bool found = false;
        const cJSON* id = nullptr;
        cJSON_ArrayForEach(id, ids) {
            auto value = cJSON_GetStringValue(id);
            if (value && value == text(item, "event_id")) found = true;
        }
        if (!found) {
            auto cloned = copy(item);
            if (!cloned) return;
            cJSON_AddItemToArray(revised.get(), cloned.release());
        }
    }
    if (cJSON_GetArraySize(revised.get()) != cJSON_GetArraySize(queue_.get()) &&
        storage_.save("events", revised.get())) queue_ = std::move(revised);
}

bool Device::remember(const std::string& id, Millis expires, Millis now) {
    if (!receipts_ok_) return false;
    auto revised = array();
    if (!revised) return false;
    const cJSON* receipt = nullptr;
    cJSON_ArrayForEach(receipt, receipts_.get()) {
        if (instant(receipt, "expires") <= now) continue;
        if (text(receipt, "id") == id) return false;
        auto cloned = copy(receipt);
        if (!cloned) return false;
        cJSON_AddItemToArray(revised.get(), cloned.release());
    }
    auto item = object();
    if (!item || cJSON_GetArraySize(revised.get()) >= 16) return false;
    put(item.get(), "id", id);
    put(item.get(), "expires", utc(expires));
    cJSON_AddItemToArray(revised.get(), item.release());
    if (!storage_.save("receipts", revised.get())) return false;
    receipts_ = std::move(revised);
    return true;
}

void Device::command_ack(const std::string& id, const char* status, const char* reason) {
    auto reply = envelope();
    put(reply.get(), "command_id", id);
    put(reply.get(), "status", status);
    if (reason) put(reply.get(), "reason", reason);
    send("command/ack", reply.get());
    std::printf("COMMAND %s\n", status);
}

void Device::fingerprint_tick(Millis tick) {
    if (!fingerprint_job_.empty() && (!transport_up_ || !wifi_allowed_ || tick >= fingerprint_deadline_))
        fingerprint_.cancel();
    As608::Result result;
    for (int i = 0; i < 6 && fingerprint_.poll(result); ++i) {
        switch (result.event) {
            case As608::Event::Scan: scan(result.slot); break;
            case As608::Event::Scanning: notice("Scanning..."); break;
            case As608::Event::PlaceFinger: notice("Place finger", 30000); break;
            case As608::Event::LiftFinger: notice("Lift finger", 30000); break;
            case As608::Event::Fault:
                std::printf("AS608 %s\n", result.reason);
                notice("Sensor error");
                break;
            case As608::Event::Complete:
                if (fingerprint_job_.empty()) break;
                command_ack(fingerprint_job_, result.reason ? "FAILED" : "EXECUTED", result.reason);
                fingerprint_job_.clear();
                notice(result.reason ? "Sensor error" : "TCP-Lock");
                signal("heartbeat");
                break;
        }
    }
}

void Device::command(const cJSON* body) {
    const auto tick = mono(), now = clock_.now(tick), expires = instant(body, "expires_at");
    const auto id = std::string(text(body, "command_id"));
    const auto kind = text(body, "kind");
    const auto max_ttl = !MockFingerprint && kind == "ENROLL" ? 60000 :
        !MockFingerprint && kind == "DELETE_FINGERPRINT" ? 10000 : 5000;
    if (!live() || !is_uuid(id) || expires <= now + uncertainty_ ||
        expires - now > max_ttl + uncertainty_ + 5000 ||
        (kind != "REMOTE_UNLOCK" && kind != "REMOTE_LOCK" && kind != "ENROLL" && kind != "DELETE_FINGERPRINT") ||
        !remember(id, expires, now)) {
        std::printf("COMMAND REJECTED live=%d dt=%lld ttl=%lld unc=%lld\n",
            live() ? 1 : 0, static_cast<long long>(expires - now),
            static_cast<long long>(max_ttl), static_cast<long long>(uncertainty_));
        return;
    }
    const char* failure = nullptr;
    if (kind == "REMOTE_UNLOCK") {
        if (text(policy_.get(), "mode") != "NORMAL" || yes(policy_.get(), "dual") ||
            tick < cooldown_until_ || now < instant(policy_.get(), "cooldown_until")) failure = "POLICY_BLOCKED";
        else grant(tick);
    } else if (kind == "REMOTE_LOCK") {
        if (reed_.stable) failure = "DOOR_OPEN";
        else if (motor_.lock()) {
            render_actuator();
            signal("door/state");
        }
    } else {
        const auto slot = integer(body, "fingerprint_id", 65535);
        if (slot < 1) failure = "INVALID_SLOT";
        else if (MockFingerprint) failure = kind != "ENROLL" ? "UNSUPPORTED" : enroll_ok_ ? nullptr : "ENROLL_FAILED";
        else if (!fingerprint_job_.empty() || !pending_.empty()) failure = "SENSOR_BUSY";
        else if (kind == "ENROLL" && field(field(policy_.get(), "entries"), std::to_string(slot).c_str()))
            failure = "POLICY_NOT_READY";
        else {
            fingerprint_deadline_ = tick + expires - now - uncertainty_;
            const auto mode = kind == "ENROLL" ? As608::Mode::Enroll : As608::Mode::Delete;
            if (fingerprint_.begin(mode, slot, fingerprint_deadline_)) {
                fingerprint_job_ = id;
                command_ack(id, "ACCEPTED");
                return;
            }
            failure = "SENSOR_OFFLINE";
        }
    }
    command_ack(id, failure ? "FAILED" : "EXECUTED", failure);
    if (kind == "ENROLL") signal("heartbeat");
}

bool Device::configure_wifi(std::string_view values) {
    const auto space = values.find(' ');
    if (space == std::string_view::npos) return false;
    const auto decode = [](std::string_view hex, size_t max, std::string& out) {
        if (hex == "-") return true;
        if (hex.empty() || hex.size() % 2 || hex.size() / 2 > max) return false;
        for (size_t i = 0; i < hex.size(); i += 2) {
            const auto hi = std::string_view("0123456789abcdef").find(hex[i]);
            const auto lo = std::string_view("0123456789abcdef").find(hex[i + 1]);
            if (hi > 15 || lo > 15 || (!hi && !lo)) return false;
            out += static_cast<char>((hi << 4) | lo);
        }
        return true;
    };
    std::string ssid, password;
    if (!decode(values.substr(0, space), 32, ssid) || ssid.empty() ||
        !decode(values.substr(space + 1), 63, password) || (!password.empty() && password.size() < 8)) return false;
    auto config = object();
    put(config.get(), "ssid", ssid);
    put(config.get(), "password", password);
    if (!storage_.save("wifi", config.get())) return false;
    wifi_ssid_ = std::move(ssid);
    wifi_password_ = std::move(password);
    if (key_format(password_) && key_format(key_)) transport_begin();
    return true;
}

void Device::poll_serial() {
    char ch;
    for (int n = 0; n < 32 && read(STDIN_FILENO, &ch, 1) == 1; ++n) {
        if (ch == '\r') continue;
        if (ch != '\n') {
            if (serial_.size() < 544) serial_ += ch;
            continue;
        }
        auto line = std::move(serial_);
        serial_.clear();
        if (IsHardware && !wifi_started_ && line.compare(0, 12, "wifi-config ") == 0) {
            std::puts(configure_wifi(std::string_view(line).substr(12)) ? "WIFI CONFIGURED" : "WIFI CONFIG FAILED");
        } else if (line.compare(0, 10, "provision ") == 0 && !wifi_started_) {
            const auto split = line.find(' ', 10);
            if (split != std::string::npos) {
                const auto broker_pos = line.find(' ', split + 1);
                auto password = line.substr(10, split - 10);
                auto key = line.substr(split + 1, broker_pos - split - 1);
                auto broker = broker_pos == std::string::npos ? LocalBroker : line.substr(broker_pos + 1);
                const auto host = std::string_view(broker).substr(std::min<size_t>(broker.size(), 8));
                const bool tls = broker.compare(0, 8, "mqtts://") == 0 && !host.empty() &&
                    host.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-:") ==
                        std::string_view::npos;
                if (key_format(password) && key_format(key) && (tls || (!IsHardware && broker == LocalBroker))) {
                    auto values = object();
                    put(values.get(), "password", password);
                    put(values.get(), "key", key);
                    put(values.get(), "broker", broker);
                    if (storage_.save("identity", values.get())) {
                        password_ = std::move(password);
                        key_ = std::move(key);
                        broker_ = std::move(broker);
                        transport_begin();
                        std::puts("PROVISIONED");
                        continue;
                    }
                }
            }
            std::puts("PROVISION_FAILED");
        } else if (MockFingerprint && line.compare(0, 5, "scan ") == 0) {
            const auto slot = line.substr(5);
            if (slot == "unknown") scan(0);
            else if (!slot.empty() && slot.size() <= 5) {
                const int value = digits(slot, 0, slot.size());
                if (value >= 1 && value <= 65535) scan(value);
            }
        } else if (!IsHardware && line.compare(0, 4, "pin ") == 0) {
            submit_pin(std::string_view(line).substr(4));
        } else if (line == "wifi off" && wifi_started_ && wifi_allowed_) {
            wifi_allowed_ = false;
            connected_ = policy_active_ = false;
            cancel_scan();
            auto offline = envelope();
            put(offline.get(), "status", "OFFLINE");
            const auto payload = dump(offline.get());
            if (mqtt_ && transport_up_) {
                esp_mqtt_client_publish(mqtt_, (TopicPrefix + "availability").c_str(),
                                        payload.c_str(), payload.size(), 0, 0);
            }
            transport_up_ = false;
            if (mqtt_) esp_mqtt_client_destroy(mqtt_);
            mqtt_ = nullptr;
            retry_ = 0;
            esp_wifi_disconnect();
            std::puts("WIFI OFF");
        } else if (line == "wifi on" && !wifi_allowed_) {
            wifi_allowed_ = true;
            wifi_started_at_ = mono();
            esp_wifi_connect();
            retry_ = mono();
            std::puts("WIFI ON");
        } else if (MockFingerprint && (line == "enroll ok" || line == "enroll fail")) {
            enroll_ok_ = line == "enroll ok";
        } else if (line == "restart") {
            esp_restart();
        } else if (line == "status") {
            std::printf("STATUS mqtt=%s sensor=%s actuator=%s queue=%d\n",
                live() ? "ONLINE" : "OFFLINE", reed_.stable ? "OPEN" : "CLOSED",
                motor_.unlocked ? "UNLOCKED" : "LOCKED", cJSON_GetArraySize(queue_.get()));
        }
    }
}

void Device::run() {
    for (;;) {
        Frame* frame = nullptr;
        for (int i = 0; i < 4 && inbox_ && xQueueReceive(inbox_, &frame, 0) == pdTRUE; ++i) {
            std::unique_ptr<Frame> cleanup(frame);
            receive(*frame);
        }
        const auto tick = mono();
        io_tick(tick);
        fingerprint_tick(tick);
        display_tick(tick);
        poll_serial();
        transport_tick(tick);
        if (!pending_.empty() && tick >= request_deadline_) cancel_scan();
        if (connected_ && wifi_allowed_) {
            const auto now = clock_.now(tick);
            if ((!now || !policy_active_ || tick - clock_.anchor >= 5000) && tick - challenge_ >= 2600) {
                auto body = envelope();
                nonce_ = uuid();
                challenge_ = tick;
                put(body.get(), "nonce", nonce_);
                send("clock/request", body.get());
            }
            if (now && tick - heartbeat_ >= 10000) {
                heartbeat_ = tick;
                signal("heartbeat");
            }
            if (live() && tick - sync_ >= 1000 && cJSON_GetArraySize(queue_.get())) {
                sync_ = tick;
                auto body = envelope();
                auto events = array();
                const cJSON* item = nullptr;
                int count = 0;
                cJSON_ArrayForEach(item, queue_.get()) {
                    if (count++ >= 20) break;
                    auto cloned = copy(item);
                    if (!cloned) break;
                    cJSON_AddItemToArray(events.get(), cloned.release());
                }
                if (cJSON_GetArraySize(events.get())) {
                    cJSON_AddItemToObject(body.get(), "events", events.release());
                    send("events/sync", body.get());
                }
            }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}
}

extern "C" void app_main() {
    static tcp_lock::Device device;
    device.start();
    device.run();
}
