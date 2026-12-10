#include "access.h"
#include "embedded.h"
#include "provision.h"

#include <Arduino.h>
#include <esp_random.h>
#include <esp_log.h>
#include <esp_timer.h>
#include <esp_system.h>
#include <nvs.h>
#include <nvs_flash.h>
#include <algorithm>
#include <cstring>
#include <mutex>
#include "iot_client.h"
#include "iot_wire.h"

namespace tcp_lock::integrated {
namespace {

constexpr std::int64_t second = 1'000'000;
Client transport;
std::atomic<std::uint32_t> online_epoch{0}, offline_epoch{0};
std::atomic<std::uint32_t> enrollment_link{0};

std::string uuid() {
    std::array<unsigned char, 16> bytes{};
    esp_fill_random(bytes.data(), bytes.size());
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    constexpr char hex[] = "0123456789abcdef";
    std::string result;
    result.reserve(36);
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        if (i == 4 || i == 6 || i == 8 || i == 10) result += '-';
        result += hex[bytes[i] >> 4];
        result += hex[bytes[i] & 15];
    }
    return result;
}

class Store {
public:
    bool open() {
        return nvs_flash_init_partition("iotdata") == ESP_OK &&
               nvs_open_from_partition("iotdata", "integration", NVS_READWRITE, &handle_) == ESP_OK;
    }
    ~Store() { if (handle_) nvs_close(handle_); }
    std::optional<std::string> read(const char* name) {
        if (!handle_) return std::nullopt;
        std::size_t size = 0;
        const auto status = nvs_get_blob(handle_, name, nullptr, &size);
        if (status == ESP_ERR_NVS_NOT_FOUND) return std::string{};
        if (status != ESP_OK || size == 0 || size > wire_limit) return std::nullopt;
        std::string value(size, '\0');
        if (nvs_get_blob(handle_, name, value.data(), &size) != ESP_OK) return std::nullopt;
        return value;
    }
    bool write(const char* name, std::string_view value) {
        return handle_ && !value.empty() && value.size() <= wire_limit &&
               nvs_set_blob(handle_, name, value.data(), value.size()) == ESP_OK && nvs_commit(handle_) == ESP_OK;
    }
private:
    nvs_handle_t handle_ = 0;
};

Store enroll_store;
std::mutex enroll_mutex;
EnrollmentLedger enroll_ledger;
std::int64_t enrollment_started = 0;

bool save_enrollment(std::string_view json) { return enroll_store.write("enrollment", json); }

class Network {
public:
    bool begin(Config config);
    void service();
private:
    void invalidate_policy();
    void policy_message(const SessionView&, const Message&);
    void request(int slot, const std::optional<SessionView>&, std::int64_t now);
    void receive(const SessionView&, const Message&, std::int64_t now);
    void remote(const SessionView&, const Command&, std::int64_t now);
    void enroll(const SessionView&, const Command&, std::int64_t now);
    void sync_enrollment(const SessionView&, std::int64_t now);
    void send_ack(const SessionView&, std::string_view id, std::string_view status, std::string_view reason = {});
    bool send_unlock(std::uint32_t epoch, bool offline, std::int64_t expires, const ClockEstimate&,
                     std::int64_t now, std::string_view id = {});
    void offline_scan(int slot, std::int64_t now);
    void timeout();
    void show(Notice notice) { Intent intent{}; intent.notice = notice; (void)post_intent(intent); }

    Store store_;
    Journal journal_;
    Receipts receipts_;
    PendingAccess pending_;
    OfflineClock offline_clock_;
    Telemetry telemetry_;
    std::optional<Policy> applied_;
    std::string cached_, key_, device_, session_;
    std::string pending_id_, command_id_, command_session_;
    int pending_slot_ = 0, policy_floor_ = 0;
    std::int64_t sync_after_ = 0, command_until_ = 0, enroll_sync_after_ = 0, diagnostics_after_ = 0;
    std::uint32_t serial_epoch_ = 0, enrollment_serial_ = 0;
    bool journal_ok_ = false, receipts_ok_ = false, cache_ok_ = false;
    std::string proof_session_;
    std::array<std::int64_t, 3> failures_{};
    std::size_t failure_count_ = 0;
    std::int64_t cooldown_until_ = 0;
    Client::State last_state_ = Client::State::stopped;
    Client::Fault last_fault_ = Client::Fault::none;
};

bool Network::begin(Config config) {
    key_ = config.signing_key;
    device_ = config.device_id;
    if (enroll_store.open()) {
        const auto saved = enroll_store.read("enrollment");
        if (saved && enroll_ledger.restore(*saved, device_)) (void)enroll_ledger.recover(save_enrollment);
    }
    if (store_.open()) {
        const auto events = store_.read("events");
        const auto receipts = store_.read("receipts");
        const auto cache = store_.read("policy");
        journal_ok_ = events && journal_.restore(*events);
        receipts_ok_ = receipts && receipts_.restore(*receipts);
        cache_ok_ = cache.has_value();
        if (cache && !cache->empty()) {
            const auto old = decode_policy(*cache, device_, key_);
            cache_ok_ = old.has_value();
            if (old) { policy_floor_ = old->version; cached_ = *cache; }
        }
    }
    // A stored policy is a version floor only until a signed policy arrives in this boot/session.
    Serial.printf("STORAGE CACHE=%u EVENTS=%u RECEIPTS=%u\n",
                  unsigned(cache_ok_), unsigned(journal_ok_), unsigned(receipts_ok_));
    return transport.begin(std::move(config));
}

void Network::invalidate_policy() {
    online_epoch = ++serial_epoch_;
    offline_epoch = 0;
    applied_.reset();
    Serial.println("POLICY_REJECTED_OR_DROPPED");
}

void Network::policy_message(const SessionView& view, const Message& message) {
    const auto verified = verified_policy_version(message.payload, view, key_);
    if (!verified) { invalidate_policy(); return; }
    proof_session_ = view.connection; // Backend has received a heartbeat for this session.
    const auto next = decode_policy(message.payload, device_, key_);
    bool applied = next && next->session == view.connection && policy_current(*next, view.time) &&
        cache_ok_ && (next->version > policy_floor_ ||
            (applied_ && next->version == policy_floor_ && message.payload == cached_));
    if (applied && next->version > policy_floor_) {
        online_epoch = ++serial_epoch_; // Revoke queued intents from the previous local policy.
        offline_epoch = 0;
        // A failed write must not retain an older NORMAL policy after receiving a newer restriction.
        applied_.reset();
        cache_ok_ = store_.write("policy", message.payload);
        applied = cache_ok_;
        if (applied) {
            policy_floor_ = next->version;
            cached_ = message.payload;
            applied_ = std::move(next);
        }
    } else if (*verified >= policy_floor_ && !applied) {
        invalidate_policy();
    }
    (void)transport.publish("policy/ack", policy_ack(view, *verified, applied), 5);
}

bool Network::send_unlock(std::uint32_t epoch, bool offline, std::int64_t expires, const ClockEstimate& time,
                          std::int64_t now, std::string_view id) {
    const auto margin = expires - time.utc_us - time.uncertainty_us;
    if (!epoch || margin <= 0 || !intent_has_room() || !remote_available()) return false;
    Intent intent{};
    if (id.size() == 36) std::memcpy(intent.command_id, id.data(), id.size());
    intent.epoch = epoch;
    intent.deadline = now + std::min(margin, 250'000LL);
    intent.offline = offline;
    intent.unlock = true;
    intent.notice = Notice::granted;
    return post_intent(intent);
}

void Network::send_ack(const SessionView& view, std::string_view id, std::string_view status, std::string_view reason) {
    (void)transport.publish("command/ack", command_ack(view, id, status, reason), 5);
}

void Network::remote(const SessionView& view, const Command& cmd, std::int64_t now) {
    if (receipts_.seen(cmd.id)) return;
    if (!applied_ || !applied_->remote_allowed(view) || now < cooldown_until_) {
        send_ack(view, cmd.id, "FAILED", "POLICY_BLOCKED");
        return;
    }
    if (!command_id_.empty() || !intent_has_room() || !remote_available()) {
        send_ack(view, cmd.id, "FAILED", "DEVICE_BUSY_OR_UNAVAILABLE");
        return;
    }
    if (!receipts_ok_ || !receipts_.reserve(cmd, view.time, [&](auto data) { return store_.write("receipts", data); })) {
        send_ack(view, cmd.id, "FAILED", "RECEIPT_UNAVAILABLE");
        return;
    }
    // Re-read the clock after committing before acknowledging or scheduling the intent.
    const auto current = transport.session();
    const auto now_again = esp_timer_get_time();
    if (!current || current->connection != view.connection || !applied_->remote_allowed(*current) ||
        current->time.utc_us + current->time.uncertainty_us >= cmd.expires_us) return;
    if (!transport.publish("command/ack", command_ack(*current, cmd.id, "ACCEPTED"), 5) ||
        !send_unlock(online_epoch.load(), false, std::min(cmd.expires_us, applied_->expires),
                     current->time, now_again, cmd.id)) {
        send_ack(*current, cmd.id, "FAILED", "COMMAND_NOT_QUEUED");
        return;
    }
    command_id_ = cmd.id;
    command_session_ = view.connection;
    command_until_ = cmd.expires_us;
}

void Network::enroll(const SessionView& view, const Command& cmd, std::int64_t now) {
    const auto link = enrollment_link.load();
    if (!link || transport.interrupted() || !receipts_ok_) return;
    std::lock_guard lock(enroll_mutex);
    if (!enroll_ledger.available() ||
        !receipts_.reserve(cmd, view.time, [&](auto data) { return store_.write("receipts", data); }) ||
        !enroll_ledger.start(view, cmd, save_enrollment)) return;

    const auto reject = [&](std::string_view reason) {
        (void)enroll_ledger.finish(EnrollmentStage::unchanged, 0, reason, save_enrollment);
    };
    const auto unavailable = enrollment_block_reason(cmd, fingerprint_capacity());
    if (!unavailable.empty()) return reject(unavailable);
    const auto current = transport.session();
    if (!current || current->connection != view.connection || transport.interrupted() ||
        current->time.utc_us + current->time.uncertainty_us >= cmd.expires_us)
        return reject("ENROLLMENT_INTERRUPTED");
    const EnrollmentJob job{cmd.slot, link, now + cmd.complete_by - view.time.utc_us - view.time.uncertainty_us - 500'000};
    if (!transport.publish("command/ack", command_ack(*current, cmd.id, "ACCEPTED"), 5))
        return reject("ENROLLMENT_INTERRUPTED");
    enrollment_started = now;
    if (!post_enrollment(job)) {
        enrollment_started = 0;
        reject("ENROLLMENT_INTERRUPTED");
    }
}

void Network::sync_enrollment(const SessionView& view, std::int64_t now) {
    if (proof_session_ != view.connection || now < enroll_sync_after_) return;
    enroll_sync_after_ = now + 2 * second;
    std::string report;
    {
        std::lock_guard lock(enroll_mutex);
        if (!enrollment_started) (void)enroll_ledger.recover(save_enrollment);
        report = enroll_ledger.report(view);
    }
    if (!report.empty()) (void)transport.publish("command/ack", report, 5);
}

void Network::receive(const SessionView& view, const Message& message, std::int64_t now) {
    if (message.suffix == "access/response") {
        const auto verdict = pending_.response(view, message.payload, now);
        if (!verdict) return;
        pending_id_.clear();
        if (verdict->result == "GRANTED" && send_unlock(online_epoch.load(), false, verdict->expires_us, view.time, now))
            failure_count_ = 0;
        else if (verdict->result == "PENDING") show(Notice::second_person);
        else if (verdict->reason == "DEVICE_LOCKOUT") show(Notice::cooldown);
        else show(Notice::denied);
    } else if (message.suffix == "policy/sync") {
        policy_message(view, message);
    } else if (message.suffix == "command") {
        if (const auto cmd = command_from(view, message.payload)) {
            if (cmd->enroll) enroll(view, *cmd, now);
            else remote(view, *cmd, now);
        }
    } else if (message.suffix == "enrollment/ack") {
        std::lock_guard lock(enroll_mutex);
        (void)enroll_ledger.acknowledge(view, message.payload, save_enrollment);
    } else if (message.suffix == "events/ack" && journal_ok_) {
        if (journal_.acknowledge(view, message.payload, [&](auto data) { return store_.write("events", data); }))
            sync_after_ = now;
    }
}

void Network::timeout() {
    if (pending_id_.empty()) return;
    if (const auto time = offline_clock_.estimate(session_, esp_timer_get_time()); time && journal_ok_) {
        // Local timeout is a distinct observation. Reusing request_id can collide with a committed server decision.
        (void)journal_.append({uuid(), {}, "DEVICE_TIMEOUT", time->utc_us, 0, pending_slot_, false},
                              [&](auto data) { return store_.write("events", data); });
    }
    pending_id_.clear();
    show(Notice::timeout);
}

void Network::offline_scan(int slot, std::int64_t now) {
    const auto time = offline_clock_.estimate(session_, now);
    if (!time || !journal_ok_) { show(Notice::unavailable); return; }
    Verdict decision{"DENIED", "OFFLINE_POLICY_MISSING", {}, 0};
    if (now < cooldown_until_) decision.reason = "DEVICE_LOCKOUT";
    else if (applied_ && applied_->session == session_) decision = applied_->evaluate(slot, *time);
    bool grant = decision.result == "GRANTED" && offline_epoch.load() && intent_has_room() && remote_available();
    if (grant && decision.expires_us <= time->utc_us + time->uncertainty_us) grant = false;
    if (!grant && decision.result == "GRANTED") { decision.reason = "DEVICE_TIMEOUT"; decision.user.clear(); }
    if (!journal_.append({uuid(), decision.user, decision.reason, time->utc_us,
                          applied_ ? applied_->version : 0, slot, grant},
                         [&](auto data) { return store_.write("events", data); })) {
        show(Notice::unavailable);
        return;
    }
    if (grant) {
        const auto tick = esp_timer_get_time();
        const auto fresh_time = offline_clock_.estimate(session_, tick);
        if (fresh_time && send_unlock(offline_epoch.load(), true, decision.expires_us, *fresh_time, tick)) {
            failure_count_ = 0;
            return;
        }
    }
    if (decision.reason == "UNKNOWN_FINGERPRINT" || decision.reason == "USER_DISABLED" ||
        decision.reason == "NO_PERMISSION" || decision.reason == "OUTSIDE_SCHEDULE" ||
        decision.reason == "TEMP_ACCESS_EXPIRED") {
        std::size_t kept = 0;
        for (std::size_t i = 0; i < failure_count_; ++i)
            if (failures_[i] > now - 60 * second) failures_[kept++] = failures_[i];
        failures_[kept++] = now;
        failure_count_ = kept;
        if (failure_count_ == failures_.size()) { cooldown_until_ = now + 30 * second; failure_count_ = 0; }
    }
    show(decision.reason == "DEVICE_LOCKOUT" || now < cooldown_until_ ? Notice::cooldown : Notice::denied);
}

void Network::request(int slot, const std::optional<SessionView>& view, std::int64_t now) {
    if (view) {
        if (pending_.busy(now)) { show(Notice::waiting); return; }
        const auto id = uuid();
        if (!pending_.start(*view, id, slot, now)) return;
        pending_id_ = id;
        pending_slot_ = slot;
        if (transport.publish("access/request", access_request(*view, id, slot), 2)) show(Notice::waiting);
        else { pending_.clear(); timeout(); }
    } else if (offline_epoch.load()) offline_scan(slot, now);
    else show(Notice::unavailable);
}

void Network::service() {
    transport.service();
    if (transport.policy_drop()) { invalidate_policy(); (void)transport.take_policy_drop(); }
    const auto now = esp_timer_get_time();
    auto view = transport.session();
    if (view && !credible(view->time)) view.reset();
    if (view) {
        offline_epoch = 0;
        if (view->connection != session_) {
            enrollment_link = 0;
            timeout();
            pending_.clear();
            applied_.reset();
            proof_session_.clear();
            journal_.session_changed();
            session_ = view->connection;
            online_epoch = ++serial_epoch_;
        }
        if (!enrollment_link.load()) enrollment_link = ++enrollment_serial_;
        offline_clock_.observe(*view, now);
    } else {
        enrollment_link = 0;
        online_epoch = 0;
        const auto network_down = transport.state() == Client::State::backoff || transport.state() == Client::State::wifi;
        const auto time = offline_clock_.estimate(session_, now);
        const bool eligible = network_down && time && applied_ && applied_->session == session_ &&
                              policy_current(*applied_, *time);
        if (eligible && !offline_epoch.load()) offline_epoch = ++serial_epoch_;
        if (!eligible) offline_epoch = 0;
        if (!pending_id_.empty()) { pending_.clear(); timeout(); }
    }
    if (view && !online_epoch.load()) online_epoch = ++serial_epoch_;
    if (pending_.expires(now)) timeout();

    Observation observation;
    (void)sample_observation(observation);
    telemetry_.service(view, observation, firmware_version, now, uuid,
        [&](auto topic, auto json, auto expiry) { return transport.publish(topic, json, expiry); });

    Message message;
    for (int i = 0; i < 4 && transport.receive(message); ++i) {
        if (const auto current = transport.session()) receive(*current, message, esp_timer_get_time());
    }
    if (transport.policy_drop()) { invalidate_policy(); (void)transport.take_policy_drop(); }
    Completion completion;
    while (next_completion(completion)) {
        if (command_id_ == completion.id) {
            if (view && view->connection == command_session_ &&
                view->time.utc_us + view->time.uncertainty_us < command_until_)
                send_ack(*view, command_id_, completion.executed ? "EXECUTED" : "FAILED",
                         completion.executed ? "" : "ACTUATOR_OR_SESSION_UNAVAILABLE");
            command_id_.clear();
        }
    }
    if (!view || view->time.utc_us + view->time.uncertainty_us >= command_until_) command_id_.clear();
    if (view && journal_ok_ && proof_session_ == view->connection && journal_.size() && now >= sync_after_) {
        const auto json = journal_.batch(*view);
        if (!json.empty()) (void)transport.publish("events/sync", json, 5);
        sync_after_ = now + 2 * second;
    }
    if (view) sync_enrollment(*view, now);
    Scan scan{};
    if (next_scan(scan)) {
        const auto current = transport.session();
        const auto tick = esp_timer_get_time();
        // Never reinterpret an old or captured-online scan as an offline attempt.
        const bool same_online = current && scan.online && scan.online == online_epoch.load();
        const bool same_offline = !current && scan.offline && scan.offline == offline_epoch.load();
        if ((same_online || same_offline) && tick >= scan.captured_at && tick - scan.captured_at < 500'000)
            request(scan.slot, current, tick);
        else show(Notice::unavailable);
    }
    const auto state = transport.state();
    const auto fault = transport.fault();
    if (state != last_state_ || fault != last_fault_) {
        Serial.printf("TRANSPORT state=%u fault=%u free_heap=%lu min_heap=%lu\n", unsigned(state), unsigned(fault),
                      static_cast<unsigned long>(ESP.getFreeHeap()), static_cast<unsigned long>(ESP.getMinFreeHeap()));
        last_state_ = state; last_fault_ = fault;
    }
    if (now >= diagnostics_after_) {
        diagnostics_after_ = now + 10 * second;
        int enrollment = -1;
        {
            std::lock_guard lock(enroll_mutex);
            if (enroll_ledger.record()) enrollment = static_cast<int>(enroll_ledger.record()->stage);
        }
        Serial.printf("DIAG state=%u clock=%u nvs=%u/%u/%u policy=%d enrollment=%d journal=%u/%u net_stack=%u sensor_stack=%u heap=%lu min_heap=%lu\n",
                      unsigned(state), unsigned(view.has_value()), unsigned(cache_ok_), unsigned(journal_ok_),
                      unsigned(receipts_ok_), applied_ ? applied_->version : 0, enrollment,
                      unsigned(journal_.size()), unsigned(Journal::limit), unsigned(uxTaskGetStackHighWaterMark(nullptr)),
                      sensor_stack_min(), static_cast<unsigned long>(ESP.getFreeHeap()),
                      static_cast<unsigned long>(ESP.getMinFreeHeap()));
    }
}

void network_task(void*) {
    static Network network; // Keep queues and variable data off the FreeRTOS task stack.
    auto config = usb_provision();
    if (!config || !network.begin(std::move(*config))) {
        Serial.println("PROVISIONING_REQUIRED");
        vTaskDelete(nullptr);
        return;
    }
    for (;;) { network.service(); vTaskDelay(pdMS_TO_TICKS(10)); }
}
} // namespace

bool authorize_intent(const Intent& intent) {
    if (!intent.epoch || esp_timer_get_time() >= intent.deadline || transport.policy_drop()) return false;
    if (intent.offline) return intent.epoch == offline_epoch.load();
    return !transport.interrupted() && intent.epoch == online_epoch.load();
}

bool enrollment_live(const EnrollmentJob& job) {
    return job.link && job.link == enrollment_link.load() && !transport.interrupted() &&
           esp_timer_get_time() < job.deadline;
}

bool prepare_enrollment_write(const EnrollmentJob& job) {
    std::lock_guard lock(enroll_mutex);
    return enrollment_started && enrollment_live(job) && job.deadline - esp_timer_get_time() >= 1'300'000 &&
           enroll_ledger.writing(save_enrollment);
}

bool complete_enrollment(const EnrollmentJob& job, EnrollmentStage stage, std::string_view reason) {
    std::lock_guard lock(enroll_mutex);
    if (!enrollment_started || !enroll_ledger.record()) return false;
    const auto tick = esp_timer_get_time();
    if (stage == EnrollmentStage::stored && tick >= job.deadline) {
        stage = EnrollmentStage::unknown;
        reason = "ENROLLMENT_TIMEOUT";
    }
    const auto stored = stage == EnrollmentStage::stored ?
        enroll_ledger.record()->accepted_at + tick - enrollment_started : 0;
    enrollment_started = 0;
    const bool saved = enroll_ledger.finish(stage, stored, reason, save_enrollment);
    return saved && stage == EnrollmentStage::stored;
}

Scan capture_scan(int slot) {
    return {slot, esp_timer_get_time(), online_epoch.load(), offline_epoch.load()};
}

void launch_network() {
    if (xTaskCreate(network_task, "tcp-lock-net", 12'288, nullptr, 2, nullptr) != pdPASS)
        Serial.println("NETWORK_TASK_UNAVAILABLE");
}
} // namespace tcp_lock::integrated

void setup() {
    Serial.setRxBufferSize(2048);
    Serial.begin(115200);
    Serial.printf("BOOT reset_reason=%u\n", unsigned(esp_reset_reason()));
    if (tcp_lock::integrated::start_embedded()) tcp_lock::integrated::launch_network();
    else Serial.println("EMBEDDED_INIT_UNAVAILABLE");
}

void loop() {
    tcp_lock::integrated::embedded_loop();
    static unsigned long last = 0;
    if (millis() - last >= 10'000) {
        last = millis();
        Serial.printf("CONTROL stack=%u\n", unsigned(uxTaskGetStackHighWaterMark(nullptr)));
    }
}

extern "C" void app_main() {
    // The Arduino default initializer can erase default NVS when initialization fails.
    // Probe it first and stop the application instead of entering that recovery path.
    if (nvs_flash_init() != ESP_OK) {
        ESP_LOGE("tcp-lock", "DEFAULT_NVS_UNAVAILABLE");
        return;
    }
    initArduino();
    setup();
    for (;;) loop();
}
