#include "embedded.h"
#include "edge.h"
#include "key_events.h"

#include <Arduino.h>
#include <Adafruit_Fingerprint.h>
#include <ESP32Servo.h>
#include <Keypad.h>
#include <LiquidCrystal_I2C.h>
#include <Wire.h>
#include <driver/gpio.h>
#include <esp_timer.h>
#include <freertos/queue.h>
#include <mbedtls/platform_util.h>
#include <algorithm>
#include <memory>
#include <mutex>
#include <cstring>
#include <type_traits>

namespace tcp_lock::integrated {
namespace {
// Pinout and actuator polarity follow the Vietnamese business specification.
constexpr int servo_pin = 13, reed_pin = 4, exit_pin = 5, buzzer_pin = 23;
constexpr int servo_locked = 0, servo_unlocked = 90;
// Persisted per-door Admin settings; each open cycle snapshots its alarm deadline.
std::atomic<unsigned> configured_alarm_ms{300'000}, configured_relock_ms{5000};
std::uint32_t door_open_timeout_ms = 300'000;
std::atomic<bool> configuration_loaded{false};
byte rows[] = {27, 14, 19, 18}, columns[] = {32, 33, 25, 26};
char keys[4][4] = {{'1', '2', '3', 'A'}, {'4', '5', '6', 'B'}, {'7', '8', '9', 'C'}, {'*', '0', '#', 'D'}};
Keypad keypad(makeKeymap(keys), rows, columns, 4, 4);
Servo servo;
HardwareSerial uart(2);
Adafruit_Fingerprint finger(&uart);
std::unique_ptr<LiquidCrystal_I2C> lcd;
std::atomic<bool> fingerprint_ok{false}, pwm_ok{false};
std::atomic<unsigned> capacity{0};
enum class CaptureGate { idle, capturing, cancelled, writing };
constexpr unsigned gate_mask = 7;
std::atomic<unsigned> capture_ticket{0};

CaptureGate gate_state(unsigned ticket) { return static_cast<CaptureGate>(ticket & gate_mask); }
unsigned capture_id(unsigned ticket) { return ticket & ~gate_mask; }

bool advance_capture(unsigned ticket, CaptureGate next) {
    return capture_ticket.compare_exchange_strong(ticket, capture_id(ticket) | unsigned(next));
}
DoorFsm door;
BuzzerPattern buzzer;
QueueHandle_t observations, scans, intents, completions, enrollments, sensor_notices;
bool reed_raw, reed_open, exit_raw, exit_handled;
TaskHandle_t sensor_task_handle;
std::optional<ActuatorCommand> commanded;
std::uint32_t reed_edge, reed_transition, exit_edge, reed_open_at;

ScreenText message{}, enrollment_prompt{};
std::uint32_t message_since, message_duration;
char lcd_lines[2][17]{};
constexpr unsigned slots_per_page = 256;

void write_line(int row, const char *text) {
    char padded[17];
    snprintf(padded, sizeof(padded), "%-16.16s", text);
    if (std::strcmp(padded, lcd_lines[row]) == 0)
        return;
    lcd->setCursor(0, row);
    lcd->print(padded);
    std::memcpy(lcd_lines[row], padded, sizeof(padded));
}

void notify(ScreenText text, std::uint32_t now, std::uint32_t duration = 1800) {
    message = text;
    message_since = now;
    message_duration = duration;
}

void set_enrollment_prompt(ScreenText text) {
    enrollment_prompt = text;
    message = {};
}

ScreenText door_status() {
    return door_home_status(reed_open, commanded, fingerprint_ok.load(), pwm_ok.load());
}

void update_display(std::uint32_t now, bool held_open) {
    if (message.top && now - message_since >= message_duration)
        message = {};
    if (!lcd)
        return;
    auto text = message;
    if (!text.top)
        text = enrollment_prompt;
    char first[17]{}, second[17]{};
    if (!text.top && edge_screen(first, second))
        text = {first, second};
    if (!text.top && held_open)
        text = {"CANH BAO CUA MO!", "Hay dong cua lai"};
    if (!text.top)
        text = door_status();
    write_line(0, text.top);
    write_line(1, text.bottom);
}

void notice(Notice code, std::uint32_t now) {
    using Signal = BuzzerPattern::Signal;
    switch (code) {
    case Notice::waiting:
        notify({"Dang xac thuc", "Vui long cho"}, now, 2000);
        break;
    case Notice::granted:
        notify({"DA MO KHOA", "Moi ban vao"}, now);
        buzzer.play(Signal::success, now);
        break;
    case Notice::second_person:
        notify({"Cho van tay 2", "Can nguoi khac"}, now);
        break;
    case Notice::denied:
        notify({"Tu choi", "Thu lai sau"}, now);
        buzzer.play(Signal::error, now);
        break;
    case Notice::timeout:
        notify({"Het gio xac thuc", "Quet lai"}, now);
        break;
    case Notice::cooldown:
        notify({"Tam khoa quet", "Thu lai sau"}, now, 2000);
        buzzer.play(Signal::lockout, now);
        break;
    case Notice::unavailable:
        notify({"Chua san sang", "Thu lai sau"}, now);
        break;
    case Notice::scan_retry:
        notify({"DAT LAI NGON TAY", "Cam bien chua ro"}, now, 1000);
        break;
    case Notice::enroll_first:
        set_enrollment_prompt({"DANG KY VAN TAY", "Dat ngon 1"});
        break;
    case Notice::enroll_remove:
        set_enrollment_prompt({"DA CHUP LAN 1!", "Nhac ngon tay"});
        buzzer.play(Signal::key, now);
        break;
    case Notice::enroll_second:
        set_enrollment_prompt({"DANG KY LAN 2", "Dat lai ngon 2"});
        break;
    case Notice::enroll_retry:
        set_enrollment_prompt({"Thu lai mau", "Nha tay dat lai"});
        buzzer.play(Signal::error, now);
        break;
    case Notice::enroll_saved:
        set_enrollment_prompt({});
        notify({"DA LUU MAU", "Da luu tai khoa"}, now, 2000);
        buzzer.play(Signal::success, now);
        break;
    case Notice::enroll_failed:
        set_enrollment_prompt({});
        notify({"Da dung thao tac", "Kiem tra tai cua"}, now, 2000);
        buzzer.play(Signal::error, now);
        break;
    case Notice::print_deleted:
        set_enrollment_prompt({});
        notify({"DA XOA MAU", "Da luu tai khoa"}, now, 2000);
        buzzer.play(Signal::success, now);
        break;
    case Notice::keypad_unavailable:
        notify({"Chua ket noi web", "Thu lai sau"}, now);
        break;
    case Notice::keypad_denied:
        notify({"Yeu cau tu choi", "Xem tren web"}, now);
        break;
    case Notice::keypad_occupied:
        notify({"ID DA CO VAN TAY", "Chon ID khac"}, now);
        break;
    }
}

bool command_servo(bool open, std::uint32_t now) {
    if (!servo.attached())
        servo.attach(servo_pin);
    pwm_ok = servo.attached();
    if (!pwm_ok)
        return false;
    servo.write(open ? servo_unlocked : servo_locked);
    commanded = open ? ActuatorCommand::unlocked : ActuatorCommand::locked;
    if (open)
        door.open(now, reed_open, configured_relock_ms.load());
    else
        door.locked();
    return true;
}

enum class Slot { empty, occupied, unknown };

bool fingerprint_ack(uint8_t *payload, unsigned length, Adafruit_Fingerprint_Packet &reply, unsigned size) {
    Adafruit_Fingerprint_Packet command(FINGERPRINT_COMMANDPACKET, length, payload);
    finger.writeStructuredPacket(command);
    if (finger.getStructuredPacket(&reply) != FINGERPRINT_OK || reply.type != FINGERPRINT_ACKPACKET ||
        reply.length != size + 2 || std::memcmp(reply.address, command.address, 4) != 0)
        return false;
    unsigned checksum = reply.type + (reply.length >> 8) + (reply.length & 255);
    for (unsigned i = 0; i < size; ++i)
        checksum += reply.data[i];
    return (checksum & 65535U) == ((unsigned(reply.data[size]) << 8) | reply.data[size + 1]);
}

bool read_index(unsigned page, std::uint8_t (&entries)[slots_per_page / 8]) {
    if (page > 255)
        return false;
    // ReadIndexTable returns status plus 32 occupancy bytes for a page of 256 slots.
    uint8_t request[]{0x1F, static_cast<uint8_t>(page)};
    Adafruit_Fingerprint_Packet reply(0, 0, nullptr);
    if (!fingerprint_ack(request, sizeof(request), reply, 1 + sizeof(entries)) ||
        reply.data[0] != FINGERPRINT_OK)
        return false;
    std::memcpy(entries, reply.data + 1, sizeof(entries));
    return true;
}

bool index_contains(const std::uint8_t (&entries)[slots_per_page / 8], unsigned slot) {
    const auto bit = slot % slots_per_page;
    return entries[bit / 8] & (1U << (bit % 8));
}

Slot slot_state(unsigned slot) {
    std::uint8_t entries[slots_per_page / 8];
    if (slot >= capacity.load() || !read_index(slot / slots_per_page, entries))
        return Slot::unknown;
    return index_contains(entries, slot) ? Slot::occupied : Slot::empty;
}

void sensor_notice(Notice value) { xQueueOverwrite(sensor_notices, &value); }

bool job_active(const EnrollmentJob &job) {
    return gate_state(capture_ticket.load()) != CaptureGate::cancelled && enrollment_live(job);
}

bool begin_sensor_write(const EnrollmentJob &job) {
    const auto ticket = capture_ticket.load();
    return gate_state(ticket) == CaptureGate::capturing && advance_capture(ticket, CaptureGate::writing) &&
           prepare_enrollment_write(job);
}

bool wait_for_lift(const EnrollmentJob &job, std::uint32_t minimum_ms = 0) {
    const auto started = millis();
    FingerRelease release;
    while (job_active(job)) {
        const auto status = finger.getImage();
        if (status == FINGERPRINT_PACKETRECIEVEERR) {
            fingerprint_ok = false;
            return false;
        }
        const auto now = millis();
        if (release.update(status == FINGERPRINT_NOFINGER, now) && now - started >= minimum_ms)
            return true;
        vTaskDelay(pdMS_TO_TICKS(80));
    }
    return false;
}

bool capture_sample(const EnrollmentJob &job, int sample) {
    while (job_active(job)) {
        const auto status = finger.getImage();
        if (status == FINGERPRINT_PACKETRECIEVEERR) {
            fingerprint_ok = false;
            return false;
        }
        if (status == FINGERPRINT_OK) {
            const auto convert = finger.image2Tz(sample);
            if (convert == FINGERPRINT_OK)
                return true;
            if (convert == FINGERPRINT_PACKETRECIEVEERR) {
                fingerprint_ok = false;
                return false;
            }
            sensor_notice(Notice::enroll_retry);
            if (!wait_for_lift(job))
                return false;
            sensor_notice(sample == 1 ? Notice::enroll_first : Notice::enroll_second);
        }
        vTaskDelay(pdMS_TO_TICKS(80));
    }
    return false;
}

void enroll_fingerprint(EnrollmentJob job) {
    const auto fail = [&](EnrollmentStage stage, std::string_view reason) {
        complete_enrollment(job, stage, reason);
        sensor_notice(Notice::enroll_failed);
    };
    const auto interrupted = [&] {
        if (gate_state(capture_ticket.load()) == CaptureGate::cancelled)
            return "FINGERPRINT_CANCELLED";
        if (!fingerprint_ok)
            return "SENSOR_UNAVAILABLE";
        return esp_timer_get_time() >= job.deadline ? "ENROLLMENT_TIMEOUT" : "ENROLLMENT_INTERRUPTED";
    };
    if (!job_active(job) || !fingerprint_ok)
        return fail(EnrollmentStage::unchanged, interrupted());
    if (!job.slot && !job.remove) {
        for (unsigned candidate = 1; candidate < capacity.load(); ++candidate) {
            if (!job_active(job))
                break;
            if (edge_slot_available(int(candidate)) && slot_state(candidate) == Slot::empty) {
                job.slot = int(candidate);
                break;
            }
        }
        if (!job.slot)
            return fail(EnrollmentStage::occupied, "SENSOR_FULL");
    }
    const auto initial_slot = slot_state(job.slot);
    if (job.remove) {
        if (initial_slot == Slot::unknown)
            return fail(EnrollmentStage::unknown, "SLOT_UNVERIFIED");
        if (!begin_sensor_write(job))
            return fail(EnrollmentStage::unchanged, interrupted());
        if (!job_active(job))
            return fail(EnrollmentStage::unknown, interrupted());
        if (initial_slot == Slot::occupied) {
            uint8_t remove[]{FINGERPRINT_DELETE, static_cast<uint8_t>(job.slot >> 8),
                             static_cast<uint8_t>(job.slot), 0, 1};
            Adafruit_Fingerprint_Packet reply(0, 0, nullptr);
            if (!fingerprint_ack(remove, sizeof(remove), reply, 1) || reply.data[0] != FINGERPRINT_OK ||
                slot_state(job.slot) != Slot::empty)
                return fail(EnrollmentStage::unknown, "DELETE_PRINT_FAILED");
        }
        sensor_notice(complete_enrollment(job, EnrollmentStage::stored) ? Notice::print_deleted
                                                                        : Notice::enroll_failed);
        return;
    }
    if (initial_slot != Slot::empty)
        return fail(initial_slot == Slot::occupied ? EnrollmentStage::occupied : EnrollmentStage::unknown,
                    initial_slot == Slot::occupied ? "SLOT_OCCUPIED" : "SLOT_UNVERIFIED");
    for (;;) {
        sensor_notice(Notice::enroll_first);
        if (!capture_sample(job, 1))
            return fail(EnrollmentStage::unchanged, interrupted());
        const auto duplicate = finger.fingerFastSearch();
        if (duplicate == FINGERPRINT_OK)
            return fail(EnrollmentStage::unchanged, "DUPLICATE_FINGERPRINT");
        if (duplicate != FINGERPRINT_NOTFOUND)
            return fail(EnrollmentStage::unknown, "SENSOR_UNAVAILABLE");
        sensor_notice(Notice::enroll_remove);
        if (!wait_for_lift(job, 600))
            return fail(EnrollmentStage::unchanged, interrupted());
        sensor_notice(Notice::enroll_second);
        if (!capture_sample(job, 2) || !job_active(job))
            return fail(EnrollmentStage::unchanged, interrupted());
        const auto model = finger.createModel();
        if (model == FINGERPRINT_OK)
            break;
        if (model == FINGERPRINT_PACKETRECIEVEERR) {
            fingerprint_ok = false;
            return fail(EnrollmentStage::unchanged, "SENSOR_UNAVAILABLE");
        }
        sensor_notice(Notice::enroll_retry);
        if (!wait_for_lift(job))
            return fail(EnrollmentStage::unchanged, interrupted());
    }
    // Recheck occupancy just before the only operation that can write to the sensor.
    const auto final_slot = slot_state(job.slot);
    if (final_slot != Slot::empty)
        return fail(final_slot == Slot::occupied ? EnrollmentStage::occupied : EnrollmentStage::unknown,
                    final_slot == Slot::occupied ? "SLOT_OCCUPIED" : "SLOT_UNVERIFIED");
    if (!begin_sensor_write(job))
        return fail(EnrollmentStage::unchanged, job_active(job) ? "ENROLLMENT_TIMEOUT" : interrupted());
    if (!job_active(job))
        return fail(EnrollmentStage::unknown, interrupted());
    // Same Store instruction as Adafruit storeModel(), with the response checksum verified.
    uint8_t store[]{FINGERPRINT_STORE, 1, static_cast<uint8_t>(job.slot >> 8), static_cast<uint8_t>(job.slot)};
    Adafruit_Fingerprint_Packet reply(0, 0, nullptr);
    const bool stored = fingerprint_ack(store, sizeof(store), reply, 1) && reply.data[0] == FINGERPRINT_OK;
    if (!stored || esp_timer_get_time() >= job.deadline)
        return fail(EnrollmentStage::unknown, stored ? "ENROLLMENT_TIMEOUT" : "ENROLL_FAILED");
    const bool linked = complete_enrollment(job, EnrollmentStage::stored);
    if (!linked)
        (void)finger.deleteModel(job.slot);
    sensor_notice(linked ? Notice::enroll_saved : Notice::enroll_failed);
}

void fingerprint_task(void *) {
    uart.begin(57600, SERIAL_8N1, 16, 17);
    finger.begin(57600);
    bool wait_for_release = false;
    FingerRelease release;
    for (;;) {
        EnrollmentJob job{};
        if (xQueueReceive(enrollments, &job, 0) == pdTRUE) {
            enroll_fingerprint(job);
            capture_ticket.store(capture_id(capture_ticket.load()));
            // Require a new touch for access after processing an enrollment.
            wait_for_release = true;
            release = {};
        }
        if (!fingerprint_ok) {
            fingerprint_ok = finger.verifyPassword();
            if (!fingerprint_ok) {
                vTaskDelay(pdMS_TO_TICKS(1000));
                continue;
            }
            capacity = finger.getParameters() == FINGERPRINT_OK ? finger.capacity : 0;
        }
        const auto image = finger.getImage();
        if (image == FINGERPRINT_PACKETRECIEVEERR)
            fingerprint_ok = false;
        if (wait_for_release) {
            wait_for_release = !release.update(image == FINGERPRINT_NOFINGER, millis());
        } else if (image == FINGERPRINT_OK) {
            wait_for_release = true;
            release = {};
            const auto converted = finger.image2Tz();
            if (converted == FINGERPRINT_PACKETRECIEVEERR)
                fingerprint_ok = false;
            else if (converted != FINGERPRINT_OK)
                sensor_notice(Notice::scan_retry);
            else {
                const auto match = finger.fingerFastSearch();
                if (match == FINGERPRINT_PACKETRECIEVEERR)
                    fingerprint_ok = false;
                if (match == FINGERPRINT_OK || match == FINGERPRINT_NOTFOUND) {
                    const auto scan = capture_scan(match == FINGERPRINT_OK ? finger.fingerID : 0);
                    xQueueSend(scans, &scan, 0);
                }
            }
        }
        vTaskDelay(pdMS_TO_TICKS(wait_for_release ? 80 : 120));
    }
}
} // namespace

bool start_embedded() {
    static_assert(std::is_trivially_copyable_v<Observation>);
    observations = xQueueCreate(1, sizeof(Observation));
    scans = xQueueCreate(4, sizeof(Scan));
    intents = xQueueCreate(6, sizeof(Intent));
    completions = xQueueCreate(6, sizeof(Completion));
    enrollments = xQueueCreate(1, sizeof(EnrollmentJob));
    sensor_notices = xQueueCreate(1, sizeof(Notice));
    pinMode(reed_pin, INPUT_PULLUP);
    pinMode(exit_pin, INPUT_PULLUP);
    pinMode(0, INPUT_PULLUP); // Board BOOT button, sampled only after startup.
    // Preload OFF before enabling output. Arduino digitalWrite needs an assigned GPIO bus.
    gpio_set_level(static_cast<gpio_num_t>(buzzer_pin), HIGH);
    pinMode(buzzer_pin, OUTPUT);
    digitalWrite(buzzer_pin, HIGH);
    const auto now = millis();
    reed_open = reed_raw = digitalRead(reed_pin) == HIGH;
    reed_edge = reed_transition = exit_edge = reed_open_at = now;
    exit_raw = digitalRead(exit_pin) == LOW;
    // A door already open at boot gets no servo command until closed or a local exit request.
    if (!reed_open)
        (void)command_servo(false, now);
    Wire.begin(21, 22);
    Wire.setTimeOut(25);
    // PCF8574/PCF8574A LCD addresses. Avoid taking an unrelated I2C device as the display.
    for (int address = 0x20; address <= 0x3F; ++address) {
        if (address > 0x27 && address < 0x38)
            continue;
        Wire.beginTransmission(address);
        if (Wire.endTransmission() != 0)
            continue;
        lcd = std::make_unique<LiquidCrystal_I2C>(address, 16, 2);
        lcd->init();
        lcd->backlight();
        notify({"TCP Lock", "Dang khoi dong"}, millis(), 1300);
        break;
    }
    if (!observations || !scans || !intents || !completions || !enrollments || !sensor_notices)
        return false;
    return xTaskCreate(fingerprint_task, "fingerprint", 4096, nullptr, 2, &sensor_task_handle) == pdPASS;
}

void configure_operating(unsigned alarm_seconds, unsigned relock_seconds) {
    configured_alarm_ms = alarm_seconds * 1000;
    configured_relock_ms = relock_seconds * 1000;
    configuration_loaded = true;
}

void embedded_loop() {
    const auto now = millis();
    static bool initial_policy = false;
    if (!initial_policy && configuration_loaded.load()) {
        door_open_timeout_ms = configured_alarm_ms.load();
        initial_policy = true;
    }
    static std::uint32_t boot_pressed_at = 0;
    if (digitalRead(0) == LOW) {
        if (!boot_pressed_at)
            boot_pressed_at = now | 1U;
        else if (now - boot_pressed_at >= 3000)
            edge_setup_button();
    } else
        boot_pressed_at = 0;
    const auto raw = digitalRead(reed_pin) == HIGH;
    if (raw != reed_raw) {
        reed_raw = raw;
        reed_edge = now;
    }
    if (reed_open != raw && now - reed_edge >= 60) {
        if (!raw && now - reed_open_at >= door_open_timeout_ms)
            notify({"CUA DA DONG!", "Da tat canh bao"}, now, 1500);
        reed_open = raw;
        reed_transition = now;
        if (raw) {
            reed_open_at = now;
            door_open_timeout_ms = configured_alarm_ms.load();
        }
    }
    const auto pressed = digitalRead(exit_pin) == LOW;
    if (pressed != exit_raw) {
        exit_raw = pressed;
        exit_edge = now;
    }
    if (now - exit_edge >= 40) {
        if (pressed && !exit_handled) {
            exit_handled = true;
            if (command_servo(true, now)) {
                edge_exit();
                notify({"MO TU BEN TRONG", "Moi ban ra ngoai"}, now);
                buzzer.play(BuzzerPattern::Signal::success, now);
            } else
                notice(Notice::unavailable, now);
        } else if (!pressed)
            exit_handled = false;
    }
    const bool lock_due = door.should_lock(now, reed_open, reed_transition);
    static std::uint32_t lock_attempt = 0;
    if (!reed_raw && now - lock_attempt >= 500 &&
        (lock_due || (!commanded && !reed_open && now - reed_transition >= 1500))) {
        lock_attempt = now;
        if (command_servo(false, now) && lock_due)
            notify({door.opened_since_unlock() ? "CUA DONG -> KHOA" : "TU DONG KHOA!", "Trang thai: KHOA"}, now,
                   1300);
    }
    Intent intent;
    if (intents && xQueueReceive(intents, &intent, 0) == pdTRUE) {
        const bool authorized = !intent.unlock || authorize_intent(intent);
        const bool executed = intent.unlock && authorized && command_servo(true, now);
        notice(authorized && (!intent.unlock || executed) ? intent.notice : Notice::denied, now);
        if (intent.command_id[0]) {
            Completion completion{{}, intent.epoch, executed};
            std::memcpy(completion.id, intent.command_id, sizeof(completion.id));
            xQueueSend(completions, &completion, 0);
        }
    }
    const bool held_open = reed_open && now - reed_open_at >= door_open_timeout_ms;
    Notice sensor_message;
    if (sensor_notices && xQueueReceive(sensor_notices, &sensor_message, 0) == pdTRUE)
        notice(sensor_message, now);
    edge_held_open(held_open);
    poll_pressed_keys(keypad, [&](char key) {
        if (enrollment_prompt.top && key != '*')
            return;
        buzzer.play(BuzzerPattern::Signal::key, now);
        message = {};
        if (key == '*') {
            auto ticket = capture_ticket.load();
            if (gate_state(ticket) == CaptureGate::capturing)
                advance_capture(ticket, CaptureGate::cancelled);
        }
        edge_key(key);
    });
    digitalWrite(buzzer_pin, buzzer.active(now, held_open) ? LOW : HIGH);
    update_display(now, held_open);
    pwm_ok = servo.attached();
    Observation snapshot{true,          reed_open ? DoorPosition::open : DoorPosition::closed,
                         commanded,     fingerprint_ok.load(),
                         pwm_ok.load(), esp_timer_get_time()};
    if (observations)
        xQueueOverwrite(observations, &snapshot);
    delay(5);
}

bool sample_observation(Observation &sample) { return xQueuePeek(observations, &sample, 0) == pdTRUE; }
bool next_scan(Scan &scan) { return xQueueReceive(scans, &scan, 0) == pdTRUE; }
bool post_intent(const Intent &intent) { return xQueueSend(intents, &intent, 0) == pdTRUE; }
bool intent_has_room() { return uxQueueSpacesAvailable(intents) > 0; }
bool next_completion(Completion &done) { return xQueueReceive(completions, &done, 0) == pdTRUE; }
unsigned sensor_stack_min() { return sensor_task_handle ? uxTaskGetStackHighWaterMark(sensor_task_handle) : 0; }
bool post_enrollment(const EnrollmentJob &job) {
    const auto ticket = capture_ticket.load();
    if (gate_state(ticket) != CaptureGate::idle)
        return false;
    const auto id = capture_id(ticket) + gate_mask + 1;
    capture_ticket.store(id | unsigned(CaptureGate::capturing));
    if (xQueueSend(enrollments, &job, 0) == pdTRUE)
        return true;
    capture_ticket.store(id);
    return false;
}
unsigned fingerprint_capacity() { return fingerprint_ok ? capacity.load() : 0; }
} // namespace tcp_lock::integrated
