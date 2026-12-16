#include "driver/ledc.h"
#include "esp_rom_sys.h"

#include "device.hpp"

namespace tcp_lock {
using namespace board;

static void level(ledc_channel_t channel, uint32_t duty) {
    ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, duty);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, channel);
}

void Device::io_begin() {
    gpio_config_t inputs{};
    inputs.pin_bit_mask = (1ULL << Reed) | (1ULL << Exit);
    if (MockFingerprint) {
        for (const auto pin : ScanPins) inputs.pin_bit_mask |= 1ULL << pin;
    } else {
        for (const auto pin : KeypadCols) inputs.pin_bit_mask |= 1ULL << pin;
    }
    inputs.mode = GPIO_MODE_INPUT;
    inputs.pull_up_en = GPIO_PULLUP_ENABLE;
    ESP_ERROR_CHECK(gpio_config(&inputs));
    if (!MockFingerprint) {
        gpio_config_t rows{};
        for (const auto pin : KeypadRows) rows.pin_bit_mask |= 1ULL << pin;
        rows.mode = GPIO_MODE_INPUT;
        ESP_ERROR_CHECK(gpio_config(&rows));
        gpio_set_drive_capability(KeypadRows[3], GPIO_DRIVE_CAP_0);
    }
    reed_.stable = reed_.last = gpio_get_level(Reed) != 0;
    if (reed_.stable) opened_ = mono();

    gpio_config_t outputs{};
    outputs.pin_bit_mask = (1ULL << LockedLed) | (1ULL << UnlockedLed);
    outputs.mode = GPIO_MODE_OUTPUT;
    ESP_ERROR_CHECK(gpio_config(&outputs));

    ledc_timer_config_t timer{};
    timer.speed_mode = LEDC_LOW_SPEED_MODE;
    timer.duty_resolution = LEDC_TIMER_13_BIT;
    timer.timer_num = LEDC_TIMER_0;
    timer.freq_hz = 50;
    timer.clk_cfg = LEDC_AUTO_CLK;
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    ledc_channel_config_t pwm{};
    pwm.gpio_num = Servo;
    pwm.speed_mode = LEDC_LOW_SPEED_MODE;
    pwm.channel = LEDC_CHANNEL_0;
    pwm.timer_sel = LEDC_TIMER_0;
    pwm.duty = 410;
    ESP_ERROR_CHECK(ledc_channel_config(&pwm));

    timer.duty_resolution = LEDC_TIMER_10_BIT;
    timer.timer_num = LEDC_TIMER_1;
    timer.freq_hz = 2200;
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    pwm.gpio_num = Buzzer;
    pwm.channel = LEDC_CHANNEL_1;
    pwm.timer_sel = LEDC_TIMER_1;
    pwm.duty = 0;
    ESP_ERROR_CHECK(ledc_channel_config(&pwm));
    render_actuator();
    std::printf("SENSOR %s\n", reed_.stable ? "OPEN" : "CLOSED");
}

void Device::io_tick(Millis now) {
    if (buzzer_until_ && now >= buzzer_until_) {
        buzzer_until_ = 0;
        level(LEDC_CHANNEL_1, 0);
    }
    if (reed_.poll(gpio_get_level(Reed) != 0, now)) {
        std::printf("SENSOR %s\n", reed_.stable ? "OPEN" : "CLOSED");
        if (reed_.stable) {
            opened_ = now;
            if (!motor_.unlocked) alarm(now);
        }
        held_alarm_ = false;
        signal("door/state");
    }
    if (!held_alarm_ && reed_.stable && now - opened_ >= DoorOpenMs) {
        held_alarm_ = true;
        alarm(now);
    }
    if (exit_.poll(gpio_get_level(Exit) == 0, now) && exit_.stable) egress(now);
    if (motor_.tick(now, reed_.stable)) {
        render_actuator();
        signal("door/state");
    }
    if (!pin_buf_.empty() && now - pin_activity_ >= 10000) {
        pin_buf_.clear();
        pin_activity_ = 0;
        notice("PIN timeout");
    }
    if (MockFingerprint) {
        for (int i = 0; i < 3; ++i) {
            if (buttons_[i].poll(gpio_get_level(ScanPins[i]) == 0, now) && buttons_[i].stable) scan(ScanIds[i]);
        }
    } else {
        const char raw_key = scan_keypad();
        if (raw_key != keypad_candidate_) {
            keypad_candidate_ = raw_key;
            keypad_since_ = now;
        } else if (keypad_candidate_ != keypad_stable_ && now - keypad_since_ >= 25) {
            keypad_stable_ = keypad_candidate_;
            if (keypad_stable_) on_key(keypad_stable_, now);
        }
    }
}

char Device::scan_keypad() {
    char hit = 0;
    for (int r = 0; r < 4; ++r) {
        for (int i = 0; i < 4; ++i) {
            if (i == r) {
                gpio_set_direction(KeypadRows[i], GPIO_MODE_OUTPUT);
                gpio_set_level(KeypadRows[i], 0);
            } else if (i == 3) {
                gpio_set_direction(KeypadRows[i], GPIO_MODE_OUTPUT);
                gpio_set_level(KeypadRows[i], 1);
            } else {
                gpio_set_direction(KeypadRows[i], GPIO_MODE_INPUT);
            }
        }
        esp_rom_delay_us(15);
        for (int c = 0; c < 4; ++c) {
            if (gpio_get_level(KeypadCols[c]) == 0) {
                hit = KeypadMap[r][c];
                break;
            }
        }
        if (hit) break;
    }
    for (const auto pin : KeypadRows) gpio_set_direction(pin, GPIO_MODE_INPUT);
    return hit;
}

void Device::on_key(char key, Millis now) {
    pin_activity_ = now;
    if (key >= '0' && key <= '9') {
        if (pin_buf_.size() < 8) pin_buf_ += key;
    } else if (key == '*') {
        if (!pin_buf_.empty()) pin_buf_.pop_back();
        else pin_activity_ = 0;
    } else if (key == 'A' || key == 'B' || key == 'C' || key == 'D') {
        pin_buf_.clear();
        pin_activity_ = 0;
    } else if (key == '#') {
        auto entry = std::move(pin_buf_);
        pin_buf_.clear();
        pin_activity_ = 0;
        submit_pin(entry);
    }
}

void Device::notice(std::string_view text, Millis duration) {
    display_notice_ = text;
    notice_until_ = mono() + duration;
}

void Device::display_tick(Millis tick) {
    const auto door = reed_.stable ? "Door open" : motor_.unlocked ? "Door unlocked" : "Door locked";
    if (!pin_buf_.empty()) {
        std::string masked(pin_buf_.size(), '*');
        lcd_.show("Enter PIN:", masked);
    } else if (tick < notice_until_) lcd_.show(display_notice_, door);
    else if (live()) lcd_.show("Place finger/PIN", door);
    else if (wifi_started_ && wifi_allowed_ && !transport_up_ && tick < wifi_started_at_ + 8000)
        lcd_.show("TCP-Lock", "WiFi connecting");
    else lcd_.show(door, "Offline");
}

void Device::grant(Millis now) {
    motor_.grant(now, AutoLockMs);
    render_actuator();
    signal("door/state");
}

void Device::render_actuator() {
    level(LEDC_CHANNEL_0, motor_.unlocked ? 819 : 410);
    gpio_set_level(LockedLed, !motor_.unlocked);
    gpio_set_level(UnlockedLed, motor_.unlocked);
    std::puts(motor_.unlocked ? "ACTUATOR UNLOCKED" : "ACTUATOR LOCKED");
}

void Device::alarm(Millis tick) {
    buzzer_until_ = tick + 800;
    level(LEDC_CHANNEL_1, 512);
    std::puts("BUZZER");
}

void Device::buzz(Millis tick, Millis cooldown) {
    if (cooldown <= 0 || tick + cooldown <= cooldown_until_ + 1000) return;
    cooldown_until_ = tick + cooldown;
    alarm(tick);
}

}
