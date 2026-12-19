#pragma once

#include "iot_telemetry.h"
#include <atomic>
#include <cstdint>
#include <optional>
#include <string_view>

namespace tcp_lock::integrated {

enum class EnrollmentStage { capturing, writing, stored, unchanged, occupied, unknown };

inline constexpr char firmware_version[] = "tcp-lock/local-first";

struct ScreenText {
    const char *top;
    const char *bottom;
};

inline ScreenText door_home_status(bool reed_open, std::optional<ActuatorCommand> commanded,
                                   bool sensor_ok, bool pwm_ok) {
    const char *top = !commanded ? (reed_open ? "CUA:MO KH:?" : "CUA:DONG KH:?")
                     : *commanded == ActuatorCommand::unlocked
                         ? (reed_open ? "CUA:MO KH:MO" : "CUA:DONG KH:MO")
                         : (reed_open ? "CUA:MO KH:KHOA" : "CUA:DONG KH:KHOA");
    const char *bottom = pwm_ok ? (sensor_ok ? "VT:OK SERVO:OK" : "VT:LOI SERVO:OK")
                         : !commanded ? (sensor_ok ? "VT:OK SERVO:?" : "VT:LOI SERVO:?")
                                      : (sensor_ok ? "VT:OK SERVO:LOI" : "VT:LOI SERVO:LOI");
    return {top, bottom};
}

class DoorFsm {
  public:
    void open(std::uint32_t now, bool reed_open, std::uint32_t delay_ms = 5000) {
        delay_ms_ = delay_ms;
        unlocked_ = true;
        seen_open_ = reed_open;
        at_ = now;
    }
    bool should_lock(std::uint32_t now, bool reed_open, std::uint32_t transition_at) {
        if (!unlocked_)
            return false;
        if (reed_open) {
            seen_open_ = true;
            return false;
        }
        return seen_open_ ? now - transition_at >= 1500 : now - at_ >= delay_ms_;
    }
    void locked() { unlocked_ = false; }
    bool unlocked() const { return unlocked_; }
    bool opened_since_unlock() const { return seen_open_; }

  private:
    bool unlocked_ = false, seen_open_ = false;
    std::uint32_t at_ = 0, delay_ms_ = 5000;
};

enum class Notice {
    waiting,
    granted,
    denied,
    second_person,
    timeout,
    cooldown,
    unavailable,
    scan_retry,
    enroll_first,
    enroll_remove,
    enroll_second,
    enroll_retry,
    enroll_saved,
    enroll_failed,
    print_deleted,
    keypad_unavailable,
    keypad_denied,
    keypad_occupied
};

// The TV3 patterns share one active-low buzzer. Operation feedback pauses the held-open warning.
class BuzzerPattern {
  public:
    enum class Signal { key, success, error, lockout };

    void play(Signal signal, std::uint32_t now) {
        if (signal == Signal::key && pulses_)
            return;
        started_ = now;
        switch (signal) {
        case Signal::key:
            pulses_ = 1;
            on_ = 30;
            off_ = 10;
            break;
        case Signal::success:
            pulses_ = 1;
            on_ = 130;
            off_ = 50;
            break;
        case Signal::error:
            pulses_ = 3;
            on_ = 200;
            off_ = 110;
            break;
        case Signal::lockout:
            pulses_ = 3;
            on_ = 380;
            off_ = 150;
            break;
        }
    }

    bool active(std::uint32_t now, bool held_open) {
        if (held_open != held_open_) {
            held_open_ = held_open;
            alert_started_ = now;
            alert_delay_ = 0;
        }
        if (pulses_) {
            const auto period = on_ + off_;
            const auto elapsed = now - started_;
            if (elapsed < (pulses_ - 1) * period + on_)
                return elapsed % period < on_;
            pulses_ = 0;
            alert_started_ = now;
            alert_delay_ = 4000;
        }
        const auto elapsed = now - alert_started_;
        if (!held_open || elapsed < alert_delay_)
            return false;
        constexpr std::uint32_t period = 120 + 100;
        constexpr std::uint32_t burst = 6 * period + 120;
        const auto position = (elapsed - alert_delay_) % (burst + 4000);
        return position < burst && position % period < 120;
    }

  private:
    bool held_open_ = false;
    std::uint32_t started_ = 0, pulses_ = 0, on_ = 0, off_ = 0;
    std::uint32_t alert_started_ = 0, alert_delay_ = 0;
};

// A touch is rearmed only after consecutive no-finger samples span the TV3 release interval.
class FingerRelease {
  public:
    bool update(bool no_finger, std::uint32_t now) {
        if (!no_finger) {
            empty_ = false;
            return false;
        }
        if (!empty_) {
            empty_ = true;
            since_ = now;
        }
        return now - since_ >= 200;
    }

  private:
    bool empty_ = false;
    std::uint32_t since_ = 0;
};
struct Intent {
    char command_id[37]{};
    std::uint32_t epoch = 0;
    std::int64_t deadline = 0;
    bool offline = false;
    bool unlock = false;
    Notice notice = Notice::unavailable;
};
struct Completion {
    char id[37];
    std::uint32_t epoch;
    bool executed;
};
struct Scan {
    int slot;
    std::int64_t captured_at;
    std::uint32_t online, offline;
};
struct EnrollmentJob {
    int slot;
    std::uint32_t link;
    std::int64_t deadline;
    bool remove = false;
};
void configure_operating(unsigned alarm_seconds, unsigned relock_seconds);
bool start_embedded();
void embedded_loop();
bool sample_observation(Observation &);
bool next_scan(Scan &);
Scan capture_scan(int slot);
bool post_intent(const Intent &);
bool intent_has_room();
bool next_completion(Completion &);
unsigned fingerprint_capacity();
unsigned sensor_stack_min();
bool authorize_intent(const Intent &);
bool post_enrollment(const EnrollmentJob &);
bool enrollment_live(const EnrollmentJob &);
bool prepare_enrollment_write(const EnrollmentJob &);
bool complete_enrollment(const EnrollmentJob &, EnrollmentStage, std::string_view reason = {});

} // namespace tcp_lock::integrated
