#pragma once

#include "iot_clock.h"
#include <functional>
#include <vector>

namespace tcp_lock::integrated {

struct Verdict {
    std::string result;
    std::string reason;
    std::string user;
    std::int64_t expires_us = 0;
};

struct Command {
    std::string id;
    bool enroll = false;
    int slot = 0;
    std::int64_t expires_us = 0;
    std::string user{};
    std::int64_t complete_by = 0;
};

bool credible(const ClockEstimate&);
std::string access_request(const SessionView&, std::string_view id, int slot);
std::string command_ack(const SessionView&, std::string_view id, std::string_view status,
                        std::string_view reason = {});
std::string policy_ack(const SessionView&, int version, bool applied);
std::optional<Command> command_from(const SessionView&, std::string_view json);
std::string_view enrollment_block_reason(const Command&, unsigned capacity);

class PendingAccess {
public:
    bool start(const SessionView&, std::string id, int slot, std::int64_t now);
    std::optional<Verdict> response(const SessionView&, std::string_view json, std::int64_t now);
    bool busy(std::int64_t now) const;
    void clear();
    bool expires(std::int64_t now);
private:
    std::string session_, id_;
    std::int64_t until_ = 0;
};

struct Window {
    unsigned days = 0;
    std::int64_t start = 0, end = 0;
};

struct Entry {
    int slot = 0;
    std::string user;
    bool active = false;
    std::optional<bool> allow;
    std::vector<Window> windows;
    std::vector<Window> temporary;
};

struct Policy {
    int version = 0;
    std::string session, mode;
    bool offline_allowed = false, dual = false;
    std::int64_t issued = 0, expires = 0, cooldown = 0;
    std::vector<Entry> entries;
    bool remote_allowed(const SessionView&) const;
    Verdict evaluate(int slot, const ClockEstimate&) const;
};

std::optional<Policy> decode_policy(std::string_view json, std::string_view device, std::string_view key);
bool policy_current(const Policy&, const ClockEstimate&);

struct Record {
    std::string id;
    std::string user;
    std::string reason;
    std::int64_t occurred = 0;
    int version = 0, slot = 0;
    bool granted = false;
};

// NVS commits the whole bounded journal under one key. Its caller holds a single owner task.
using Write = std::function<bool(std::string_view)>;

enum class EnrollmentStage { capturing, writing, stored, unchanged, occupied, unknown };

struct EnrollmentRecord {
    std::string device, session, id, user;
    int slot;
    std::int64_t accepted_at, complete_by;
    EnrollmentStage stage = EnrollmentStage::capturing;
    std::int64_t stored_at = 0;
    std::string reason{};
};

class EnrollmentLedger {
public:
    bool restore(std::string_view json, std::string_view device);
    bool start(const SessionView&, const Command&, const Write&);
    bool writing(const Write&);
    bool finish(EnrollmentStage, std::int64_t stored_at, std::string_view reason, const Write&);
    bool recover(const Write&);
    std::string report(const SessionView&) const;
    bool acknowledge(const SessionView&, std::string_view json, const Write&);
    bool available() const { return usable_ && !record_; }
    const std::optional<EnrollmentRecord>& record() const { return record_; }
private:
    bool save(EnrollmentRecord, const Write&);
    std::optional<EnrollmentRecord> record_;
    bool usable_ = false;
};
class Receipts {
public:
    bool restore(std::string_view);
    bool seen(std::string_view id) const;
    bool reserve(const Command&, const ClockEstimate&, const Write&);
private:
    std::vector<std::pair<std::string, std::int64_t>> saved_;
    bool usable_ = true;
};

class Journal {
public:
    static constexpr std::size_t limit = 24;
    bool restore(std::string_view);
    bool append(Record, const Write&);
    std::string batch(const SessionView&);
    bool acknowledge(const SessionView&, std::string_view, const Write&);
    void session_changed();
    std::size_t size() const { return rows_.size(); }
private:
    bool save(std::vector<Record>, const Write&);
    std::vector<Record> rows_;
    std::vector<std::string> offered_;
    std::string offered_session_;
    bool usable_ = true;
};

class OfflineClock {
public:
    void observe(const SessionView&, std::int64_t now);
    std::optional<ClockEstimate> estimate(std::string_view session, std::int64_t now) const;
private:
    std::string session_;
    ClockEstimate anchor_{};
    std::int64_t at_ = -1;
};

} // namespace tcp_lock::integrated
