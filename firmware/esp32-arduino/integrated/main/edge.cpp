#include "edge.h"
#include "iot_wire.h"
#include "pin_kdf.h"
#include <Arduino.h>
#include <cJSON.h>
#include <esp_random.h>
#include <esp_timer.h>
#include <nvs_flash.h>
#include <mbedtls/platform_util.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <memory>
#include <mutex>
#include <vector>

namespace tcp_lock::integrated {
namespace {
using Json = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;
Json own(cJSON *n) { return {n, cJSON_Delete}; }
Json object() { return own(cJSON_CreateObject()); }
Json parse(std::string_view s) { return own(cJSON_ParseWithLength(s.data(), s.size())); }
std::string dump(const cJSON *n) {
    std::unique_ptr<char, decltype(&cJSON_free)> p(cJSON_PrintUnformatted(n), cJSON_free);
    return p ? p.get() : "";
}
cJSON *get(const cJSON *n, const char *k) { return cJSON_GetObjectItemCaseSensitive(n, k); }
std::string str(const cJSON *n, const char *k) {
    auto p = get(n, k);
    return cJSON_IsString(p) ? p->valuestring : "";
}
int num(const cJSON *n, const char *k, int fallback = -1) {
    auto p = get(n, k);
    return cJSON_IsNumber(p) && p->valueint == p->valuedouble ? p->valueint : fallback;
}
void set(cJSON *n, const char *k, cJSON *v) {
    if (get(n, k))
        cJSON_ReplaceItemInObjectCaseSensitive(n, k, v);
    else
        cJSON_AddItemToObject(n, k, v);
}
void put(cJSON *n, const char *k, const std::string &v) { set(n, k, cJSON_CreateString(v.c_str())); }
void put(cJSON *n, const char *k, int v) { set(n, k, cJSON_CreateNumber(v)); }
void flag(cJSON *n, const char *k, bool b) { set(n, k, cJSON_CreateBool(b)); }
std::string hex(const uint8_t *p, size_t n) {
    const char digits[] = "0123456789abcdef";
    std::string out;
    for (size_t i = 0; i < n; i++) {
        out += digits[p[i] >> 4];
        out += digits[p[i] & 15];
    }
    return out;
}
std::string uuid() {
    uint8_t b[16];
    esp_fill_random(b, sizeof(b));
    b[6] = (b[6] & 15) | 64;
    b[8] = (b[8] & 63) | 128;
    const auto h = hex(b, sizeof(b));
    return h.substr(0, 8) + "-" + h.substr(8, 4) + "-" + h.substr(12, 4) + "-" + h.substr(16, 4) + "-" +
           h.substr(20);
}
constexpr int64_t second = 1000000;
int64_t tick() { return esp_timer_get_time(); }
constexpr char defaults[] =
    R"({"door_open_alarm_seconds":300,"failed_scan_lockout_threshold":5,"failed_scan_cooldown_seconds":15,"relock_if_not_open_seconds":5,"dual_approval_window_seconds":30})";
constexpr const char *fields[] = {"door_open_alarm_seconds", "failed_scan_lockout_threshold",
                                  "failed_scan_cooldown_seconds", "relock_if_not_open_seconds",
                                  "dual_approval_window_seconds"};
const char *hints[] = {"Bao mo: phut", "Sai:0/5/10/15/20", "Cho:15..300 giay", "Khoa:5..15 giay",
                       "Dual:30..60 giay"};
Json state = own(nullptr), logbook = own(nullptr);
std::mutex mutex;
nvs_handle_t core, logs;
std::atomic<unsigned> changes{1}, epoch{1};
std::atomic<bool> paired{false}, link_up{false};
std::atomic<bool> pin_busy{false};
std::atomic<bool> menu_auth_pending{false};
std::atomic<unsigned> pin_cancel{0};
bool pin_cancelled = false; // Accessed only by the state worker while holding mutex.
std::atomic<int64_t> setup_until{0}, job_deadline{0};
int64_t clock_utc = 0, clock_tick = 0, admin_until = 0, dual_until = 0;
int64_t cooldowns[3]{};
const char *methods[] = {"FINGERPRINT", "UNLOCK", "ADMIN"};
std::string first_user, first_slot;
int64_t worker_due = 0;
std::atomic<bool> held{false};
bool alert_active = false, fingerprint_data_ok = true;
std::atomic<int64_t> pair_window{0};
QueueHandle_t keys;
unsigned exit_count = 0;
std::atomic<unsigned> exits{0};
struct Job {
    int slot = 0;
    bool remove = false;
    std::string user, command;
    int revision = 0;
    bool create_user = false;
};
Job job;
std::string remote_id;

struct Grant {
    std::string id, method, user, command, details;
    int slot;
    int64_t deadline;
};
std::vector<Grant> grants;
struct Evidence {
    int64_t at;
    int weight;
    std::string id;
};
std::vector<Evidence> risk;
std::string display1, display2;
int64_t display_until = 0;
enum class Page {
    idle,
    physical,
    setup_admin,
    repeat_admin,
    setup_unlock,
    repeat_unlock,
    unlock,
    admin,
    menu,
    list,
    select_enroll,
    enroll_slot,
    select_delete,
    confirm_delete,
    select_user,
    user_status,
    mode,
    dual,
    config,
    config_value,
    pin_kind,
    current_admin,
    new_pin,
    repeat_pin,
    pair,
    resolve
};
Page page = Page::idle;
std::string digits, draft_admin, draft_pin, selected_user;
int selected_slot = 0, setting = 0, page_index = 0;
bool admin_pin = false;
bool input_overflow = false;
char admin_action = 0;
int64_t touched = 0;
void wipe(std::string &s) {
    if (!s.empty())
        mbedtls_platform_zeroize(s.data(), s.size());
    s.clear();
}
void close_menu() {
    page = Page::idle;
    admin_until = 0;
    admin_action = 0;
    input_overflow = false;
    wipe(digits);
    wipe(draft_pin);
    wipe(draft_admin);
}
void screen(std::string a, std::string b = "", int seconds = 3) {
    display1 = std::move(a);
    display2 = std::move(b);
    display_until = tick() + seconds * second;
}
bool write_blob(nvs_handle_t h, const char *key, const cJSON *value) {
    auto data = dump(value);
    return h && !data.empty() && nvs_set_blob(h, key, data.data(), data.size()) == ESP_OK &&
           nvs_commit(h) == ESP_OK;
}
Json load_blob(nvs_handle_t h, const char *key, const char *empty) {
    size_t size = 0;
    auto result = nvs_get_blob(h, key, nullptr, &size);
    if (result == ESP_ERR_NVS_NOT_FOUND)
        return parse(empty);
    if (result != ESP_OK || !size || size > 28000)
        return own(nullptr);
    std::string s(size, '\0');
    return nvs_get_blob(h, key, s.data(), &size) == ESP_OK ? parse(s) : own(nullptr);
}
bool save(Json &next) {
    // Reserve room for the envelope and at least one journal record in every heartbeat.
    auto public_data = object();
    for (auto key : {"revision", "mode", "dual", "operating", "people", "fingerprints", "receipts", "alerts"})
        set(public_data.get(), key, cJSON_Duplicate(get(next.get(), key), true));
    if (dump(public_data.get()).size() > 5500)
        return false;
    if (!write_blob(core, "state", next.get()))
        return false;
    state = std::move(next);
    ++changes;
    auto op = get(state.get(), "operating");
    configure_operating(num(op, fields[0], 300), num(op, fields[3], 5));
    paired = cJSON_IsTrue(get(state.get(), "paired"));
    return true;
}
int rev() { return num(state.get(), "revision", 0); }
Json copy_state() { return own(cJSON_Duplicate(state.get(), true)); }
cJSON *find(const cJSON *a, const char *k, const std::string &v) {
    for (auto p = a ? a->child : nullptr; p; p = p->next)
        if (str(p, k) == v)
            return p;
    return nullptr;
}
cJSON *binding(const cJSON *s, int slot) {
    auto a = get(s, "fingerprints");
    for (auto p = a ? a->child : nullptr; p; p = p->next)
        if (num(p, "slot") == slot)
            return p;
    return nullptr;
}
std::string record(const char *kind, const char *method, const char *result, const std::string &reason,
                   const std::string &user = "", int slot = 0, const std::string &command = "",
                   cJSON *extra = nullptr) {
    if (!logbook)
        return "";
    auto next = own(cJSON_Duplicate(logbook.get(), true));
    auto rows = get(next.get(), "rows");
    if (!rows)
        return "";
    if (cJSON_GetArraySize(rows) >= 16) {
        int at = 0;
        for (auto p = rows->child; p; p = p->next, ++at)
            if (str(p, "kind") == "ACCESS" && str(p, "result") != "DENIED")
                break;
        if (at == cJSON_GetArraySize(rows))
            at = 0;
        cJSON_DeleteItemFromArray(rows, at);
        put(next.get(), "loss", num(next.get(), "loss") + 1);
    }
    auto row = extra ? own(cJSON_Duplicate(extra, true)) : object();
    const auto id = uuid();
    put(row.get(), "id", id);
    put(row.get(), "method", method);
    put(row.get(), "kind", kind);
    put(row.get(), "result", result);
    put(row.get(), "reason", reason);
    put(row.get(), "revision", rev());
    if (clock_utc && tick() - clock_tick < 60 * second)
        put(row.get(), "at", format_wire_utc(clock_utc + tick() - clock_tick));
    else
        set(row.get(), "at", cJSON_CreateNull());
    if (!user.empty())
        put(row.get(), "user", user);
    if (slot)
        put(row.get(), "slot", slot);
    if (!command.empty())
        put(row.get(), "command_id", command);
    int seq = num(next.get(), "seq") + 1;
    put(next.get(), "seq", seq);
    put(row.get(), "sequence", seq);
    cJSON_AddItemToArray(rows, row.release());
    if (write_blob(logs, "journal", next.get()))
        logbook = std::move(next);
    else {
        put(logbook.get(), "loss", num(logbook.get(), "loss") + 1);
        return "";
    }
    ++changes;
    return id;
}
bool pin_format(const std::string &p) {
    return p.size() >= 6 && p.size() <= 8 && p.find_first_not_of("0123456789") == std::string::npos;
}
std::string hash_pin(const std::string &p, const std::string &salt) {
    if (pin_cancelled || salt.size() != 32)
        return "";
    pin_busy = true;
    const auto generation = pin_cancel.load();
    struct PinCpu {
        uint32_t previous = getCpuFrequencyMhz();
        PinCpu() { setCpuFrequencyMhz(240); }
        ~PinCpu() { setCpuFrequencyMhz(previous); }
    } cpu;
    const auto started = tick();
    Serial.println("PIN_KDF_BEGIN");
    uint8_t digest[32]{};
    const bool ok = derive_pin(reinterpret_cast<const uint8_t *>(p.data()), p.size(),
                               reinterpret_cast<const uint8_t *>(salt.data()), salt.size(), 100000,
                               digest, [generation] {
                                   vTaskDelay(1);
                                   return pin_cancel.load() == generation;
                               });
    pin_cancelled = pin_cancel.load() != generation;
    Serial.printf("PIN_KDF_END ms=%lld ok=%d\n", static_cast<long long>((tick() - started) / 1000), ok);
    pin_busy = false;
    if (!ok || pin_cancelled) {
        mbedtls_platform_zeroize(digest, sizeof(digest));
        return "";
    }
    auto out = hex(digest, sizeof(digest));
    mbedtls_platform_zeroize(digest, sizeof(digest));
    return out;
}
bool credential_valid(const char *kind) {
    auto value = get(get(state.get(), "pins"), kind);
    const auto salt = str(value, "salt"), hash = str(value, "hash");
    return salt.size() == 32 && hash.size() == 64 &&
           salt.find_first_not_of("0123456789abcdef") == std::string::npos &&
           hash.find_first_not_of("0123456789abcdef") == std::string::npos;
}
bool matches(const std::string &p, const char *kind) {
    if (pin_cancelled || !credential_valid(kind) || !pin_format(p))
        return false;
    auto value = get(get(state.get(), "pins"), kind);
    auto digest = hash_pin(p, str(value, "salt"));
    auto saved = str(value, "hash");
    if (digest.size() != 64 || saved.size() != 64)
        return false;
    unsigned diff = 0;
    for (unsigned i = 0; i < 64; i++)
        diff |= digest[i] ^ saved[i];
    return diff == 0;
}
bool store_pin(cJSON *pins, const char *kind, const std::string &pin) {
    uint8_t bytes[16];
    esp_fill_random(bytes, sizeof(bytes));
    auto salt = hex(bytes, sizeof(bytes));
    auto digest = hash_pin(pin, salt);
    if (digest.empty())
        return false;
    auto cred = object();
    put(cred.get(), "salt", salt);
    put(cred.get(), "hash", digest);
    set(pins, kind, cred.release());
    return true;
}
void receipt(cJSON *s, const std::string &id, const char *status, const std::string &reason = "") {
    if (id.empty())
        return;
    auto arr = get(s, "receipts");
    if (auto old = find(arr, "id", id))
        cJSON_Delete(cJSON_DetachItemViaPointer(arr, old));
    if (cJSON_GetArraySize(arr) >= 8)
        cJSON_DeleteItemFromArray(arr, 0);
    auto r = object();
    put(r.get(), "id", id);
    put(r.get(), "status", status);
    put(r.get(), "revision", num(s, "revision"));
    if (!reason.empty())
        put(r.get(), "reason", reason);
    cJSON_AddItemToArray(arr, r.release());
}
bool mutation(Json &next, const char *action, const std::string &command = "", const std::string &user = "",
              int slot = 0, cJSON *details = nullptr) {
    put(next.get(), "revision", rev() + 1);
    receipt(next.get(), command, "EXECUTED");
    if (!save(next))
        return false;
    record("AUDIT", command.empty() ? "LOCAL_ADMIN" : "WEB_ADMIN", "APPLIED", action, user, slot, command,
           details);
    return true;
}
bool has_alert(const char *code) {
    auto a = get(state.get(), "alerts");
    for (auto p = a ? a->child : nullptr; p; p = p->next)
        if (cJSON_IsString(p) && !strcmp(p->valuestring, code))
            return true;
    return false;
}
void alert(const char *code, bool active, cJSON *evidence = nullptr) {
    if (has_alert(code) == active)
        return;
    auto next = copy_state();
    auto arr = get(next.get(), "alerts");
    if (active)
        cJSON_AddItemToArray(arr, cJSON_CreateString(code));
    else
        for (auto p = arr->child; p; p = p->next)
            if (!strcmp(p->valuestring, code)) {
                cJSON_Delete(cJSON_DetachItemViaPointer(arr, p));
                break;
            }
    if (save(next))
        record("ALERT", "SYSTEM", active ? "OPEN" : "RESOLVED", code, "", 0, "", evidence);
}
void score(const std::string &id, int weight) {
    if (!weight)
        return;
    const auto now = tick();
    risk.erase(
        std::remove_if(risk.begin(), risk.end(), [&](const auto &e) { return now - e.at >= 60 * second; }),
        risk.end());
    if (risk.size() >= 20)
        risk.erase(risk.begin());
    risk.push_back({now, weight, id});
    int total = 0;
    auto evidence = object();
    auto ids = cJSON_AddArrayToObject(evidence.get(), "evidence");
    for (const auto &e : risk) {
        total += e.weight;
        if (!e.id.empty())
            cJSON_AddItemToArray(ids, cJSON_CreateString(e.id.c_str()));
    }
    put(evidence.get(), "score", total);
    if (total >= 3)
        alert(total >= 8 ? "RISK_HIGH" : "RISK_MEDIUM", true, evidence.get());
    if (total >= 8 && str(state.get(), "mode") == "NORMAL") {
        auto next = copy_state();
        put(next.get(), "mode", "ELEVATED");
        put(next.get(), "revision", rev() + 1);
        if (save(next)) {
            ++epoch;
            first_user.clear();
            record("AUDIT", "SYSTEM", "APPLIED", "RISK_ELEVATED");
        }
    }
}
int wait_seconds(int i) { return std::max(0, int(std::ceil(double(cooldowns[i] - tick()) / second))); }
bool attempt(int i, bool valid) {
    auto next = copy_state();
    auto fails = get(next.get(), "failures");
    auto rem = get(next.get(), "remaining");
    int before = num(fails, methods[i], 0);
    if (cooldowns[i] && !wait_seconds(i)) {
        before = 0;
        cooldowns[i] = 0;
    }
    int count = valid ? 0 : before + 1;
    auto op = get(next.get(), "operating");
    int limit = i ? 5 : num(op, fields[1], 0);
    int seconds = limit && count >= limit ? (i ? 15 : num(op, fields[2], 15)) : 0;
    if (before == count && !num(rem, methods[i], 0))
        return true;
    put(fails, methods[i], count);
    put(rem, methods[i], seconds);
    if (!save(next))
        return false;
    if (seconds)
        cooldowns[i] = tick() + seconds * second;
    if (seconds && i != 2)
        ++epoch;
    if (count == 5) {
        alert("MULTIPLE_FAILED_ATTEMPTS", true);
        post_intent(Intent{{}, 0, 0, false, false, Notice::cooldown});
    }
    return true;
}
bool check_admin(const std::string &pin) {
    if (wait_seconds(2))
        return false;
    bool ok = matches(pin, "ADMIN");
    if (pin_cancelled)
        return false;
    if (!attempt(2, ok))
        return false;
    if (!ok)
        record("AUDIT", "LOCAL_ADMIN", "DENIED", "INVALID_ADMIN_PIN");
    return ok;
}
void access(int slot, const std::string &pin, const char *method, const std::string &command = "",
            int64_t deadline = 0) {
    bool fp = std::string_view(method) == "FINGERPRINT", remote = !command.empty();
    auto map = binding(state.get(), slot);
    const auto user = str(map, "userId"), mode = str(state.get(), "mode");
    const bool person_exists = find(get(state.get(), "people"), "id", user) != nullptr;
    const bool person_active = cJSON_IsTrue(get(find(get(state.get(), "people"), "id", user), "active"));
    bool dual = cJSON_IsTrue(get(state.get(), "dual")) || mode == "ELEVATED";
    const char *reason = "ACCESS_GRANTED", *result = "GRANTED";
    auto extra = object();
    if (rev() <= 0 || (fp && !fingerprint_data_ok) || (!fp && !remote && !credential_valid("UNLOCK")))
        reason = "LOCAL_DATA_ERROR";
    else if (wait_seconds(0) || wait_seconds(1))
        reason = "DEVICE_LOCKOUT";
    else if (fp && !attempt(0, slot != 0))
        reason = "LOCAL_DATA_ERROR";
    else if (mode == "LOCKDOWN")
        reason = "LOCKDOWN_ACTIVE";
    else if (fp && !person_exists)
        reason = "UNKNOWN_FINGERPRINT";
    else if (fp && !person_active)
        reason = "USER_DISABLED";
    else if (dual && !fp)
        reason = "DUAL_FINGERPRINT_REQUIRED";
    else if (!fp && !remote) {
        bool ok = matches(pin, "UNLOCK");
        if (pin_cancelled)
            return;
        if (!attempt(1, ok))
            reason = "LOCAL_DATA_ERROR";
        else if (!ok)
            reason = "INVALID_PIN";
    } else if (fp && dual) {
        if (!first_user.empty() &&
            (tick() >= dual_until ||
             !cJSON_IsTrue(get(find(get(state.get(), "people"), "id", first_user), "active")) ||
             str(binding(state.get(), atoi(first_slot.c_str())), "userId") != first_user))
            first_user.clear();
        if (first_user.empty()) {
            first_user = user;
            first_slot = std::to_string(slot);
            dual_until = tick() + num(get(state.get(), "operating"), fields[4]) * second;
        }
        if (first_user == user)
            reason = "SECOND_APPROVER_REQUIRED";
        else {
            auto arr = cJSON_AddArrayToObject(extra.get(), "approvers");
            cJSON_AddItemToArray(arr, cJSON_CreateString(first_user.c_str()));
            cJSON_AddItemToArray(arr, cJSON_CreateString(user.c_str()));
            first_user.clear();
        }
    }
    if (!strcmp(reason, "ACCESS_GRANTED")) {
        Intent intent{};
        intent.unlock = true;
        intent.notice = Notice::granted;
        intent.epoch = epoch.load();
        intent.offline = !remote;
        intent.deadline = remote ? std::min(deadline, tick() + second) : tick() + second;
        const auto id = remote ? command : uuid();
        snprintf(intent.command_id, sizeof(intent.command_id), "%s", id.c_str());
        // An OPEN door at boot deliberately has no initial servo command/attach.
        // Let the hardware worker attempt attachment for an authorized unlock;
        // its completion is the only source of GRANTED/EXECUTED.
        if (grants.size() >= 4 || !post_intent(intent)) {
            reason = "DEVICE_ERROR";
        } else {
            grants.push_back({id, method, user, command, dump(extra.get()), slot, intent.deadline});
            if (remote) {
                remote_id = command;
            }
            return;
        }
    } else if (!strcmp(reason, "SECOND_APPROVER_REQUIRED"))
        post_intent(Intent{{}, 0, 0, false, false, Notice::second_person});
    else
        post_intent(Intent{{}, 0, 0, false, false, Notice::denied});
    if (strcmp(reason, "ACCESS_GRANTED") && strcmp(reason, "REMOTE_UNLOCK_BY_ADMIN"))
        result = !strcmp(reason, "SECOND_APPROVER_REQUIRED")                                ? "PENDING"
                 : (!strcmp(reason, "DEVICE_ERROR") || !strcmp(reason, "LOCAL_DATA_ERROR")) ? "ERROR"
                                                                                            : "DENIED";
    auto id = record("ACCESS", method, result, reason, user, slot, command, extra.get());
    Serial.printf("ACCESS_DIAG method=%s slot=%d result=%s reason=%s mode=%s dual=%d\n",
                  method, slot, result, reason, mode.c_str(), dual);
    score(id, !strcmp(reason, "UNKNOWN_FINGERPRINT") || !strcmp(reason, "INVALID_PIN") ||
                      !strcmp(reason, "REMOTE_UNLOCK_BY_ADMIN")
                  ? 1
              : !strcmp(reason, "USER_DISABLED") ? 2
                                                 : 0);
    if (remote && remote_id != command) {
        auto next = copy_state();
        receipt(next.get(), command, "FAILED", reason);
        save(next);
    }
}
bool operating_valid(const cJSON *op) {
    auto range = [&](int i, int low, int high, int step) {
        int value = num(op, fields[i]);
        return value >= low && value <= high && value % step == 0;
    };
    auto threshold = get(op, fields[1]);
    return range(0, 300, 3600, 60) && (cJSON_IsNull(threshold) || range(1, 5, 20, 5)) &&
           range(2, 15, 300, 15) && range(3, 5, 15, 1) && range(4, 30, 60, 5);
}
std::string edit(const std::string &action, cJSON *args, const std::string &command = "",
                 int64_t deadline = 0) {
    if (!rev() || (!command.size() && tick() >= admin_until))
        return "ADMIN_REQUIRED";
    if (job.slot || !remote_id.empty())
        return "DEVICE_BUSY";
    auto next = copy_state();
    auto people = get(next.get(), "people");
    auto uid = str(args, "user");
    auto user = find(people, "id", uid);
    int slot = num(args, "slot", 0);
    auto details = object();
    if (action == "SAVE_USER") {
        if ((!uid.empty() && !user) || !cJSON_IsBool(get(args, "active")))
            return "INVALID_USER";
        if (!user) {
            if (cJSON_GetArraySize(people) >= 16)
                return "STORAGE_FULL";
            user = cJSON_CreateObject();
            cJSON_AddItemToArray(people, user);
            uid = uuid();
            put(user, "id", uid);
            put(user, "code", "U" + std::to_string(rev() + 1));
        }
        auto name = str(args, "name");
        const auto characters =
            std::count_if(name.begin(), name.end(), [](unsigned char c) { return (c & 0xc0) != 0x80; });
        if (characters > 100)
            return "INVALID_USER";
        put(user, "name", name);
        flag(user, "active", cJSON_IsTrue(get(args, "active")));
    } else if (action == "SECURITY") {
        auto mode = str(args, "mode");
        if ((mode != "NORMAL" && mode != "ELEVATED" && mode != "LOCKDOWN") || !cJSON_IsBool(get(args, "dual")))
            return "INVALID_SETTINGS";
        auto previous = object(), updated = object();
        put(previous.get(), "mode", str(state.get(), "mode"));
        flag(previous.get(), "dual", cJSON_IsTrue(get(state.get(), "dual")));
        put(updated.get(), "mode", mode);
        flag(updated.get(), "dual", cJSON_IsTrue(get(args, "dual")));
        set(details.get(), "old", previous.release());
        set(details.get(), "new", updated.release());
        put(next.get(), "mode", mode);
        flag(next.get(), "dual", cJSON_IsTrue(get(args, "dual")));
    } else if (action == "OPERATING") {
        auto op = get(args, "settings");
        if (!operating_valid(op))
            return "INVALID_SETTINGS";
        set(details.get(), "old", cJSON_Duplicate(get(next.get(), "operating"), true));
        set(details.get(), "new", cJSON_Duplicate(op, true));
        set(next.get(), "operating", cJSON_Duplicate(op, true));
    } else if (action == "PIN") {
        const auto kind = str(args, "pin_type"), pin = str(args, "pin");
        if (!pin_format(pin) || (kind != "ADMIN" && kind != "UNLOCK"))
            return "INVALID_PIN_FORMAT";
        if (kind == "ADMIN" && !check_admin(str(args, "current")))
            return "INVALID_ADMIN_PIN";
        if (matches(pin, kind == "ADMIN" ? "UNLOCK" : "ADMIN"))
            return "PIN_CONFLICT";
        next = copy_state();
        if (!store_pin(get(next.get(), "pins"), kind.c_str(), pin))
            return "LOCAL_DATA_ERROR";
    } else if (action == "ENROLL" || action == "DELETE_PRINT") {
        const bool cleanup =
            action == "DELETE_PRINT" && command.empty() && uid.empty() && !binding(next.get(), slot);
        if ((!user && !cleanup) || slot < 0 || (slot == 0 && action == "DELETE_PRINT") ||
            unsigned(slot) >= fingerprint_capacity())
            return "INVALID_SLOT";
        auto map = binding(next.get(), slot);
        if (action == "ENROLL" && (!cJSON_IsTrue(get(user, "active")) || map ||
                                   cJSON_GetArraySize(get(next.get(), "fingerprints")) >= 24))
            return "ENROLL_FAILED";
        if (action == "DELETE_PRINT") {
            if (!cleanup && (!map || str(map, "userId") != uid))
                return "SLOT_BINDING_CHANGED";
            if (map)
                cJSON_Delete(cJSON_DetachItemViaPointer(get(next.get(), "fingerprints"), map));
            put(next.get(), "revision", rev() + 1);
        }
        if (deadline && tick() >= deadline)
            return "COMMAND_EXPIRED";
        receipt(next.get(), command, "ACCEPTED");
        if (!save(next))
            return "LOCAL_DATA_ERROR";
        if (action == "DELETE_PRINT")
            record("AUDIT", command.empty() ? "LOCAL_ADMIN" : "WEB_ADMIN", "APPLIED", "BINDING_REVOKED", uid,
                   slot, command);
        job = {slot ? slot : -1, action == "DELETE_PRINT", uid, command, rev()};
        job_deadline = worker_due ? std::min(worker_due, tick() + 60 * second) : tick() + 60 * second;
        if (!post_enrollment({slot, 1, job_deadline, job.remove})) {
            job = {};
            job_deadline = 0;
            return "DEVICE_BUSY";
        }
        return "";
    } else if (action == "RESOLVE") {
        auto code = str(args, "alert");
        if (code == "DOOR_LEFT_OPEN" || !has_alert(code.c_str()))
            return "ALERT_UNAVAILABLE";
        alert(code.c_str(), false);
        next = copy_state();
    } else
        return "UNKNOWN_COMMAND";
    if (deadline && tick() >= deadline)
        return "COMMAND_EXPIRED";
    if (!mutation(next, action.c_str(), command, uid, slot, details.get()))
        return "LOCAL_DATA_ERROR";
    if (action == "SECURITY") {
        first_user.clear();
        ++epoch;
    }
    if (action == "SAVE_USER")
        ++epoch;
    if (action == "PIN")
        close_menu();
    return "";
}
void next_page(Page dest) {
    page = dest;
    wipe(digits);
    input_overflow = false;
    display_until = 0;
    touched = tick();
}
void menu_result(const std::string &reason) {
    Serial.printf("MENU_RESULT reason=%s\n", reason.empty() ? "OK" : reason.c_str());
    close_menu();
    screen(reason.empty() ? "Da luu" : "Tu choi", reason.empty() ? "# Menu" : reason);
}
cJSON *by_code(int code) { return find(get(state.get(), "people"), "code", "U" + std::to_string(code)); }
void keypress(char key) {
    struct UiTrace {
        Page before = page;
        const char *event;
        ~UiTrace() {
            Serial.printf("UI_STATE from=%u to=%u event=%s\n", unsigned(before), unsigned(page), event);
        }
    } trace{page, key == '#' ? "CONFIRM" : key == '*' ? "CANCEL" : "INPUT"};
    pin_cancelled = false;
    const auto now = tick();
    if (key == '*') {
        close_menu();
        display_until = 0;
        return;
    }
    if (page != Page::idle && now - touched >= 30 * second)
        close_menu();
    if (page >= Page::menu && now >= admin_until) {
        close_menu();
        return;
    }
    touched = now;
    if (page >= Page::menu)
        admin_until = now + 30 * second;
    if (page == Page::idle) {
        if (!rev()) {
            if (key == 'C' && now < setup_until) {
                next_page(Page::physical);
                return;
            }
            screen("Kich hoat qua USB", "Gui KEYPAD_SETUP");
            return;
        }
        if (key == '#' || (key >= 'A' && key <= 'D')) {
            admin_action = key == '#' ? 0 : key;
            next_page(Page::admin);
            return;
        }
        if (key >= '0' && key <= '9') {
            next_page(Page::unlock);
            digits = key;
        }
        return;
    }
    if (page == Page::physical) {
        if (key == '#')
            next_page(Page::setup_admin);
        return;
    }
    if (page == Page::menu) {
        switch (key) {
        case '1': {
            auto args = object();
            put(args.get(), "name", "");
            flag(args.get(), "active", true);
            auto result = edit("SAVE_USER", args.get());
            menu_result(result);
            if (result.empty())
                screen("Nguoi dung moi", "Ma U" + std::to_string(rev()));
            break;
        }
        case '2':
            next_page(Page::select_enroll);
            break;
        case '3':
            next_page(Page::select_delete);
            break;
        case '4':
            next_page(Page::select_user);
            break;
        case '5':
            next_page(Page::mode);
            break;
        case '6':
            next_page(Page::dual);
            break;
        case '7':
            next_page(Page::config);
            break;
        case '8':
            next_page(Page::pin_kind);
            break;
        case '9':
            next_page(Page::pair);
            break;
        case 'A':
            next_page(Page::resolve);
            break;
        case 'D':
            page_index = 0;
            next_page(Page::list);
            break;
        default:
            screen("Chon 1..9 A/D", "* Thoat");
            break;
        }
        return;
    }
    if (page == Page::list) {
        if (key == '#')
            ++page_index;
        return;
    }
    if (key >= '0' && key <= '9') {
        display_until = 0;
        const bool choice = page == Page::mode || page == Page::dual || page == Page::pair ||
                            page == Page::config || page == Page::pin_kind || page == Page::user_status;
        if (choice)
            digits = key;
        else if (digits.size() < 8)
            digits += key;
        else {
            input_overflow = true;
            screen("Qua 8 chu so", "# Nhap lai * Huy");
        }
        return;
    }
    if (key != '#')
        return;
    if (input_overflow) {
        wipe(digits);
        input_overflow = false;
        screen("Qua 8 chu so", "Nhap lai * Huy");
        return;
    }
    auto args = object();
    int number = digits.empty() ? -1 : atoi(digits.c_str());
    std::string error;
    switch (page) {
    case Page::setup_admin:
    case Page::setup_unlock:
    case Page::new_pin:
        if (!pin_format(digits)) {
            wipe(digits);
            screen("Can 6-8 chu so");
            return;
        }
        draft_pin = digits;
        next_page(page == Page::new_pin       ? Page::repeat_pin
                  : page == Page::setup_admin ? Page::repeat_admin
                                              : Page::repeat_unlock);
        return;
    case Page::repeat_admin:
    case Page::repeat_unlock:
    case Page::repeat_pin: {
        if (digits != draft_pin) {
            close_menu();
            screen("PIN khong khop");
            return;
        }
        if (page == Page::repeat_admin) {
            draft_admin = digits;
            wipe(draft_pin);
            next_page(Page::setup_unlock);
            return;
        }
        if (page == Page::repeat_unlock) {
            if (rev() || now >= setup_until || digits == draft_admin) {
                menu_result("INVALID_SETUP");
                return;
            }
            auto next = copy_state();
            auto pins = get(next.get(), "pins");
            bool ok = store_pin(pins, "ADMIN", draft_admin) && store_pin(pins, "UNLOCK", digits) &&
                      mutation(next, "INITIALIZED");
            setup_until = 0;
            menu_result(ok ? "" : "LOCAL_DATA_ERROR");
            return;
        }
        put(args.get(), "pin_type", admin_pin ? "ADMIN" : "UNLOCK");
        put(args.get(), "current", draft_admin);
        put(args.get(), "pin", digits);
        menu_result(edit("PIN", args.get()));
        return;
    }
    case Page::unlock: {
        auto pin = digits;
        close_menu();
        access(0, pin, "PIN");
        wipe(pin);
        return;
    }
    case Page::admin: {
        menu_auth_pending = true;
        const bool authenticated = check_admin(digits);
        menu_auth_pending = false;
        if (!authenticated)
            xQueueReset(keys);
        if (authenticated) {
            admin_until = tick() + 30 * second;
            switch (admin_action) {
            case 'A':
                if (job.slot || !remote_id.empty() || !fingerprint_capacity() ||
                    cJSON_GetArraySize(get(state.get(), "people")) >= 16 ||
                    cJSON_GetArraySize(get(state.get(), "fingerprints")) >= 24) {
                    menu_result("ENROLL_UNAVAILABLE");
                    return;
                }
                selected_user.clear();
                next_page(Page::enroll_slot);
                break;
            case 'B':
                next_page(Page::select_delete);
                break;
            case 'C':
                draft_admin = digits;
                next_page(Page::pin_kind);
                break;
            case 'D':
                page_index = 0;
                next_page(Page::list);
                break;
            default:
                next_page(Page::menu);
                break;
            }
        } else {
            close_menu();
            if (pin_cancelled)
                display_until = 0;
            else
                screen("Tu choi quan tri", wait_seconds(2) ? "Tam khoa 15 giay" : "Sai PIN");
        }
        return;
    }
    case Page::pin_kind:
        if (number != 1 && number != 2) {
            wipe(digits);
            screen("Chon 1 hoac 2", "1 Mo cua 2 Admin");
            return;
        }
        admin_pin = number == 2;
        next_page(admin_pin && admin_action != 'C' ? Page::current_admin : Page::new_pin);
        return;
    case Page::current_admin:
        if (!check_admin(digits)) {
            if (pin_cancelled) {
                close_menu();
                display_until = 0;
            } else
                menu_result("INVALID_ADMIN_PIN");
            return;
        }
        draft_admin = digits;
        next_page(Page::new_pin);
        return;
    case Page::enroll_slot:
        if (job.slot || !remote_id.empty() || (selected_user.empty() &&
            (cJSON_GetArraySize(get(state.get(), "people")) >= 16 ||
             cJSON_GetArraySize(get(state.get(), "fingerprints")) >= 24))) {
            menu_result("DEVICE_BUSY");
            return;
        }
        if (number <= 0 || unsigned(number) >= fingerprint_capacity()) {
            wipe(digits);
            screen("ID khong hop le", "1.." + std::to_string(fingerprint_capacity() ? fingerprint_capacity() - 1 : 0));
            return;
        }
        if (binding(state.get(), number)) {
            wipe(digits);
            screen("ID da co van tay", "Chon ID khac");
            return;
        }
        if (selected_user.empty()) {
            // Create the user and mapping together only after storing this exact slot.
            job = {number, false, uuid(), "", rev(), true};
            job_deadline = tick() + 60 * second;
            if (!post_enrollment({number, 1, job_deadline, false})) {
                job = {};
                job_deadline = 0;
                menu_result("DEVICE_BUSY");
                return;
            }
            close_menu();
        } else {
            put(args.get(), "user", selected_user);
            put(args.get(), "slot", number);
            error = edit("ENROLL", args.get());
            close_menu();
            if (!error.empty())
                screen("Tu choi", error);
        }
        return;
    case Page::select_user:
    case Page::select_enroll: {
        auto person = by_code(number);
        if (!person) {
            menu_result("UNKNOWN_USER");
            return;
        }
        selected_user = str(person, "id");
        if (page == Page::select_user) {
            next_page(Page::user_status);
            return;
        }
        next_page(Page::enroll_slot);
        return;
    }
    case Page::select_delete: {
        if (number <= 0 || unsigned(number) >= fingerprint_capacity()) {
            menu_result("INVALID_SLOT");
            return;
        }
        auto map = binding(state.get(), number);
        selected_user = str(map, "userId");
        selected_slot = number;
        next_page(Page::confirm_delete);
        return;
    }
    case Page::confirm_delete:
        put(args.get(), "user", selected_user);
        put(args.get(), "slot", selected_slot);
        error = edit("DELETE_PRINT", args.get());
        close_menu();
        if (!error.empty())
            screen("Tu choi", error);
        return;
    case Page::user_status:
        if (number != 0 && number != 1) {
            wipe(digits);
            screen("Chon 0 hoac 1", "0 Tat 1 Bat");
            return;
        }
        put(args.get(), "user", selected_user);
        put(args.get(), "name", str(find(get(state.get(), "people"), "id", selected_user), "name"));
        flag(args.get(), "active", number);
        menu_result(edit("SAVE_USER", args.get()));
        return;
    case Page::mode:
    case Page::dual: {
        if (number < 0 || number > (page == Page::mode ? 2 : 1)) {
            wipe(digits);
            screen(page == Page::mode ? "Chon 0, 1 hoac 2" : "Chon 0 hoac 1", "Nhap roi bam #");
            return;
        }
        const char *modes[] = {"NORMAL", "ELEVATED", "LOCKDOWN"};
        put(args.get(), "mode", page == Page::mode ? modes[number] : str(state.get(), "mode"));
        flag(args.get(), "dual", page == Page::dual ? number : cJSON_IsTrue(get(state.get(), "dual")));
        menu_result(edit("SECURITY", args.get()));
        return;
    }
    case Page::config:
        if (number >= 1 && number <= 5) {
            setting = number - 1;
            next_page(Page::config_value);
        } else {
            wipe(digits);
            screen("Chon muc 1..5", "Nhap roi bam #");
        }
        return;
    case Page::config_value: {
        if (digits.empty()) {
            close_menu();
            screen("Giu gia tri cu", "# Menu");
            return;
        }
        const char *ranges[] = {"5..60 phut", "0/5/10/15/20", "15..300 buoc15", "5..15 giay", "30..60 buoc5"};
        if (setting == 0 && (number < 5 || number > 60)) {
            wipe(digits);
            screen("Gia tri sai", ranges[setting]);
            return;
        }
        auto op = cJSON_Duplicate(get(state.get(), "operating"), true);
        if (setting == 1 && !number)
            set(op, fields[setting], cJSON_CreateNull());
        else
            put(op, fields[setting], setting == 0 ? number * 60 : number);
        set(args.get(), "settings", op);
        if (!operating_valid(op)) {
            wipe(digits);
            screen("Gia tri sai", ranges[setting]);
            return;
        }
        menu_result(edit("OPERATING", args.get()));
        return;
    }
    case Page::pair: {
        if (number != 0 && number != 1) {
            wipe(digits);
            screen("Chon 0 hoac 1", "0 Tat 1 Bat");
            return;
        }
        auto next = copy_state();
        flag(next.get(), "paired", number);
        bool ok = mutation(next, "PAIRING_CHANGED");
        if (ok)
            pair_window = number ? tick() + 120 * second : 0;
        menu_result(ok ? "" : "LOCAL_DATA_ERROR");
        return;
    }
    case Page::resolve: {
        auto alerts = get(state.get(), "alerts");
        auto a = cJSON_GetArrayItem(alerts, number - 1);
        if (!cJSON_IsString(a)) {
            menu_result("ALERT_UNAVAILABLE");
            return;
        }
        put(args.get(), "alert", a->valuestring);
        menu_result(edit("RESOLVE", args.get()));
        return;
    }
    default:
        break;
    }
}
std::pair<std::string, std::string> prompt() {
    switch (page) {
    case Page::physical:
        return {"Khoi tao khoa?", "# Xac nhan * Huy"};
    case Page::setup_admin:
    case Page::admin:
    case Page::current_admin:
        return {"PIN quan tri", std::string(digits.size(), '*') + " #OK"};
    case Page::setup_unlock:
    case Page::unlock:
        return {"PIN mo cua", std::string(digits.size(), '*') + " #OK"};
    case Page::repeat_admin:
    case Page::repeat_unlock:
    case Page::repeat_pin:
        return {"Nhap lai PIN", std::string(digits.size(), '*') + " #OK"};
    case Page::new_pin:
        return {"PIN moi", std::string(digits.size(), '*') + " #OK"};
    case Page::menu: {
        const char *lines[][2] = {{"1 User 2 Them VT", "3 Xoa VT 4 User"},
                                  {"5 Mode 6 Dual", "7 Cau hinh 8 PIN"},
                                  {"9 Ghep  A Bao", "D Xem DS  *Ra"}};
        int n = int((tick() - touched) / (2 * second)) % 3;
        return {lines[n][0], lines[n][1]};
    }
    case Page::list: {
        auto people = get(state.get(), "people");
        auto prints = get(state.get(), "fingerprints");
        int count = cJSON_GetArraySize(people) + cJSON_GetArraySize(prints);
        if (!count)
            return {"Danh sach trong", "* Thoat"};
        int i = page_index % count;
        if (i < cJSON_GetArraySize(people)) {
            auto u = cJSON_GetArrayItem(people, i);
            return {str(u, "code") + (cJSON_IsTrue(get(u, "active")) ? " Active" : " Disabled"),
                    "# Tiep  * Thoat"};
        }
        auto f = cJSON_GetArrayItem(prints, i - cJSON_GetArraySize(people));
        auto u = find(people, "id", str(f, "userId"));
        return {"VT " + std::to_string(num(f, "slot")) + " " + str(u, "code"), "# Tiep  * Thoat"};
    }
    case Page::select_user:
    case Page::select_enroll:
        return {"Nhap so sau U", digits + " #OK"};
    case Page::select_delete:
        return {"Xoa van tay ID", digits + " #OK"};
    case Page::enroll_slot:
        return {"Them van tay ID", digits.empty() ? "1.." + std::to_string(fingerprint_capacity() ? fingerprint_capacity() - 1 : 0) + " #OK" : digits + " #OK"};
    case Page::confirm_delete:
        return {"Xoa ID " + std::to_string(selected_slot) + "?", "# Xac nhan * Huy"};
    case Page::user_status:
        return {"0 Tat  1 Bat", digits.empty() ? "Chon roi #Luu" : digits == "1" ? "Bat user? #Luu"
                    : digits == "0" ? "Tat user? #Luu" : "Chi 0/1 roi #"};
    case Page::mode:
        return {str(state.get(), "mode"), digits.empty() ? "0 Nor 1 Ele 2 LD" : digits == "0" ? "NORMAL? #Luu"
                    : digits == "1" ? "ELEVATED? #Luu" : digits == "2" ? "LOCKDOWN? #Luu" : "Chi 0/1/2 roi #"};
    case Page::dual:
        return {cJSON_IsTrue(get(state.get(), "dual")) ? "Dual ON" : "Dual OFF",
                digits.empty() ? "0 Tat 1 Bat #Luu" : digits == "1" ? "Bat Dual? #Luu"
                    : digits == "0" ? "Tat Dual? #Luu" : "Chi 0/1 roi #"};
    case Page::config:
        return {"1 Bao 2 Sai 3Cho", digits.empty() ? "4Khoa 5Dual #OK" : "Muc " + digits + " #Chon"};
    case Page::config_value:
        return {hints[setting], digits.empty() ? "Hien " + std::to_string(num(get(state.get(), "operating"),
                                                                              fields[setting], 0) /
                                                                          (setting == 0 ? 60 : 1))
                                               : digits + " #OK"};
    case Page::pin_kind:
        return {"1 Mo cua 2 Admin", digits.empty() ? "Chon roi #" : digits == "1" ? "PIN mo cua? #"
                    : digits == "2" ? "PIN Admin? #" : "Chi 1/2 roi #"};
    case Page::pair:
        return {paired ? "Web dang bat" : "Web dang tat",
                digits.empty() ? "1 Bat 0 Tat #Luu" : digits == "1" ? "Bat web? #Luu"
                    : digits == "0" ? "Tat web? #Luu" : "Chi 0/1 roi #"};
    case Page::resolve: {
        auto alerts = get(state.get(), "alerts");
        int n = cJSON_GetArraySize(alerts);
        if (!n)
            return {"Khong co canh bao", "* Thoat"};
        int i = int((tick() - touched) / (2 * second)) % n;
        return {cJSON_GetArrayItem(alerts, i)->valuestring, std::to_string(i + 1) + " Xac nhan #"};
    }
    default:
        // Loss accounting remains in the journal/report; the idle LCD is door health only.
        return {"", ""};
    }
}
void work(void *) {
    for (;;) {
        {
            std::lock_guard lock(mutex);
            const auto now = tick();
            if (page != Page::idle && now - touched >= 30 * second)
                close_menu();
            char key;
            while (xQueueReceive(keys, &key, 0) == pdTRUE)
                keypress(key);
            Scan scan{};
            if (next_scan(scan) && now - scan.captured_at < second)
                access(scan.slot, "", "FINGERPRINT");
            Completion done{};
            while (next_completion(done)) {
                auto grant =
                    std::find_if(grants.begin(), grants.end(), [&](const Grant &g) { return g.id == done.id; });
                if (grant == grants.end())
                    continue;
                const bool remote = !grant->command.empty();
                auto details = parse(grant->details);
                auto id = record("ACCESS", grant->method.c_str(), done.executed ? "GRANTED" : "ERROR",
                                 done.executed ? (remote ? "REMOTE_UNLOCK_BY_ADMIN" : "ACCESS_GRANTED")
                                               : "DEVICE_ERROR",
                                 grant->user, grant->slot, grant->command, details.get());
                Serial.printf("ACCESS_DIAG method=%s slot=%d result=%s reason=%s\n",
                              grant->method.c_str(), grant->slot, done.executed ? "GRANTED" : "ERROR",
                              done.executed ? (remote ? "REMOTE_UNLOCK_BY_ADMIN" : "ACCESS_GRANTED")
                                            : "DEVICE_ERROR");
                if (remote) {
                    auto next = copy_state();
                    receipt(next.get(), grant->command, done.executed ? "EXECUTED" : "FAILED",
                            done.executed ? "" : "DEVICE_ERROR");
                    save(next);
                    remote_id.clear();
                    if (done.executed)
                        score(id, 1);
                }
                grants.erase(grant);
            }
            for (auto it = grants.begin(); it != grants.end();) {
                if (now < it->deadline + second) {
                    ++it;
                    continue;
                }
                record("ACCESS", it->method.c_str(), "ERROR", "DEVICE_TIMEOUT", it->user, it->slot,
                       it->command);
                if (!it->command.empty()) {
                    remote_id.clear();
                    auto next = copy_state();
                    receipt(next.get(), it->command, "FAILED", "DEVICE_TIMEOUT");
                    save(next);
                }
                it = grants.erase(it);
            }
            if (!first_user.empty() && now >= dual_until) {
                record("ACCESS", "FINGERPRINT", "DENIED", "DUAL_APPROVAL_TIMEOUT", first_user);
                first_user.clear();
                screen("Het gio dual");
            }
            if (held != alert_active) {
                alert_active = held;
                alert("DOOR_LEFT_OPEN", alert_active);
                if (alert_active && logbook) {
                    auto rows = get(logbook.get(), "rows");
                    auto row = cJSON_GetArrayItem(rows, cJSON_GetArraySize(rows) - 1);
                    score(str(row, "id"), 3);
                }
            }
            while (exit_count != exits.load()) {
                ++exit_count;
                record("ACCESS", "EXIT", "GRANTED", "ACCESS_GRANTED");
            }
            for (int i = 0; i < 3; i++)
                if (cooldowns[i] && now >= cooldowns[i])
                    attempt(i, true);
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}
} // namespace

bool start_edge() {
    const bool kdf_ok = pin_kdf_selftest();
    Serial.printf("PIN_KDF_SELFTEST ok=%d\n", kdf_ok);
    if (!kdf_ok)
        return false;
    if (nvs_flash_init_partition("iotdata") != ESP_OK ||
        nvs_open_from_partition("iotdata", "edge14", NVS_READWRITE, &core) != ESP_OK)
        return false;
    state = load_blob(
        core, "state",
        R"({"revision":0,"people":[],"fingerprints":[],"pins":{},"mode":"NORMAL","dual":false,"receipts":[],"alerts":[],"paired":false,"remaining":{},"failures":{}})");
    if (!state || num(state.get(), "revision") < 0 || !cJSON_IsArray(get(state.get(), "people")) ||
        !cJSON_IsArray(get(state.get(), "fingerprints")) || !cJSON_IsObject(get(state.get(), "pins")) ||
        !cJSON_IsArray(get(state.get(), "receipts")) || !cJSON_IsArray(get(state.get(), "alerts")) ||
        !cJSON_IsBool(get(state.get(), "dual")))
        return false;
    if (!rev() && !get(state.get(), "operating"))
        set(state.get(), "operating", parse(defaults).release());
    auto op = get(state.get(), "operating");
    if (!operating_valid(op))
        return false;
    auto mode = str(state.get(), "mode");
    if (mode != "NORMAL" && mode != "ELEVATED" && mode != "LOCKDOWN")
        return false;
    if (nvs_open("edge14log", NVS_READWRITE, &logs) == ESP_OK)
        logbook = load_blob(logs, "journal", R"({"seq":0,"loss":0,"rows":[]})");
    for (int i = 0; i < 3; i++) {
        int n = num(get(state.get(), "remaining"), methods[i], 0);
        if (n)
            cooldowns[i] = tick() + n * second;
    }
    std::vector<std::string> users;
    std::vector<int> slots;
    auto people = get(state.get(), "people");
    for (auto person = people->child; person; person = person->next) {
        auto id = str(person, "id");
        if (!valid_wire_uuid(id) || !cJSON_IsBool(get(person, "active")) ||
            std::find(users.begin(), users.end(), id) != users.end())
            fingerprint_data_ok = false;
        users.push_back(id);
    }
    auto mappings = get(state.get(), "fingerprints");
    for (auto mapping = mappings->child; mapping; mapping = mapping->next) {
        int slot = num(mapping, "slot", 0);
        if (slot <= 0 || slot > 65535 || std::find(slots.begin(), slots.end(), slot) != slots.end() ||
            std::find(users.begin(), users.end(), str(mapping, "userId")) == users.end())
            fingerprint_data_ok = false;
        slots.push_back(slot);
    }
    auto next = copy_state();
    auto receipts = get(next.get(), "receipts");
    for (auto r = receipts->child; r; r = r->next)
        if (str(r, "status") == "ACCEPTED") {
            put(r, "status", "FAILED");
            put(r, "reason", "COMMAND_INTERRUPTED");
        }
    if (!save(next))
        return false;
    keys = xQueueCreate(32, sizeof(char));
    return keys && xTaskCreate(work, "local-lock", 12288, nullptr, 1, nullptr) == pdPASS;
}
void edge_key(char key) {
    if (pin_busy) {
        if (key == '*')
            ++pin_cancel;
        else if (!menu_auth_pending)
            return;
    }
    if (keys)
        xQueueSend(keys, &key, 0);
}
bool edge_screen(char (&a)[17], char (&b)[17]) {
    std::unique_lock lock(mutex, std::try_to_lock);
    if (!lock.owns_lock()) {
        if (pin_busy) {
            snprintf(a, sizeof(a), "Kiem tra PIN...");
            snprintf(b, sizeof(b), "* Huy");
            return true;
        }
        return false;
    }
    auto lines = tick() < display_until ? std::make_pair(display1, display2) : prompt();
    if (lines.first.empty())
        return false;
    snprintf(a, sizeof(a), "%.16s", lines.first.c_str());
    snprintf(b, sizeof(b), "%.16s", lines.second.c_str());
    return true;
}
void edge_held_open(bool open) { held = open; }
void edge_exit() { ++exits; }
void edge_setup_button() { setup_until = tick() + 120 * second; }
bool edge_pairing_enabled() { return paired; }
bool edge_provision_allowed() { return paired && tick() < pair_window; }
void edge_network(bool connected, int64_t utc, int64_t uncertainty) {
    link_up = connected;
    if (connected && utc && uncertainty < second) {
        std::lock_guard lock(mutex);
        clock_utc = utc;
        clock_tick = tick();
    }
}
unsigned edge_changes() { return changes.load(); }
std::string edge_report(std::string_view base) {
    std::lock_guard lock(mutex);
    auto h = parse(base);
    if (!h || !state)
        return "";
    auto pub = object();
    for (auto k : {"revision", "mode", "dual", "operating", "people", "fingerprints", "receipts", "alerts"})
        set(pub.get(), k, cJSON_Duplicate(get(state.get(), k), true));
    if (!first_user.empty() && tick() < dual_until) {
        auto approval = object();
        put(approval.get(), "user", first_user);
        put(approval.get(), "seconds", int((dual_until - tick() + second - 1) / second));
        set(pub.get(), "approval", approval.release());
    }
    auto rows = get(logbook.get(), "rows");
    put(pub.get(), "loss", num(logbook.get(), "loss", 1));
    put(pub.get(), "queued", cJSON_GetArraySize(rows));
    put(pub.get(), "cooldown", std::max(wait_seconds(0), wait_seconds(1)));
    set(h.get(), "edge", pub.release());
    auto batch = cJSON_AddArrayToObject(h.get(), "journal");
    for (auto r = rows ? rows->child : nullptr; r && cJSON_GetArraySize(batch) < 8; r = r->next) {
        cJSON_AddItemToArray(batch, cJSON_Duplicate(r, true));
        if (!canonical_unsigned(dump(h.get()))) {
            cJSON_DeleteItemFromArray(batch, cJSON_GetArraySize(batch) - 1);
            break;
        }
    }
    return dump(h.get());
}
void edge_downlink(std::string_view json, std::string_view suffix, const SessionView &view) {
    std::lock_guard lock(mutex);
    pin_cancelled = false;
    if (!paired || !state)
        return;
    auto msg = parse(json);
    if (!msg)
        return;
    if (suffix == "events/ack") {
        auto ids = get(msg.get(), "event_ids");
        if (!logbook || !cJSON_IsArray(ids) || !ids->child)
            return;
        auto copy = own(cJSON_Duplicate(logbook.get(), true));
        auto rows = get(copy.get(), "rows");
        bool changed = false;
        for (auto id = ids->child; id; id = id->next)
            if (cJSON_IsString(id)) {
                if (auto r = find(rows, "id", id->valuestring)) {
                    cJSON_Delete(cJSON_DetachItemViaPointer(rows, r));
                    changed = true;
                }
            }
        if (changed && write_blob(logs, "journal", copy.get())) {
            logbook = std::move(copy);
            ++changes;
        }
        return;
    }
    if (suffix != "command" || str(msg.get(), "kind") != "EDGE")
        return;
    auto id = str(msg.get(), "command_id");
    auto expiry = parse_wire_utc(str(msg.get(), "expires_at"));
    const auto estimated = view.time.utc_us + view.time.uncertainty_us;
    if (!valid_wire_uuid(id) || !expiry || *expiry <= estimated || *expiry - estimated > 5 * second)
        return;
    const auto deadline = tick() + *expiry - estimated;
    if (find(get(state.get(), "receipts"), "id", id)) {
        ++changes;
        return;
    }
    static std::vector<std::pair<std::string, int64_t>> recent;
    recent.erase(std::remove_if(recent.begin(), recent.end(), [](const auto &r) { return r.second <= tick(); }),
                 recent.end());
    for (const auto &r : recent)
        if (r.first == id)
            return;
    if (recent.size() >= 16)
        return;
    recent.emplace_back(id, deadline);
    auto action = str(msg.get(), "action");
    std::string error;
    // Persist the ID before any hardware side effect. Interrupted operations are reconciled on boot.
    auto next = copy_state();
    receipt(next.get(), id, "ACCEPTED");
    if (!save(next))
        return;
    if (num(msg.get(), "expected_revision") != rev() || !rev())
        error = "REVISION_CONFLICT";
    else if (job.slot || !remote_id.empty())
        error = "DEVICE_BUSY";
    else if (action == "REMOTE_UNLOCK") {
        access(0, "", "REMOTE", id, deadline);
        return;
    } else {
        worker_due = 0;
        if (action == "ENROLL" || action == "DELETE_PRINT") {
            auto end = parse_wire_utc(str(msg.get(), "complete_by"));
            if (!end || *end <= *expiry || *end - estimated > 120 * second)
                error = "COMMAND_EXPIRED";
            else
                worker_due = tick() + *end - estimated;
        }
        if (error.empty())
            error = edit(action, get(msg.get(), "args"), id, deadline);
        worker_due = 0;
    }
    if (!error.empty()) {
        auto failed = copy_state();
        receipt(failed.get(), id, "FAILED", error);
        save(failed);
    }
}
bool edge_slot_available(int slot) {
    std::lock_guard lock(mutex);
    return !binding(state.get(), slot);
}
bool authorize_intent(const Intent &i) {
    return i.epoch == epoch && tick() < i.deadline &&
           (i.offline || (link_up && paired && edge_transport_live()));
}
Scan capture_scan(int slot) { return {slot, tick(), 0, 0}; }
bool enrollment_live(const EnrollmentJob &j) {
    return job_deadline.load() == j.deadline && tick() < j.deadline;
}
bool prepare_enrollment_write(const EnrollmentJob &j) {
    std::lock_guard lock(mutex);
    if (!job.remove && binding(state.get(), j.slot))
        return false;
    return enrollment_live(j) && job.revision == rev() && (job.slot == -1 || j.slot == job.slot) &&
           j.deadline - tick() > 1300000;
}
bool complete_enrollment(const EnrollmentJob &j, EnrollmentStage stage, std::string_view why) {
    std::lock_guard lock(mutex);
    if (job_deadline != j.deadline)
        return false;
    bool ok = stage == EnrollmentStage::stored && tick() < j.deadline && job.revision == rev();
    auto next = copy_state();
    if (ok && job.create_user) {
        auto people = get(next.get(), "people");
        if (cJSON_GetArraySize(people) >= 16)
            ok = false;
        else {
            auto user = object();
            put(user.get(), "id", job.user);
            put(user.get(), "code", "U" + std::to_string(rev() + 1));
            put(user.get(), "name", "");
            flag(user.get(), "active", true);
            cJSON_AddItemToArray(people, user.release());
        }
    }
    if (ok && !job.remove) {
        auto arr = get(next.get(), "fingerprints");
        if (binding(next.get(), j.slot) || cJSON_GetArraySize(arr) >= 24)
            ok = false;
        else {
            auto f = cJSON_CreateObject();
            put(f, "slot", j.slot);
            put(f, "userId", job.user);
            cJSON_AddItemToArray(arr, f);
        }
    }
    if (ok)
        ok = mutation(next, job.remove ? "DELETE_PRINT" : "ENROLL", job.command, job.user, j.slot);
    if (ok && job.create_user) {
        record("AUDIT", "LOCAL_ADMIN", "APPLIED", "USER_CREATED", job.user);
        screen("Da luu U" + std::to_string(rev()), "Van tay ID " + std::to_string(j.slot), 8);
    }
    if (!ok) {
        auto fail = copy_state();
        receipt(fail.get(), job.command, "FAILED", why.empty() ? "ENROLL_FAILED" : std::string(why));
        save(fail);
        auto details = object();
        put(details.get(), "reason", why.empty() ? "ENROLL_FAILED" : std::string(why));
        record("AUDIT", job.command.empty() ? "LOCAL_ADMIN" : "WEB_ADMIN", "ERROR",
               job.remove ? "DELETE_PRINT_FAILED" : "ENROLL_FAILED", job.user, j.slot, job.command, details.get());
        const char *hint = why == "SLOT_OCCUPIED" ? "ID da co van tay"
                           : why == "DUPLICATE_FINGERPRINT" ? "Ngon da dang ky"
                           : why == "SENSOR_UNAVAILABLE" || why == "SLOT_UNVERIFIED" ? "Kiem tra AS608"
                           : why == "ENROLLMENT_TIMEOUT" ? "Het gio, thu lai"
                           : why == "FINGERPRINT_CANCELLED" ? "Da huy"
                           : "Thu lai tai khoa";
        screen(job.remove ? "Xoa that bai" : "Dang ky that bai", hint, 8);
    }
    Serial.printf("ENROLL_END slot=%d ok=%d reason=%s\n", j.slot, ok, why.empty() ? (ok ? "STORED" : "ENROLL_FAILED") : std::string(why).c_str());
    job = {};
    job_deadline = 0;
    return ok;
}
} // namespace tcp_lock::integrated
