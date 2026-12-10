#include "access.h"

#include <algorithm>
#include <cJSON.h>
#include <cstdlib>
#include <memory>
#include "iot_wire.h"

namespace tcp_lock::integrated {
namespace {
using Json = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;
constexpr std::int64_t second = 1'000'000;
constexpr auto day = 86400 * second;

Json object() { return {cJSON_CreateObject(), cJSON_Delete}; }

Json read(std::string_view json) {
    if (!canonical_unsigned(json)) return {nullptr, cJSON_Delete};
    return {cJSON_ParseWithLength(json.data(), json.size()), cJSON_Delete};
}

const cJSON* field(const cJSON* node, const char* name) { return cJSON_GetObjectItemCaseSensitive(node, name); }

std::string_view text(const cJSON* node, const char* name) {
    const auto* item = field(node, name);
    return cJSON_IsString(item) ? std::string_view(item->valuestring) : std::string_view{};
}

std::optional<int> number(const cJSON* node, const char* key, int minimum, int maximum) {
    const auto* value = field(node, key);
    if (!cJSON_IsNumber(value) || value->valuedouble != value->valueint ||
        value->valueint < minimum || value->valueint > maximum) return std::nullopt;
    return value->valueint;
}

bool put(cJSON* node, const char* name, std::string_view value) {
    const std::string copy(value);
    return cJSON_AddStringToObject(node, name, copy.c_str()) != nullptr;
}

std::string print(const Json& node) {
    const std::unique_ptr<char, decltype(&cJSON_free)> buffer(cJSON_PrintUnformatted(node.get()), cJSON_free);
    if (!buffer) return {};
    return buffer.get();
}

Json envelope(const SessionView& session) {
    auto node = object();
    if (!credible(session.time) || !valid_device_id(session.device) || !valid_wire_uuid(session.connection) ||
        !node || !cJSON_AddNumberToObject(node.get(), "schema_version", 1) ||
        !put(node.get(), "device_id", session.device) || !put(node.get(), "connection_id", session.connection) ||
        !put(node.get(), "timestamp", format_wire_utc(session.time.utc_us))) node.reset();
    return node;
}

bool fresh(const SessionView& session, std::string_view json) {
    const auto timestamp = envelope_utc(json, session.device, session.connection);
    return credible(session.time) && timestamp &&
           std::abs(*timestamp - session.time.utc_us) + session.time.uncertainty_us < 5 * second;
}

std::optional<std::int64_t> time_of_day(std::string_view time) {
    if (time.size() < 8 || time.size() > 15) return std::nullopt;
    const auto date = parse_wire_utc("2000-01-01T" + std::string(time) + "Z");
    if (!date) return std::nullopt;
    return *date - 946'684'800'000'000;
}

bool windows_from(const cJSON* array, bool weekly, std::vector<Window>& result) {
    if (!cJSON_IsArray(array)) return false;
    for (auto* item = array->child; item; item = item->next) {
        if (result.size() == 32 || !cJSON_IsObject(item)) return false;
        auto start = weekly ? time_of_day(text(item, "start")) : parse_wire_utc(text(item, "start"));
        auto end = weekly ? time_of_day(text(item, "end")) : parse_wire_utc(text(item, "end"));
        if (!start || !end || *start >= *end) return false;
        Window window{0, *start, *end};
        if (weekly) {
            const auto* days = field(item, "days");
            if (!cJSON_IsArray(days) || !days->child) return false;
            for (auto* value = days->child; value; value = value->next) {
                if (!cJSON_IsNumber(value) || value->valuedouble != value->valueint ||
                    value->valueint < 0 || value->valueint > 6) return false;
                window.days |= 1U << value->valueint;
            }
        }
        result.push_back(window);
    }
    return true;
}

bool exact_slot(const char* key, int& slot) {
    if (!key || *key < '1' || *key > '9') return false;
    for (; *key; ++key) {
        if (*key < '0' || *key > '9' || slot > 6553) return false;
        slot = slot * 10 + (*key - '0');
    }
    return slot <= 65535;
}

bool append_json(cJSON* array, const Record& record) {
    auto node = object();
    if (!node || !put(node.get(), "event_id", record.id) ||
        !put(node.get(), "occurred_at", format_wire_utc(record.occurred)) ||
        !put(node.get(), "result", record.granted ? "GRANTED" : "DENIED") ||
        !put(node.get(), "reason", record.reason) ||
        !cJSON_AddNumberToObject(node.get(), "policy_version", record.version)) return false;
    if (record.slot ? !cJSON_AddNumberToObject(node.get(), "fingerprint_id", record.slot) :
                      !cJSON_AddNullToObject(node.get(), "fingerprint_id")) return false;
    if (record.user.empty() ? !cJSON_AddNullToObject(node.get(), "user_id") :
                             !put(node.get(), "user_id", record.user)) return false;
    if (!cJSON_AddItemToArray(array, node.get())) return false;
    node.release();
    return true;
}

bool valid_record(const Record& row) {
    constexpr std::string_view denials[]{"UNKNOWN_FINGERPRINT", "USER_DISABLED", "NO_PERMISSION",
        "OUTSIDE_SCHEDULE", "TEMP_ACCESS_EXPIRED", "OFFLINE_POLICY_EXPIRED", "OFFLINE_POLICY_UNTRUSTED",
        "OFFLINE_POLICY_MISSING", "OFFLINE_POLICY_BLOCKED", "CLOCK_UNTRUSTED", "DEVICE_LOCKOUT", "DEVICE_TIMEOUT"};
    if (!valid_wire_uuid(row.id) || format_wire_utc(row.occurred).empty() || row.version < 0 ||
        row.slot < 0 || row.slot > 65535 || (!row.user.empty() && (!row.slot || !valid_wire_uuid(row.user)))) return false;
    return row.granted ? row.reason == "ACCESS_GRANTED" && row.slot > 0 && row.version > 0 && !row.user.empty()
                       : std::find(std::begin(denials), std::end(denials), row.reason) != std::end(denials);
}

bool contains(const std::vector<std::string>& ids, std::string_view id) {
    return std::find(ids.begin(), ids.end(), id) != ids.end();
}

constexpr std::string_view enrollment_stages[]{"CAPTURING", "WRITING", "STORED", "UNCHANGED", "OCCUPIED", "UNKNOWN"};

std::string_view stage_name(EnrollmentStage stage) { return enrollment_stages[static_cast<int>(stage)]; }

bool write_enrollment(cJSON* node, const EnrollmentRecord& row) {
    return put(node, "original_connection_id", row.session) && put(node, "user_id", row.user) &&
           cJSON_AddNumberToObject(node, "fingerprint_id", row.slot) &&
           put(node, "accepted_at", format_wire_utc(row.accepted_at)) &&
           put(node, "slot_state", stage_name(row.stage)) &&
           (!row.stored_at || put(node, "stored_at", format_wire_utc(row.stored_at)));
}

bool valid_enrollment(const EnrollmentRecord& row) {
    if (!valid_device_id(row.device) || !valid_wire_uuid(row.session) || !valid_wire_uuid(row.id) ||
        !valid_wire_uuid(row.user) || row.slot < 1 || row.slot > 65535 || row.complete_by <= row.accepted_at ||
        row.complete_by - row.accepted_at > 125 * second || row.reason.size() > 80) return false;
    if (row.stage == EnrollmentStage::stored)
        return row.accepted_at <= row.stored_at && row.stored_at < row.complete_by && row.reason.empty();
    return !row.stored_at;
}
} // namespace

bool Receipts::restore(std::string_view json) {
    saved_.clear();
    usable_ = json.empty();
    if (usable_) return true;
    const auto node = read(json);
    const auto* rows = field(node.get(), "receipts");
    if (!cJSON_IsArray(rows) || cJSON_GetArraySize(rows) > 24) return false;
    for (auto* row = rows->child; row; row = row->next) {
        const auto id = text(row, "id");
        const auto expiry = parse_wire_utc(text(row, "until"));
        if (!valid_wire_uuid(id) || !expiry || seen(id)) return false;
        saved_.emplace_back(std::string(id), *expiry);
    }
    usable_ = true;
    return true;
}

bool Receipts::seen(std::string_view id) const {
    return std::any_of(saved_.begin(), saved_.end(), [id](const auto& row) { return row.first == id; });
}

bool Receipts::reserve(const Command& cmd, const ClockEstimate& time, const Write& persist) {
    if (!usable_ || !credible(time) || !valid_wire_uuid(cmd.id) || seen(cmd.id) ||
        time.utc_us + time.uncertainty_us >= cmd.expires_us) return false;
    auto next = saved_;
    const auto earliest = time.utc_us - time.uncertainty_us;
    next.erase(std::remove_if(next.begin(), next.end(), [earliest](const auto& row) { return row.second <= earliest; }),
               next.end());
    if (next.size() == 24) return false;
    // Keep receipts beyond the command window, including power cycles. A repeat cannot extend an existing ID.
    next.emplace_back(cmd.id, cmd.expires_us + 120 * second);
    const auto node = object();
    auto* rows = cJSON_AddArrayToObject(node.get(), "receipts");
    if (!rows) return false;
    for (const auto& [id, until] : next) {
        auto row = object();
        const auto expiry = format_wire_utc(until);
        if (!row || expiry.empty() || !put(row.get(), "id", id) || !put(row.get(), "until", expiry) ||
            !cJSON_AddItemToArray(rows, row.get())) return false;
        row.release();
    }
    const auto json = print(node);
    if (json.empty() || !persist(json)) { usable_ = false; return false; }
    saved_ = std::move(next);
    return true;
}

bool credible(const ClockEstimate& time) {
    return time.utc_us >= 946'684'800'000'000 && time.utc_us < 4'102'444'800'000'000 &&
           time.uncertainty_us >= 0 && time.uncertainty_us < 2 * second;
}

std::string access_request(const SessionView& session, std::string_view id, int slot) {
    auto node = envelope(session);
    if (!node || slot < 0 || slot > 65535 || !valid_wire_uuid(id) || !put(node.get(), "request_id", id)) return {};
    const auto* added = slot ? cJSON_AddNumberToObject(node.get(), "fingerprint_id", slot)
                             : cJSON_AddNullToObject(node.get(), "fingerprint_id");
    return added ? print(node) : "";
}

std::string command_ack(const SessionView& session, std::string_view id, std::string_view status,
                        std::string_view reason) {
    auto node = envelope(session);
    if (!node || !valid_wire_uuid(id) || (status != "FAILED" && status != "EXECUTED" && status != "ACCEPTED") ||
        !put(node.get(), "command_id", id) || !put(node.get(), "status", status) ||
        (!reason.empty() && (reason.size() > 80 || !put(node.get(), "reason", reason)))) return {};
    return print(node);
}

std::string policy_ack(const SessionView& session, int version, bool applied) {
    auto node = envelope(session);
    if (!node || version <= 0 || !cJSON_AddNumberToObject(node.get(), "policy_version", version) ||
        !put(node.get(), "status", applied ? "APPLIED" : "REJECTED")) return {};
    return print(node);
}

std::optional<Command> command_from(const SessionView& session, std::string_view json) {
    if (!fresh(session, json) || !valid_downlink(json, "command", session.time.utc_us + session.time.uncertainty_us)) {
        return std::nullopt;
    }
    const auto node = read(json);
    if (!node) return std::nullopt;
    const bool enroll = text(node.get(), "kind") == "ENROLL";
    const auto slot = number(node.get(), "fingerprint_id", 1, 65535);
    const auto expiry = parse_wire_utc(text(node.get(), "expires_at"));
    if (!expiry || (enroll && !slot) || *expiry - session.time.utc_us > 5 * second + session.time.uncertainty_us)
        return std::nullopt;
    Command command{std::string(text(node.get(), "command_id")), enroll, slot.value_or(0), *expiry};
    if (!enroll) return command;
    const auto user = text(node.get(), "user_id");
    const auto completion = parse_wire_utc(text(node.get(), "complete_by"));
    if (!valid_wire_uuid(user) || !completion || *completion - *expiry < 5 * second ||
        *completion - *expiry > 115 * second) return std::nullopt;
    command.user = user;
    command.complete_by = *completion;
    return command;
}

std::string_view enrollment_block_reason(const Command& command, unsigned capacity) {
    if (!command.enroll) return {};
    if (!capacity) return "SENSOR_UNAVAILABLE";
    if (command.slot < 1 || static_cast<unsigned>(command.slot) >= capacity) return "INVALID_SLOT";
    return {};
}

bool EnrollmentLedger::restore(std::string_view json, std::string_view device) {
    record_.reset();
    usable_ = json.empty() || json == "{}";
    if (usable_) return true;
    const auto node = read(json);
    const auto stage = text(node.get(), "slot_state");
    const auto it = std::find(std::begin(enrollment_stages), std::end(enrollment_stages), stage);
    const auto accepted = parse_wire_utc(text(node.get(), "accepted_at"));
    const auto end = parse_wire_utc(text(node.get(), "complete_by"));
    const auto stored = text(node.get(), "stored_at");
    const auto stored_utc = parse_wire_utc(stored);
    const auto slot = number(node.get(), "fingerprint_id", 1, 65535);
    if (it == std::end(enrollment_stages) || !accepted || !end || !slot ||
        (!stored.empty() && !stored_utc) || text(node.get(), "device_id") != device) return false;
    EnrollmentRecord row{std::string(device), std::string(text(node.get(), "original_connection_id")),
        std::string(text(node.get(), "command_id")), std::string(text(node.get(), "user_id")),
        *slot, *accepted, *end, static_cast<EnrollmentStage>(it - std::begin(enrollment_stages)),
        stored_utc.value_or(0), std::string(text(node.get(), "reason"))};
    if (!valid_enrollment(row)) return false;
    record_ = std::move(row);
    usable_ = true;
    return true;
}

bool EnrollmentLedger::save(EnrollmentRecord next, const Write& write) {
    if (!valid_enrollment(next)) return false;
    const auto node = object();
    if (!node || !write_enrollment(node.get(), next) || !put(node.get(), "device_id", next.device) ||
        !put(node.get(), "command_id", next.id) || !put(node.get(), "complete_by", format_wire_utc(next.complete_by)) ||
        !put(node.get(), "reason", next.reason)) return false;
    const auto json = print(node);
    if (json.empty() || !write(json)) return false;
    record_ = std::move(next);
    return true;
}

bool EnrollmentLedger::start(const SessionView& view, const Command& cmd, const Write& write) {
    if (!available() || !credible(view.time) || !cmd.enroll ||
        view.time.utc_us + view.time.uncertainty_us >= cmd.expires_us) return false;
    return save({view.device, view.connection, cmd.id, cmd.user, cmd.slot, view.time.utc_us, cmd.complete_by}, write);
}

bool EnrollmentLedger::writing(const Write& write) {
    if (!record_ || record_->stage != EnrollmentStage::capturing) return false;
    auto next = *record_;
    next.stage = EnrollmentStage::writing;
    return save(std::move(next), write);
}

bool EnrollmentLedger::finish(EnrollmentStage stage, std::int64_t stored_at, std::string_view reason, const Write& write) {
    if (!record_ || stage < EnrollmentStage::stored) return false;
    if (record_->stage == EnrollmentStage::writing) {
        if (stage != EnrollmentStage::stored && stage != EnrollmentStage::unknown) return false;
    } else if (record_->stage != EnrollmentStage::capturing || stage == EnrollmentStage::stored) return false;
    auto next = *record_;
    next.stage = stage;
    next.stored_at = stored_at;
    next.reason = reason;
    return save(std::move(next), write);
}

bool EnrollmentLedger::recover(const Write& write) {
    if (!record_) return usable_;
    if (record_->stage > EnrollmentStage::writing) return true;
    const auto stage = record_->stage == EnrollmentStage::writing ? EnrollmentStage::unknown : EnrollmentStage::unchanged;
    return finish(stage, 0, "ENROLLMENT_INTERRUPTED", write);
}

std::string EnrollmentLedger::report(const SessionView& view) const {
    if (!record_ || record_->stage <= EnrollmentStage::writing || view.device != record_->device ||
        view.time.utc_us < record_->accepted_at || view.time.utc_us < record_->stored_at) return {};
    const auto node = envelope(view);
    if (!node || !put(node.get(), "command_id", record_->id) ||
        !put(node.get(), "status", record_->stage == EnrollmentStage::stored ? "EXECUTED" : "FAILED") ||
        (!record_->reason.empty() && !put(node.get(), "reason", record_->reason))) return {};
    auto result = object();
    if (!result || !write_enrollment(result.get(), *record_) ||
        !cJSON_AddItemToObject(node.get(), "enrollment", result.get())) return {};
    result.release();
    return print(node);
}

bool EnrollmentLedger::acknowledge(const SessionView& view, std::string_view json, const Write& write) {
    if (!record_ || record_->stage <= EnrollmentStage::writing || view.device != record_->device || !fresh(view, json))
        return false;
    const auto node = read(json);
    if (text(node.get(), "command_id") != record_->id ||
        text(node.get(), "original_connection_id") != record_->session || !write("{}")) return false;
    record_.reset();
    return true;
}

bool PendingAccess::start(const SessionView& session, std::string id, int slot, std::int64_t now) {
    if (busy(now) || access_request(session, id, slot).empty()) return false;
    session_ = session.connection;
    id_ = std::move(id);
    until_ = now + 2 * second;
    return true;
}

bool PendingAccess::busy(std::int64_t now) const { return !id_.empty() && now < until_; }
void PendingAccess::clear() { id_.clear(); session_.clear(); until_ = 0; }
bool PendingAccess::expires(std::int64_t now) {
    if (id_.empty() || now < until_) return false;
    clear();
    return true;
}

std::optional<Verdict> PendingAccess::response(const SessionView& session, std::string_view json, std::int64_t now) {
    if (!busy(now) || session_ != session.connection || !fresh(session, json) ||
        !valid_downlink(json, "access/response", session.time.utc_us + session.time.uncertainty_us)) return std::nullopt;
    const auto node = read(json);
    if (!node || text(node.get(), "request_id") != id_) return std::nullopt;
    const auto result = text(node.get(), "result");
    const auto reason = text(node.get(), "reason");
    if (reason.empty() || reason.size() > 80) return std::nullopt;
    const auto expires = parse_wire_utc(text(node.get(), "expires_at"));
    if (result == "GRANTED" && (reason != "ACCESS_GRANTED" || !expires ||
        *expires - session.time.utc_us > 2 * second + session.time.uncertainty_us)) return std::nullopt;
    clear();
    return Verdict{std::string(result), std::string(reason), {}, expires.value_or(0)};
}

std::optional<Policy> decode_policy(std::string_view json, std::string_view device, std::string_view key) {
    const auto node = read(json);
    const auto session = text(node.get(), "connection_id");
    const auto stamp = envelope_utc(json, device, session);
    const auto canonical = canonical_unsigned(json);
    if (!stamp || !canonical) return std::nullopt;
    const auto signature = text(node.get(), "signature");
    const auto expected = hmac_hex(*canonical, key);
    if (!expected || signature.size() != expected->size()) return std::nullopt;
    unsigned difference = 0;
    for (std::size_t i = 0; i < signature.size(); ++i) difference |= signature[i] ^ (*expected)[i];
    if (difference) return std::nullopt;
    const auto version = number(node.get(), "policy_version", 1, 2147483647);
    const auto issued = parse_wire_utc(text(node.get(), "issued_at"));
    const auto expiry = parse_wire_utc(text(node.get(), "expires_at"));
    const auto mode = text(node.get(), "mode");
    const auto* dual = field(node.get(), "dual");
    const auto* offline = field(node.get(), "offline_allowed");
    const auto* entries = field(node.get(), "entries");
    const auto* cooldown_node = field(node.get(), "cooldown_until");
    const auto cooldown = parse_wire_utc(text(node.get(), "cooldown_until"));
    if (!version || !issued || !expiry || *expiry <= *issued || *expiry - *issued > 120 * second ||
        *stamp < *issued || *stamp >= *expiry || (mode != "NORMAL" && mode != "ELEVATED" && mode != "LOCKDOWN") ||
        !cJSON_IsBool(dual) || !cJSON_IsBool(offline) || !cJSON_IsObject(entries) ||
        (!cJSON_IsNull(cooldown_node) && !cooldown)) return std::nullopt;
    Policy result{*version, std::string(session), std::string(mode), cJSON_IsTrue(offline) != 0,
                  cJSON_IsTrue(dual) != 0, *issued, *expiry, cooldown.value_or(0), {}};
    for (auto* item = entries->child; item; item = item->next) {
        Entry entry;
        const auto user = text(item, "user_id");
        const auto* active = field(item, "active");
        const auto* allow = field(item, "allow");
        if (result.entries.size() == 64 || !exact_slot(item->string, entry.slot) || !valid_wire_uuid(user) ||
            !cJSON_IsBool(active) || (!cJSON_IsBool(allow) && !cJSON_IsNull(allow)) ||
            !windows_from(field(item, "windows"), true, entry.windows) ||
            !windows_from(field(item, "temporary"), false, entry.temporary)) return std::nullopt;
        entry.user = user;
        entry.active = cJSON_IsTrue(active);
        if (cJSON_IsBool(allow)) entry.allow = cJSON_IsTrue(allow);
        result.entries.push_back(std::move(entry));
    }
    return result;
}

bool policy_current(const Policy& policy, const ClockEstimate& time) {
    return credible(time) && time.utc_us - time.uncertainty_us >= policy.issued &&
           time.utc_us + time.uncertainty_us < policy.expires;
}

bool Policy::remote_allowed(const SessionView& connection) const {
    return connection.connection == session && mode == "NORMAL" && !dual &&
           policy_current(*this, connection.time) && connection.time.utc_us - connection.time.uncertainty_us >= cooldown;
}

Verdict Policy::evaluate(int slot, const ClockEstimate& clock) const {
    if (!credible(clock)) return {"DENIED", "CLOCK_UNTRUSTED", {}, 0};
    const auto earliest = clock.utc_us - clock.uncertainty_us;
    const auto latest = clock.utc_us + clock.uncertainty_us;
    if (!policy_current(*this, clock)) return {"DENIED", "OFFLINE_POLICY_EXPIRED", {}, 0};
    if (!offline_allowed || mode != "NORMAL" || dual) return {"DENIED", "OFFLINE_POLICY_BLOCKED", {}, 0};
    if (earliest < cooldown) return {"DENIED", "DEVICE_LOCKOUT", {}, 0};
    const auto item = std::find_if(entries.begin(), entries.end(), [slot](const Entry& e) { return e.slot == slot; });
    if (item == entries.end()) return {"DENIED", "UNKNOWN_FINGERPRINT", {}, 0};
    if (!item->active) return {"DENIED", "USER_DISABLED", item->user, 0};
    if (item->allow == false) return {"DENIED", "NO_PERMISSION", item->user, 0};
    for (const auto& grant : item->temporary) {
        if (grant.start <= earliest && latest <= grant.end)
            return {"GRANTED", "ACCESS_GRANTED", item->user, std::min(grant.end, expires)};
    }
    if (item->allow == true) {
        const auto local = earliest + 7 * 3600 * second;
        const auto local_latest = latest + 7 * 3600 * second;
        const auto day_start = local - local % day;
        const auto weekday = static_cast<unsigned>((local / day + 4) % 7);
        for (const auto& window : item->windows)
            if ((window.days & (1U << weekday)) && window.start <= local - day_start &&
                local_latest - day_start < window.end)
                return {"GRANTED", "ACCESS_GRANTED", item->user,
                        std::min(day_start + window.end - 7 * 3600 * second, expires)};
        return {"DENIED", "OUTSIDE_SCHEDULE", item->user, 0};
    }
    if (std::any_of(item->temporary.begin(), item->temporary.end(), [earliest](const Window& grant) {
        return grant.end < earliest;
    })) return {"DENIED", "TEMP_ACCESS_EXPIRED", item->user, 0};
    return {"DENIED", "NO_PERMISSION", item->user, 0};
}

bool Journal::restore(std::string_view json) {
    rows_.clear();
    session_changed();
    usable_ = json.empty();
    if (usable_) return true;
    const auto node = read(json);
    if (number(node.get(), "v", 1, 1) != 1) return false;
    const auto* array = field(node.get(), "rows");
    if (!cJSON_IsArray(array) || cJSON_GetArraySize(array) > static_cast<int>(limit)) return false;
    std::vector<Record> restored;
    for (auto* item = array->child; item; item = item->next) {
        const auto version = number(item, "policy_version", 0, 2147483647);
        const auto slot = number(item, "fingerprint_id", 1, 65535);
        const auto occurred = parse_wire_utc(text(item, "occurred_at"));
        const auto result = text(item, "result");
        const auto* user = field(item, "user_id");
        if (!version || !occurred || (!slot && !cJSON_IsNull(field(item, "fingerprint_id"))) ||
            (!cJSON_IsString(user) && !cJSON_IsNull(user)) || (result != "GRANTED" && result != "DENIED")) return false;
        Record record{std::string(text(item, "event_id")), std::string(text(item, "user_id")),
                      std::string(text(item, "reason")), *occurred, *version, slot.value_or(0), result == "GRANTED"};
        if (!valid_record(record) || std::any_of(restored.begin(), restored.end(), [&](const Record& row) {
            return row.id == record.id;
        })) return false;
        restored.push_back(std::move(record));
    }
    rows_ = std::move(restored);
    usable_ = true;
    return true;
}

bool Journal::save(std::vector<Record> next, const Write& write) {
    const auto node = object();
    if (!node || !cJSON_AddNumberToObject(node.get(), "v", 1)) return false;
    auto* array = cJSON_AddArrayToObject(node.get(), "rows");
    if (!array) return false;
    for (const auto& row : next) if (!append_json(array, row)) return false;
    const auto json = print(node);
    if (json.empty() || json.size() > wire_limit) return false;
    if (!write(json)) { usable_ = false; return false; }
    rows_ = std::move(next);
    return true;
}

bool Journal::append(Record row, const Write& write) {
    if (!usable_ || rows_.size() == limit || !valid_record(row) ||
        std::any_of(rows_.begin(), rows_.end(), [&](const Record& e) { return e.id == row.id; })) return false;
    auto next = rows_;
    next.push_back(std::move(row));
    return save(std::move(next), write);
}

std::string Journal::batch(const SessionView& session) {
    if (!usable_ || rows_.empty()) return {};
    const auto node = envelope(session);
    auto* array = cJSON_AddArrayToObject(node.get(), "events");
    if (!array) return {};
    std::vector<std::string> ids;
    for (const auto& record : rows_) {
        if (ids.size() == 10 || record.occurred > session.time.utc_us - session.time.uncertainty_us) break;
        if (!append_json(array, record)) return {};
        ids.push_back(record.id);
    }
    if (ids.empty()) return {};
    auto json = print(node);
    if (json.empty() || json.size() > 4096) return {};
    offered_ = std::move(ids);
    offered_session_ = session.connection;
    return json;
}

bool Journal::acknowledge(const SessionView& session, std::string_view json, const Write& write) {
    if (!usable_ || offered_session_ != session.connection || !fresh(session, json)) return false;
    const auto node = read(json);
    const auto* array = field(node.get(), "event_ids");
    if (!cJSON_IsArray(array) || !array->child || cJSON_GetArraySize(array) > 20) return false;
    std::vector<std::string> ids;
    for (auto* id = array->child; id; id = id->next) {
        if (!cJSON_IsString(id) || !valid_wire_uuid(id->valuestring) || !contains(offered_, id->valuestring))
            return false;
        ids.emplace_back(id->valuestring);
    }
    auto remaining = rows_;
    remaining.erase(std::remove_if(remaining.begin(), remaining.end(), [&](const Record& row) {
        return contains(ids, row.id);
    }), remaining.end());
    return remaining.size() == rows_.size() || save(std::move(remaining), write);
}

void Journal::session_changed() { offered_.clear(); offered_session_.clear(); }

void OfflineClock::observe(const SessionView& session, std::int64_t now) {
    if (!credible(session.time) || !valid_wire_uuid(session.connection) || now < 0) return;
    session_ = session.connection;
    anchor_ = session.time;
    at_ = now;
}

std::optional<ClockEstimate> OfflineClock::estimate(std::string_view session, std::int64_t now) const {
    if (at_ < 0 || now < at_ || now - at_ >= 120 * second || session != session_) return std::nullopt;
    const auto age = now - at_;
    const ClockEstimate result{anchor_.utc_us + age, anchor_.uncertainty_us + (age + 9999) / 10000};
    if (!credible(result)) return std::nullopt;
    return result;
}

} // namespace tcp_lock::integrated
