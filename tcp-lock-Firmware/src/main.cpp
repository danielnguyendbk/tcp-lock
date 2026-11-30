#include <atomic>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>

#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "mqtt_client.h"

#include "wire.hpp"

namespace {
using namespace tcp_lock;
constexpr char DEVICE[] = "SIM-WOKWI";
constexpr char PREFIX[] = "iot/v1/devices/SIM-WOKWI/";
constexpr char BROKER[] = "mqtt://host.wokwi.internal:18886";
constexpr gpio_num_t REED = GPIO_NUM_27;
constexpr gpio_num_t SCAN_PINS[] = {GPIO_NUM_32, GPIO_NUM_33, GPIO_NUM_25};
constexpr int SCAN_IDS[] = {12, 13, 0};
constexpr int MAX_EVENTS = 50;

struct Frame {
    enum class Type { Connected, Disconnected, Data };
    Type type;
    std::string topic;
    std::string payload;
};

class Device {
public:
    void start();
    void run();

private:
    Storage storage_;
    Json queue_ = array(), receipts_ = array(), policy_ = json(nullptr);
    bool queue_ok_ = true, receipts_ok_ = true, connected_ = false, policy_active_ = false, enroll_ok_ = true;
    std::atomic_bool wifi_allowed_{true};
    Clock clock_;
    Actuator motor_;
    Button reed_, buttons_[3];
    QueueHandle_t inbox_ = nullptr;
    esp_mqtt_client_handle_t mqtt_ = nullptr;
    std::string rx_topic_, rx_, password_, key_, connection_, nonce_, pending_, serial_;
    Millis uncertainty_ = 0, challenge_ = 0, heartbeat_ = 0, applied_ = 0, sync_ = 0, request_deadline_ = 0;
    Millis cooldown_until_ = 0, buzzer_until_ = 0;
    int pending_slot_ = 0;
    std::vector<Millis> failures_;

    void io_begin();
    void io_tick(Millis tick);
    void grant(Millis tick);
    void buzz(Millis tick, Millis cooldown);
    void signal(const char* topic);
    void transport_begin();
    void poll_serial();
    void scan(int slot);
    void cancel_scan();
    void receive(Frame& frame);
    void clock_response(const cJSON* body);
    void policy_response(const cJSON* body);
    void access_response(const cJSON* body);
    void command(const cJSON* body);
    void queue_ack(const cJSON* body);
    bool persist_scan(const std::string& id, int slot, Millis at, int version,
                      std::string_view reason, std::string_view actor);
    bool remember(const std::string& id, Millis expires, Millis now);
    bool live() const;
    Json envelope() const;
    bool send(const char* topic, const cJSON* body);
    static void mqtt_event(void* arg, esp_event_base_t, int32_t id, void* data);
    static void wifi_event(void* arg, esp_event_base_t, int32_t, void*);
};

void level(ledc_channel_t channel, uint32_t duty) {
    ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, duty);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, channel);
}

void Device::io_begin() {
    gpio_config_t inputs{};
    inputs.pin_bit_mask = (1ULL << REED) | (1ULL << SCAN_PINS[0]) |
                          (1ULL << SCAN_PINS[1]) | (1ULL << SCAN_PINS[2]);
    inputs.mode = GPIO_MODE_INPUT;
    inputs.pull_up_en = GPIO_PULLUP_ENABLE;
    ESP_ERROR_CHECK(gpio_config(&inputs));
    reed_.stable = reed_.last = gpio_get_level(REED) != 0;

    ledc_timer_config_t timer{};
    timer.speed_mode = LEDC_LOW_SPEED_MODE;
    timer.duty_resolution = LEDC_TIMER_13_BIT;
    timer.timer_num = LEDC_TIMER_0;
    timer.freq_hz = 50;
    timer.clk_cfg = LEDC_AUTO_CLK;
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    ledc_channel_config_t pwm{};
    pwm.gpio_num = GPIO_NUM_18;
    pwm.speed_mode = LEDC_LOW_SPEED_MODE;
    pwm.channel = LEDC_CHANNEL_0;
    pwm.timer_sel = LEDC_TIMER_0;
    pwm.duty = 410;
    ESP_ERROR_CHECK(ledc_channel_config(&pwm));

    timer.duty_resolution = LEDC_TIMER_10_BIT;
    timer.timer_num = LEDC_TIMER_1;
    timer.freq_hz = 2200;
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    pwm.gpio_num = GPIO_NUM_26;
    pwm.channel = LEDC_CHANNEL_1;
    pwm.timer_sel = LEDC_TIMER_1;
    pwm.duty = 0;
    ESP_ERROR_CHECK(ledc_channel_config(&pwm));
    std::puts("ACTUATOR LOCKED");
    std::printf("SENSOR %s\n", reed_.stable ? "OPEN" : "CLOSED");
}

void Device::io_tick(Millis now) {
    if (motor_.tick(now)) {
        level(LEDC_CHANNEL_0, 410);
        std::puts("ACTUATOR LOCKED");
        signal("door/state");
    }
    if (buzzer_until_ && now >= buzzer_until_) {
        buzzer_until_ = 0;
        level(LEDC_CHANNEL_1, 0);
    }
    if (reed_.poll(gpio_get_level(REED) != 0, now)) {
        std::printf("SENSOR %s\n", reed_.stable ? "OPEN" : "CLOSED");
        signal("door/state");
    }
    for (int i = 0; i < 3; ++i) {
        if (buttons_[i].poll(gpio_get_level(SCAN_PINS[i]) == 0, now) && buttons_[i].stable) scan(SCAN_IDS[i]);
    }
}

void Device::grant(Millis now) {
    motor_.grant(now);
    failures_.clear();
    level(LEDC_CHANNEL_0, 819);
    std::puts("ACTUATOR UNLOCKED");
    signal("door/state");
}

void Device::buzz(Millis tick, Millis cooldown) {
    if (cooldown <= 0 || tick + cooldown <= cooldown_until_ + 1000) return;
    cooldown_until_ = tick + cooldown;
    buzzer_until_ = tick + 800;
    level(LEDC_CHANNEL_1, 512);
    std::puts("BUZZER");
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
    auto cached = parse(storage_.read("policy", valid));
    if (valid && verify(cached.get(), key_) && text(cached.get(), "device_id") == DEVICE) policy_ = std::move(cached);

    io_begin();
    inbox_ = xQueueCreate(8, sizeof(Frame*));
    if (inbox_ && key_format(password_) && key_format(key_)) transport_begin();
    else std::puts("PROVISION_REQUIRED");
}

void Device::wifi_event(void* arg, esp_event_base_t, int32_t, void*) {
    if (static_cast<Device*>(arg)->wifi_allowed_) esp_wifi_connect();
}

void Device::transport_begin() {
    if (mqtt_ || !inbox_) return;
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    if (!esp_netif_create_default_wifi_sta()) return;
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_DISCONNECTED, wifi_event, this));
    wifi_config_t wifi{};
    std::memcpy(wifi.sta.ssid, "Wokwi-GUEST", sizeof("Wokwi-GUEST"));
    wifi.sta.channel = 6;
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_connect());

    esp_mqtt_client_config_t cfg{};
    cfg.broker.address.uri = BROKER;
    cfg.credentials.username = DEVICE;
    cfg.credentials.authentication.password = password_.c_str();
    cfg.session.protocol_ver = MQTT_PROTOCOL_V_5;
    cfg.session.keepalive = 10;
    cfg.network.timeout_ms = 2500;
    cfg.network.reconnect_timeout_ms = 2000;
    cfg.buffer.size = 4096;
    mqtt_ = esp_mqtt_client_init(&cfg);
    if (!mqtt_) return;
    ESP_ERROR_CHECK(esp_mqtt_client_register_event(mqtt_, MQTT_EVENT_ANY, mqtt_event, this));
    ESP_ERROR_CHECK(esp_mqtt_client_start(mqtt_));
}

void Device::mqtt_event(void* arg, esp_event_base_t, int32_t id, void* data) {
    auto& self = *static_cast<Device*>(arg);
    auto event = static_cast<esp_mqtt_event_handle_t>(data);
    std::unique_ptr<Frame> frame;
    if (id == MQTT_EVENT_CONNECTED) {
        for (const char* suffix : {"clock/response", "policy/sync", "access/response", "command", "events/ack"}) {
            esp_mqtt_client_subscribe(event->client, (std::string(PREFIX) + suffix).c_str(), 1);
        }
        frame = std::make_unique<Frame>(Frame{Frame::Type::Connected, {}, {}});
    } else if (id == MQTT_EVENT_DISCONNECTED) {
        self.rx_topic_.clear();
        self.rx_.clear();
        frame = std::make_unique<Frame>(Frame{Frame::Type::Disconnected, {}, {}});
    } else if (id == MQTT_EVENT_DATA) {
        if (event->retain || event->total_data_len <= 0 || event->current_data_offset < 0 ||
            event->data_len < 0 || static_cast<size_t>(event->total_data_len) > MAX_PACKET) return;
        if (event->current_data_offset == 0) {
            self.rx_topic_.assign(event->topic, event->topic_len);
            self.rx_.clear();
        }
        if (static_cast<size_t>(event->current_data_offset) != self.rx_.size() ||
            event->data_len > event->total_data_len - event->current_data_offset) return;
        self.rx_.append(event->data, event->data_len);
        if (self.rx_.size() != static_cast<size_t>(event->total_data_len)) return;
        frame = std::make_unique<Frame>(Frame{Frame::Type::Data, std::move(self.rx_topic_), std::move(self.rx_)});
    }
    if (frame) {
        Frame* raw = frame.get();
        if (xQueueSend(self.inbox_, &raw, 0) == pdTRUE) frame.release();
    }
}

Json Device::envelope() const {
    auto body = object();
    cJSON_AddNumberToObject(body.get(), "schema_version", 1);
    put(body.get(), "device_id", DEVICE);
    put(body.get(), "connection_id", connection_);
    if (auto now = clock_.now(mono())) put(body.get(), "timestamp", utc(now));
    return body;
}

bool Device::send(const char* suffix, const cJSON* body) {
    if (!connected_ || !wifi_allowed_ || !mqtt_) return false;
    if (std::string_view(suffix) != "clock/request" && !clock_.now(mono())) return false;
    auto bytes = dump(body);
    if (bytes.empty() || bytes.size() > MAX_PACKET) return false;
    return esp_mqtt_client_enqueue(mqtt_, (std::string(PREFIX) + suffix).c_str(),
        bytes.c_str(), bytes.size(), 1, 0, true) >= 0;
}

void Device::signal(const char* suffix) {
    auto body = envelope();
    put(body.get(), "event_id", uuid());
    put(body.get(), "position", reed_.stable ? "OPEN" : "CLOSED");
    put(body.get(), "actuator", motor_.unlocked ? "UNLOCKED" : "LOCKED");
    if (std::string_view(suffix) == "heartbeat") {
        put(body.get(), "firmware", "wokwi-esp32/1.0");
        cJSON_AddBoolToObject(body.get(), "sensor_ok", true);
        cJSON_AddBoolToObject(body.get(), "actuator_ok", true);
    }
    send(suffix, body.get());
}

bool Device::live() const {
    const auto tick = mono(), now = clock_.now(tick);
    return connected_ && wifi_allowed_ && policy_active_ && now &&
           now + uncertainty_ < instant(policy_.get(), "expires_at") && tick - applied_ < 25000;
}

void Device::receive(Frame& frame) {
    if (frame.type == Frame::Type::Connected && wifi_allowed_) {
        connected_ = true;
        policy_active_ = false;
        connection_ = uuid();
        nonce_.clear();
        challenge_ = heartbeat_ = 0;
        std::puts("MQTT CONNECTED");
        return;
    }
    if (frame.type == Frame::Type::Disconnected) {
        connected_ = policy_active_ = false;
        cancel_scan();
        std::puts("MQTT DISCONNECTED");
        return;
    }
    if (!connected_ || !wifi_allowed_ || frame.topic.compare(0, sizeof(PREFIX) - 1, PREFIX) != 0) return;
    auto body = parse(frame.payload);
    if (!cJSON_IsObject(body.get()) || integer(body.get(), "schema_version", 1) != 1 ||
        text(body.get(), "device_id") != DEVICE || text(body.get(), "connection_id") != connection_) return;
    std::string_view suffix(frame.topic);
    suffix.remove_prefix(sizeof(PREFIX) - 1);
    if (suffix == "clock/response") clock_response(body.get());
    else if (suffix == "policy/sync") policy_response(body.get());
    else if (suffix == "access/response") access_response(body.get());
    else if (suffix == "command") command(body.get());
    else if (suffix == "events/ack") queue_ack(body.get());
}

void Device::clock_response(const cJSON* body) {
    const auto tick = mono(), timestamp = instant(body, "timestamp");
    if (nonce_.empty() || text(body, "nonce") != nonce_ ||
        tick - challenge_ > 2000 || !timestamp || !verify(body, key_)) return;
    uncertainty_ = tick - challenge_ + 100;
    clock_ = {timestamp, tick};
    nonce_.clear();
    heartbeat_ = tick;
    signal("heartbeat");
    std::puts("CLOCK VERIFIED");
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
            request_deadline_ = tick + 2000;
            std::puts("SCAN SENT");
            return;
        }
        persist_scan(id, slot, now, 0, "DEVICE_TIMEOUT", {});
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
    if (reason == "ACCESS_GRANTED") grant(tick);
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
    std::printf("SCAN %s %s\n", reason == "ACCESS_GRANTED" ? "GRANTED" : "DENIED",
                std::string(reason).c_str());
}

void Device::access_response(const cJSON* body) {
    const auto tick = mono(), now = clock_.now(tick);
    if (pending_.empty() || text(body, "request_id") != pending_ || !now) return;
    if (tick >= request_deadline_) {
        cancel_scan();
        return;
    }
    pending_.clear();
    auto result = text(body, "result"), reason = text(body, "reason");
    if (result == "GRANTED" && now + uncertainty_ < instant(body, "expires_at")) grant(tick);
    else if (result == "GRANTED") {
        result = "DENIED";
        reason = "REQUEST_EXPIRED";
    }
    buzz(tick, std::min<Millis>(30000, instant(body, "cooldown_until") - now));
    std::printf("SCAN %s %s\n", std::string(result).c_str(), std::string(reason).c_str());
}

void Device::cancel_scan() {
    if (pending_.empty()) return;
    if (auto at = clock_.now(mono())) persist_scan(pending_, pending_slot_, at, 0, "DEVICE_TIMEOUT", {});
    pending_.clear();
    std::puts("SCAN DENIED DEVICE_TIMEOUT");
}

bool Device::persist_scan(const std::string& id, int slot, Millis at, int version,
                          std::string_view reason, std::string_view actor) {
    if (!queue_ok_ || cJSON_GetArraySize(queue_.get()) >= MAX_EVENTS) return false;
    auto revised = copy(queue_.get());
    auto item = object();
    if (!revised || !item) return false;
    put(item.get(), "event_id", id);
    put(item.get(), "occurred_at", utc(at));
    cJSON_AddNumberToObject(item.get(), "policy_version", version);
    if (slot) cJSON_AddNumberToObject(item.get(), "fingerprint_id", slot);
    else cJSON_AddNullToObject(item.get(), "fingerprint_id");
    if (!actor.empty()) put(item.get(), "user_id", actor);
    else cJSON_AddNullToObject(item.get(), "user_id");
    put(item.get(), "result", reason == "ACCESS_GRANTED" ? "GRANTED" : "DENIED");
    put(item.get(), "reason", reason);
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

void Device::command(const cJSON* body) {
    const auto tick = mono(), now = clock_.now(tick), expires = instant(body, "expires_at");
    const auto id = std::string(text(body, "command_id"));
    const auto kind = text(body, "kind");
    if (!live() || !is_uuid(id) || expires <= now + uncertainty_ || expires - now > 5000 + uncertainty_ ||
        (kind != "REMOTE_UNLOCK" && kind != "ENROLL") || !remember(id, expires, now)) return;
    auto ack = [this, &id](const char* status, const char* reason = nullptr) {
        auto reply = envelope();
        put(reply.get(), "command_id", id);
        put(reply.get(), "status", status);
        if (reason) put(reply.get(), "reason", reason);
        send("command/ack", reply.get());
        std::printf("COMMAND %s\n", status);
    };
    ack("ACCEPTED");
    const char* failure = nullptr;
    if (kind == "REMOTE_UNLOCK") {
        if (text(policy_.get(), "mode") != "NORMAL" || yes(policy_.get(), "dual") ||
            tick < cooldown_until_ || now < instant(policy_.get(), "cooldown_until")) failure = "POLICY_BLOCKED";
        else grant(tick);
    } else if (integer(body, "fingerprint_id", 65535) < 1) {
        failure = "INVALID_SLOT";
    } else if (!enroll_ok_) {
        failure = "ENROLL_FAILED";
    }
    ack(failure ? "FAILED" : "EXECUTED", failure);
    if (kind == "ENROLL") signal("heartbeat");
}

void Device::poll_serial() {
    char ch;
    for (int n = 0; n < 32 && read(STDIN_FILENO, &ch, 1) == 1; ++n) {
        if (ch == '\r') continue;
        if (ch != '\n') {
            if (serial_.size() < 320) serial_ += ch;
            continue;
        }
        auto line = std::move(serial_);
        serial_.clear();
        if (line.compare(0, 10, "provision ") == 0 && !mqtt_) {
            const auto split = line.find(' ', 10);
            if (split != std::string::npos) {
                auto password = line.substr(10, split - 10), key = line.substr(split + 1);
                if (key_format(password) && key_format(key)) {
                    auto values = object();
                    put(values.get(), "password", password);
                    put(values.get(), "key", key);
                    if (storage_.save("identity", values.get())) {
                        password_ = std::move(password);
                        key_ = std::move(key);
                        transport_begin();
                        std::puts("PROVISIONED");
                        continue;
                    }
                }
            }
            std::puts("PROVISION_FAILED");
        } else if (line.compare(0, 5, "scan ") == 0) {
            const auto slot = line.substr(5);
            if (slot == "unknown") scan(0);
            else if (!slot.empty() && slot.size() <= 5) {
                const int value = digits(slot, 0, slot.size());
                if (value >= 1 && value <= 65535) scan(value);
            }
        } else if (line == "wifi off" && mqtt_ && wifi_allowed_) {
            wifi_allowed_ = false;
            connected_ = policy_active_ = false;
            cancel_scan();
            esp_mqtt_client_stop(mqtt_);
            esp_wifi_disconnect();
            std::puts("WIFI OFF");
        } else if (line == "wifi on" && mqtt_ && !wifi_allowed_) {
            wifi_allowed_ = true;
            esp_wifi_connect();
            esp_mqtt_client_start(mqtt_);
            std::puts("WIFI ON");
        } else if (line == "enroll ok" || line == "enroll fail") {
            enroll_ok_ = line == "enroll ok";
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
        poll_serial();
        io_tick(tick);
        if (!pending_.empty() && tick >= request_deadline_) cancel_scan();
        if (connected_ && wifi_allowed_) {
            const auto now = clock_.now(tick);
            if ((!now || !policy_active_ || tick - clock_.anchor >= 45000) && tick - challenge_ >= 2200) {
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
    static Device device;
    device.start();
    device.run();
}
