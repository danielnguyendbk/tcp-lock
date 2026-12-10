#include "access.h"
#include "embedded.h"
#include "iot_wire.h"
#include <cstdlib>
#include <iostream>

using namespace tcp_lock;
using namespace tcp_lock::integrated;
const std::string sid = "01234567-89ab-4def-8123-456789abcdef";
const std::string id = "11234567-89ab-4def-8123-456789abcdef";
const std::string other = "21234567-89ab-4def-8123-456789abcdef";
const std::string auth_key = "public-integration-test-key";
const auto utc = *parse_wire_utc("2026-12-10T01:15:00Z");
const SessionView view{"ESP32-001", sid, {utc, 100}};

void check(bool valid, const char* label) {
    std::cout << (valid ? "PASS " : "FAIL ") << label << '\n';
    if (!valid) std::exit(1);
}

std::string envelope(std::string fields, std::string session = sid) {
    return "{\"connection_id\":\"" + session + "\",\"device_id\":\"ESP32-001\",\"schema_version\":1,"
           "\"timestamp\":\"" + format_wire_utc(utc) + "\"," + fields + "}";
}

std::string grant(std::string request, std::int64_t expiry, std::string session = sid) {
    return envelope("\"request_id\":\"" + request + "\",\"result\":\"GRANTED\",\"reason\":\"ACCESS_GRANTED\","
                    "\"expires_at\":\"" + format_wire_utc(expiry) + "\"", session);
}

std::string policy_json(std::string extra_entries = "") {
    return envelope("\"policy_version\":4,\"issued_at\":\"" + format_wire_utc(utc - 1'000'000) +
        "\",\"expires_at\":\"" + format_wire_utc(utc + 90'000'000) + "\",\"mode\":\"NORMAL\","
        "\"offline_allowed\":true,\"dual\":false,\"cooldown_until\":null,\"entries\":{\"7\":{"
        "\"user_id\":\"" + other + "\",\"active\":true,\"allow\":true,\"temporary\":[],"
        "\"windows\":[{\"days\":[4],\"start\":\"08:00:00\",\"end\":\"08:30:00\"}]}" + extra_entries + "}");
}

std::string sign(std::string json) {
    const auto canonical = canonical_unsigned(json);
    if (!canonical) std::abort();
    const auto hash = hmac_hex(*canonical, auth_key);
    if (!hash) std::abort();
    json.pop_back();
    return json + ",\"signature\":\"" + *hash + "\"}";
}

int main() {
    PendingAccess pending;
    check(access_request(view, id, 0).find("\"fingerprint_id\":null") != std::string::npos &&
          access_request(view, id, -1).empty(), "Scan serializes slot or unknown fingerprint");
    check(pending.start(view, id, 7, 0) && !pending.start(view, other, 8, 1), "Only one scan in flight");
    check(!pending.response(view, grant(id, utc + 1'000'000, other), 1) &&
          !pending.response(view, grant(other, utc + 1'000'000), 1), "Wrong session and request rejected");
    check(!pending.response(view, grant(id, utc + 100), 2), "Expiry includes upper clock uncertainty");
    check(pending.response(view, grant(id, utc + 1'000'000), 3)->result == "GRANTED" &&
          !pending.response(view, grant(id, utc + 1'000'000), 4), "Matching grant consumed once");
    check(pending.start(view, other, 8, 5) &&
          pending.response(view, envelope("\"request_id\":\"" + other +
             "\",\"result\":\"PENDING\",\"reason\":\"SECOND_APPROVER_REQUIRED\""), 6)->result == "PENDING" &&
          !pending.response(view, grant(other, utc + 1000), 7), "Dual pending cannot later open; second scan required");
    check(pending.start(view, id, 7, 0) && pending.expires(2'000'000) &&
          !pending.response(view, grant(id, utc + 1'000'000), 2'000'001), "Timeout consumes request without offline fallback");
    auto untrusted = view;
    untrusted.time.uncertainty_us = 2'000'000;
    check(!pending.start(untrusted, id, 7, 0), "Untrusted clock blocks request");

    const std::string remote_fields = "\"command_id\":\"" + id + "\",\"kind\":\"REMOTE_UNLOCK\",\"expires_at\":\"";
    const auto cmd = command_from(view, envelope(remote_fields + format_wire_utc(utc + 2'000'000) + "\""));
    check(cmd && !cmd->enroll && !command_from(view, envelope(remote_fields + format_wire_utc(utc - 1) + "\"")) &&
          !command_from(view, envelope(remote_fields + format_wire_utc(utc + 2'000'000) + "\"", other)),
          "Command expiry and session validated");
    const Command enrollment{other, true, 150, utc + 1'000'000, id, utc + 56'000'000};
    check(enrollment_block_reason(enrollment, 0) == "SENSOR_UNAVAILABLE" &&
          enrollment_block_reason(enrollment, 100) == "INVALID_SLOT" &&
          enrollment_block_reason(enrollment, 150) == "INVALID_SLOT" &&
          enrollment_block_reason(enrollment, 200).empty(), "Enrollment checks sensor capacity with zero-based slots");
    check(!command_from(view, envelope("\"command_id\":\"" + id + "\",\"kind\":\"ENROLL\",\"fingerprint_id\":4,"
          "\"expires_at\":\"" + format_wire_utc(utc) + "\"")), "Expired enrollment never enters hardware queue");
    const std::string enrollment_fields = "\"command_id\":\"" + id +
        "\",\"kind\":\"ENROLL\",\"fingerprint_id\":4,\"user_id\":\"" + other +
        "\",\"expires_at\":\"" + format_wire_utc(utc + 2'000'000) + "\",\"complete_by\":\"";
    const auto enrollment_message = [&](auto finish) { return envelope(enrollment_fields + format_wire_utc(finish) + "\""); };
    check(command_from(view, enrollment_message(utc + 57'000'000))->complete_by == utc + 57'000'000,
          "Enrollment takes the separate completion deadline from backend");
    check(!command_from(view, enrollment_message(utc + 6'000'000)) &&
          !command_from(view, enrollment_message(utc + 118'000'000)), "Enrollment rejects deadline outside contract");
    check(!command_from(view, envelope(remote_fields + format_wire_utc(utc + 10'000'000) + "\"")),
          "Remote command still expires within five seconds");

    EnrollmentLedger enrollment_ledger;
    std::string persisted_enrollment;
    const auto commit_enroll = [&](auto json) { persisted_enrollment = json; return true; };
    const auto failed_write = [](auto) { return false; };
    check(enrollment_ledger.restore({}, view.device) && !enrollment_ledger.start(view, enrollment, failed_write),
          "Enrollment refuses capture when first persistence fails");
    check(enrollment_ledger.start(view, enrollment, commit_enroll) &&
          !enrollment_ledger.start(view, enrollment, commit_enroll),
          "Enrollment cannot run multiple transactions");
    check(enrollment_ledger.report(view).empty() &&
          !enrollment_ledger.finish(EnrollmentStage::stored, utc, "", commit_enroll),
          "No EXECUTED message before a durable write intent");
    EnrollmentLedger interrupted_capture;
    check(interrupted_capture.restore(persisted_enrollment, view.device) && interrupted_capture.recover(commit_enroll) &&
          interrupted_capture.report(view).find("UNCHANGED") != std::string::npos,
          "Reboot during sample capture reports untouched slot");
    check(!enrollment_ledger.writing(failed_write) && enrollment_ledger.writing(commit_enroll),
          "Write intent must commit before sending Store to sensor");
    EnrollmentLedger interrupted_write;
    check(interrupted_write.restore(persisted_enrollment, view.device) && interrupted_write.recover(commit_enroll) &&
          interrupted_write.report(view).find("UNKNOWN") != std::string::npos,
          "Reboot after write intent quarantines the slot without guessing");
    check(!enrollment_ledger.finish(EnrollmentStage::stored, enrollment.complete_by, "", commit_enroll) &&
          enrollment_ledger.finish(EnrollmentStage::stored, utc + 7'000'000, "", commit_enroll),
          "Store proof can complete after initial TTL, provided completion deadline holds");
    EnrollmentLedger completed;
    check(!completed.restore(persisted_enrollment, "ESP32-002") && completed.restore(persisted_enrollment, view.device),
          "Persisted enrollment belongs to one device");
    const SessionView reconnected{"ESP32-001", id, {utc + 8'000'000, 100}};
    const auto result = completed.report(reconnected);
    check(result.find("EXECUTED") != std::string::npos && result.find(sid) != std::string::npos &&
          result.find(id) != std::string::npos, "Recovered EXECUTED uses current envelope and original linkage");
    const auto confirm = [&](std::string_view session, std::string_view original) {
        return "{\"device_id\":\"ESP32-001\",\"schema_version\":1,\"connection_id\":\"" +
            std::string(session) + "\",\"timestamp\":\"" + format_wire_utc(reconnected.time.utc_us) +
            "\",\"command_id\":\"" + other + "\",\"original_connection_id\":\"" + std::string(original) + "\"}";
    };
    check(!completed.acknowledge(reconnected, confirm(sid, sid), commit_enroll) &&
          !completed.acknowledge(reconnected, confirm(id, id), commit_enroll) &&
          !completed.acknowledge(reconnected, confirm(id, sid), failed_write),
          "Wrong ACK session or persistence failure leaves enrollment proof available to resend");
    check(completed.acknowledge(reconnected, confirm(id, sid), commit_enroll) && completed.available() &&
          persisted_enrollment == "{}", "Backend ACK clears proof only after durable commit");

    Receipts receipts;
    std::string stored_receipts;
    const auto write_receipts = [&](auto data) { stored_receipts = data; return true; };
    check(receipts.reserve(*cmd, view.time, write_receipts) && !receipts.reserve(*cmd, view.time, write_receipts),
          "Persist command receipt before dispatch and reject duplicate");
    Receipts reboot_receipts;
    check(reboot_receipts.restore(stored_receipts) &&
          !reboot_receipts.reserve(*cmd, view.time, write_receipts), "Remote replay blocked after reopen");
    Receipts failing_receipts;
    check(!failing_receipts.reserve(*cmd, view.time, [](auto) { return false; }) &&
          !failing_receipts.reserve(*cmd, view.time, write_receipts), "Receipt storage failure fails closed");

    const auto signed_policy = sign(policy_json());
    auto policy = decode_policy(signed_policy, view.device, auth_key);
    check(policy && !decode_policy(signed_policy, "ESP32-002", auth_key) &&
          !decode_policy(signed_policy, view.device, "wrong"), "Policy signature and device binding");
    check(policy->remote_allowed(view) && policy->evaluate(7, view.time).result == "GRANTED",
          "Weekly allow in Asia/Ho_Chi_Minh");
    check(policy->evaluate(0, view.time).reason == "UNKNOWN_FINGERPRINT" &&
          policy->evaluate(7, {policy->expires, 0}).reason == "OFFLINE_POLICY_EXPIRED", "Unknown and expired cache denied");
    policy->entries[0].windows[0].end = 8 * 3600'000'000LL + 15 * 60'000'000LL;
    check(policy->evaluate(7, view.time).reason == "OUTSIDE_SCHEDULE", "Weekly end boundary is exclusive");
    policy->entries[0].allow.reset();
    policy->entries[0].temporary = {{0, utc - 1000, utc + 100}};
    check(policy->evaluate(7, view.time).result == "GRANTED", "Temporary end boundary includes uncertainty endpoint");
    policy->entries[0].allow = false;
    check(policy->evaluate(7, view.time).reason == "NO_PERMISSION", "Explicit deny beats temporary permission");
    policy->entries[0].active = false;
    check(policy->evaluate(7, view.time).reason == "USER_DISABLED", "Disabled user denied");
    for (const auto* mode : {"ELEVATED", "LOCKDOWN"}) {
        policy->mode = mode;
        check(!policy->remote_allowed(view) && policy->evaluate(7, view.time).reason == "OFFLINE_POLICY_BLOCKED", mode);
    }
    policy->mode = "NORMAL"; policy->dual = true;
    check(!policy->remote_allowed(view) && policy->evaluate(7, view.time).reason == "OFFLINE_POLICY_BLOCKED",
          "Offline and remote cannot bypass dual");
    policy->dual = false; policy->cooldown = utc + 100;
    check(!policy->remote_allowed(view) && policy->evaluate(7, view.time).reason == "DEVICE_LOCKOUT", "Cooldown denies");

    OfflineClock clock;
    check(!clock.estimate(sid, 0), "Reboot starts without trusted UTC");
    clock.observe(view, 0);
    check(clock.estimate(sid, 10'000).has_value() && !clock.estimate(other, 10'000) &&
          !clock.estimate(sid, 120'000'000), "Offline clock is session-bound and expires");

    Journal journal;
    std::string persisted;
    const auto write = [&](auto data) { persisted = data; return true; };
    const Record record{id, other, "ACCESS_GRANTED", utc - 1000, 4, 7, true};
    Journal failing;
    check(!failing.append(record, [](auto) { return false; }) && failing.size() == 0 &&
          !failing.append(record, write), "Failure before commit retains no grant and disables writes");
    check(journal.append(record, write) && !journal.append(record, write), "Persist grant and reject duplicate event");
    Journal reboot;
    check(reboot.restore(persisted) && reboot.size() == 1, "Persistent journal recovery after restart");
    check(!reboot.acknowledge(view, envelope("\"event_ids\":[\"" + id + "\"]"), write) &&
          reboot.size() == 1, "Unsent ACK never deletes a record");
    const auto batch = reboot.batch(view);
    check(batch.find(id) != batch.npos && reboot.size() == 1, "Sync retains entries until application ACK");
    check(!reboot.acknowledge(view, envelope("\"event_ids\":[\"" + other + "\"]"), write) &&
          !reboot.acknowledge(view, envelope("\"event_ids\":[\"" + id + "\"]", other), write),
          "Wrong ID or session cannot acknowledge events");
    const auto ack = envelope("\"event_ids\":[\"" + id + "\"]");
    check(reboot.acknowledge(view, ack, write) && reboot.size() == 0 &&
          reboot.acknowledge(view, ack, write), "Application ACK is idempotent");
    check(!reboot.restore("{\"v\":1,\"rows\":[null]}") &&
          !reboot.append(record, write), "Corrupt journal fails closed");
    Journal full;
    for (std::size_t i = 0; i < Journal::limit; ++i) {
        auto item = record;
        char suffix[4];
        snprintf(suffix, sizeof(suffix), "%03zx", i);
        item.id.replace(item.id.size() - 3, 3, suffix);
        if (!full.append(std::move(item), write)) return 1;
    }
    check(full.size() == Journal::limit && !full.append(record, write) && full.batch(view).size() < 4096,
          "Bounded queue denies new grants and batch fits transport");

    DoorFsm door;
    door.open(0, false);
    check(!door.should_lock(4999, false, 0) && door.should_lock(5000, false, 0), "TV3 five-second relock");
    door.open(0, false);
    check(!door.should_lock(6000, true, 1000) && !door.should_lock(7999, false, 6500) &&
          door.should_lock(8000, false, 6500), "No lock while open and 1.5 s after closure");

    BuzzerPattern alert;
    check(!alert.active(99, false) && alert.active(100, true) && alert.active(219, true) &&
          !alert.active(220, true) && alert.active(320, true) && alert.active(1539, true) &&
          !alert.active(1540, true) && !alert.active(5539, true) && alert.active(5540, true) &&
          !alert.active(5541, false), "TV3 held-open warning repeats seven pulses and stops on closure");

    BuzzerPattern feedback;
    feedback.play(BuzzerPattern::Signal::error, 100);
    feedback.play(BuzzerPattern::Signal::key, 110);
    check(feedback.active(100, true) && feedback.active(299, true) && !feedback.active(300, true) &&
          feedback.active(410, true) && feedback.active(720, true) && !feedback.active(920, true) &&
          !feedback.active(4919, true) && feedback.active(4920, true),
          "TV3 error pulses take priority over keypad and pause the held-open warning");

    BuzzerPattern lockout;
    lockout.play(BuzzerPattern::Signal::lockout, UINT32_MAX - 99);
    check(lockout.active(279, false) && !lockout.active(280, false) && lockout.active(430, false) &&
          lockout.active(960, false) && !lockout.active(1340, false), "Lockout pulses work across millis rollover");

    FingerRelease release;
    check(!release.update(true, 100) && !release.update(true, 260) && !release.update(false, 270) &&
          !release.update(true, 300) && !release.update(true, 499) && release.update(true, 500),
          "A held or jittering finger cannot create a second attempt");
    FingerRelease wrap_release;
    check(!wrap_release.update(true, UINT32_MAX - 99) && !wrap_release.update(true, 99) &&
          wrap_release.update(true, 100), "Finger release handles millis rollover");
}
