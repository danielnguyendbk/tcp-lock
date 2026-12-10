#include "iot_client.h"

#include <WiFi.h>
#include <esp_wifi.h>
#include <esp_random.h>
#include <esp_timer.h>
#include <cstdlib>
#include <mqtt5_client.h>
#include <sys/time.h>

namespace tcp_lock {
namespace {
constexpr std::size_t mqtt_frame_capacity = wire_limit + 256;

void wifi_diagnostic(void*, esp_event_base_t base, int32_t event, void* data) {
    if (!data) return;
    if (base == WIFI_EVENT && event == WIFI_EVENT_STA_CONNECTED) {
        const auto* connected = static_cast<const wifi_event_sta_connected_t*>(data);
        Serial.printf("WIFI_DIAG associated channel=%u auth=%u\n", unsigned(connected->channel),
                      unsigned(connected->authmode));
    } else if (base == WIFI_EVENT && event == WIFI_EVENT_STA_DISCONNECTED) {
        const auto* disconnected = static_cast<const wifi_event_sta_disconnected_t*>(data);
        Serial.printf("WIFI_DIAG disconnected reason=%u rssi=%d\n", unsigned(disconnected->reason),
                      int(disconnected->rssi));
    } else if (base == IP_EVENT && event == IP_EVENT_STA_GOT_IP) {
        const auto* got_ip = static_cast<const ip_event_got_ip_t*>(data);
        Serial.printf("WIFI_DIAG got_ip ip=%s\n", IPAddress(got_ip->ip_info.ip.addr).toString().c_str());
    }
}

constexpr std::array<std::string_view, 6> incoming{
    "access/response", "command", "policy/sync", "events/ack", "clock/response", "enrollment/ack"
};
constexpr std::array<std::string_view, 6> outgoing{
    "heartbeat", "access/request", "door/state", "command/ack", "policy/ack", "events/sync"
};

std::string uuid() {
    std::array<unsigned char, 16> bytes{};
    esp_fill_random(bytes.data(), bytes.size());
    bytes[6] = (bytes[6] & 0x0F) | 0x40;
    bytes[8] = (bytes[8] & 0x3F) | 0x80;
    constexpr char hex[] = "0123456789abcdef";
    std::string value;
    value.reserve(36);
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        if (i == 4 || i == 6 || i == 8 || i == 10) value += '-';
        value += hex[bytes[i] >> 4];
        value += hex[bytes[i] & 15];
    }
    return value;
}

bool set_tls_clock(const std::optional<std::int64_t>& utc) {
    if (!utc || *utc < 946'684'800'000'000 || *utc >= 4'102'444'800'000'000) return false;
    const timeval time{static_cast<time_t>(*utc / 1'000'000), static_cast<suseconds_t>(*utc % 1'000'000)};
    return settimeofday(&time, nullptr) == 0;
}

}  // namespace

Client::~Client() {
    if (owner_.load() && !owned()) std::abort();
    stop();
}

bool Client::begin(Config config) {
    TaskHandle_t unowned = nullptr;
    if (!owner_.compare_exchange_strong(unowned, xTaskGetCurrentTaskHandle())) return false;
    if (!valid_device_id(config.device_id) ||
        config.wifi_ssid.empty() || config.wifi_ssid.size() > 32 || config.wifi_password.size() > 64 ||
        config.broker_host.empty() || config.broker_host.size() > 253 || config.broker_port == 0 ||
        config.device_password.size() < 24 || config.device_password.size() > 128 ||
        config.signing_key.size() < 24 || config.signing_key.size() > 128 ||
        config.ca_pem.empty() || config.ca_pem.size() > 8192 || !config.bootstrap_utc ||
        config.firmware_version.empty() || config.firmware_version.size() > 64 ||
        config.payload_limit == 0 || config.payload_limit > wire_limit ||
        config.wifi_timeout_ms < 1000 || config.wifi_timeout_ms > 60'000 ||
        config.broker_timeout_ms < 1000 || config.broker_timeout_ms > 60'000 ||
        config.broker_host.find('\0') != std::string::npos || config.ca_pem.find('\0') != std::string::npos ||
        config.wifi_ssid.find('\0') != std::string::npos || config.wifi_password.find('\0') != std::string::npos ||
        config.device_password.find('\0') != std::string::npos) {
        fault_ = Fault::configuration;
        owner_ = nullptr;
        return false;
    }

    WiFi.persistent(false);
    if (!WiFi.mode(WIFI_STA)) {
        fault_ = Fault::wifi;
        owner_ = nullptr;
        return false;
    }
    WiFi.setAutoReconnect(false);
    static const bool wifi_diagnostics = [] {
        const auto connected = esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_CONNECTED, wifi_diagnostic, nullptr);
        const auto disconnected = esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_DISCONNECTED, wifi_diagnostic, nullptr);
        const auto got_ip = esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, wifi_diagnostic, nullptr);
        return connected == ESP_OK && disconnected == ESP_OK && got_ip == ESP_OK;
    }();
    if (!wifi_diagnostics) Serial.println("WIFI_DIAG handler_registration_failed");
    WiFi.disconnect();
    config_ = std::move(config);
    prefix_ = "iot/v1/devices/" + config_.device_id + "/";
    retry_at_ = 0;
    backoff_ms_ = 1000;
    state_ = State::backoff;
    fault_ = Fault::none;
    return true;
}

void Client::stop() {
    if (!owned() || state_ == State::stopped) return;
    close_mqtt();
    WiFi.disconnect();
    config_ = {};
    state_ = State::stopped;
    owner_ = nullptr;
}

void Client::close_mqtt() {
    session_alive_ = false;
    callback_client_ = nullptr;
    if (mqtt_) {
        esp_mqtt_client_stop(mqtt_);
        esp_mqtt_client_destroy(mqtt_);
        mqtt_ = nullptr;
    }
    std::lock_guard guard(mutex_);
    events_.clear();
    received_.clear();
    fragments_.reset();
    incoming_suffix_.clear();
    failed_ = false;
    session_.clear();
    nonce_.clear();
    subacks_.fill(0);
    clock_.invalidate();
}

void Client::abandon(std::int64_t now) {
    close_mqtt();
    retry_at_ = now + static_cast<std::int64_t>(backoff_ms_) * 1000;
    backoff_ms_ = std::min(backoff_ms_ * 2, 30'000U);
    state_ = State::backoff;
}

bool Client::start_mqtt() {
    esp_mqtt_client_config_t mqtt{};
    mqtt.broker.address.hostname = config_.broker_host.c_str();
    mqtt.broker.address.port = config_.broker_port;
    mqtt.broker.address.transport = MQTT_TRANSPORT_OVER_SSL;
    mqtt.broker.verification.certificate = config_.ca_pem.c_str();
    mqtt.credentials.client_id = config_.device_id.c_str();
    mqtt.credentials.username = config_.device_id.c_str();
    mqtt.credentials.authentication.password = config_.device_password.c_str();
    mqtt.session.protocol_ver = MQTT_PROTOCOL_V_5;
    mqtt.session.disable_clean_session = false;
    mqtt.network.disable_auto_reconnect = true;
    mqtt.network.timeout_ms = config_.broker_timeout_ms;
    mqtt.outbox.limit = 16'384;
    // ESP-MQTT rejects a CONNECT Maximum Packet Size larger than its receive buffer.
    mqtt.buffer.size = mqtt_frame_capacity;
    mqtt.buffer.out_size = config_.payload_limit + 256;
    mqtt_ = esp_mqtt_client_init(&mqtt);
    if (!mqtt_) {
        Serial.println("MQTT_INIT_FAILED");
        return false;
    }
    callback_client_ = mqtt_;
    esp_mqtt5_connection_property_config_t properties{};
    properties.session_expiry_interval = 0;
    // Permit inspection of over-budget payloads within the bounded wire frame.
    properties.maximum_packet_size = mqtt_frame_capacity;
    properties.receive_maximum = 4;
    const auto props = esp_mqtt5_client_set_connect_property(mqtt_, &properties);
    if (props != ESP_OK) {
        Serial.printf("MQTT_CONNECT_PROPERTIES_FAILED code=%d\n", int(props));
        return false;
    }
    const auto handler = esp_mqtt_client_register_event(mqtt_, MQTT_EVENT_ANY, callback, this);
    if (handler != ESP_OK) {
        Serial.printf("MQTT_EVENT_HANDLER_FAILED code=%d\n", int(handler));
        return false;
    }
    const auto start = esp_mqtt_client_start(mqtt_);
    if (start != ESP_OK) Serial.printf("MQTT_START_FAILED code=%d\n", int(start));
    return start == ESP_OK;
}

void Client::service() {
    if (!owned() || state_ == State::stopped) return;
    const auto now = esp_timer_get_time();
    if (state_ == State::backoff) {
        if (now < retry_at_) return;
        state_ = State::wifi;
        if (WiFi.status() != WL_CONNECTED) WiFi.begin(config_.wifi_ssid.c_str(), config_.wifi_password.c_str());
        deadline_ = now + static_cast<std::int64_t>(config_.wifi_timeout_ms) * 1000;
    }
    if (WiFi.status() != WL_CONNECTED) {
        if (state_ != State::wifi || now >= deadline_) {
            fault_ = Fault::wifi;
            WiFi.disconnect();
            abandon(now);
        }
        return;
    }
    if (state_ == State::wifi || state_ == State::waiting_for_utc) {
        state_ = State::waiting_for_utc;
        if (now < retry_at_) return;
        retry_at_ = now + 100'000;
        // Retain only an authenticated in-RAM MQTT anchor across reconnects in the same boot.
        const auto elapsed = now - tls_at_;
        const bool anchored = tls_utc_ && elapsed >= 0 && elapsed <= 3'600'000'000LL &&
                              tls_uncertainty_ + elapsed / 10'000 < 2'000'000;
        if (!set_tls_clock(anchored ? std::optional(tls_utc_ + elapsed) : config_.bootstrap_utc())) {
            fault_ = Fault::bootstrap;
            return;
        }
        state_ = State::connecting;
        deadline_ = now + static_cast<std::int64_t>(config_.broker_timeout_ms) * 1000;
        if (!start_mqtt()) {
            fault_ = Fault::mqtt;
            abandon(now);
        }
        return;
    }
    const bool timed_out = (state_ == State::connecting || state_ == State::subscribing || !nonce_.empty()) &&
                           now >= deadline_;
    if (failed_ || timed_out) {
        if (!failed_) fault_ = !nonce_.empty() ? Fault::clock :
                               state_ == State::subscribing ? Fault::suback : Fault::mqtt;
        abandon(now);
        return;
    }
    for (unsigned i = 0; i < 8; ++i) {
        Event event;
        {
            std::lock_guard guard(mutex_);
            if (!events_.pop(event)) break;
        }
        if (failed_ || !handle(event, now)) {
            if (!failed_) fault_ = nonce_.empty() ? Fault::suback : Fault::clock;
            abandon(now);
            return;
        }
    }
    if (state_ == State::ready && nonce_.empty()) {
        // A stalled task may miss the refresh window. Reconnect instead of reviving an expired lease.
        const auto after_events = esp_timer_get_time();
        if (!clock_.estimate(after_events) || (clock_.refresh_due(after_events) && !ask_clock(after_events))) {
            fault_ = Fault::clock;
            abandon(after_events);
        }
    }
}

bool Client::handle(Event& event, std::int64_t now) {
    static_assert(std::tuple_size_v<decltype(subacks_)> == incoming.size());
    if (event.kind == MQTT_EVENT_CONNECTED && state_ == State::connecting) {
        session_ = uuid();
        for (std::size_t i = 0; i < incoming.size(); ++i) {
            const auto topic = prefix_ + std::string(incoming[i]);
            subacks_[i] = esp_mqtt_client_subscribe_single(mqtt_, topic.c_str(), 1);
            if (subacks_[i] <= 0) return false;
        }
        state_ = State::subscribing;
        deadline_ = now + static_cast<std::int64_t>(config_.broker_timeout_ms) * 1000;
    } else if (event.kind == MQTT_EVENT_SUBSCRIBED && state_ == State::subscribing) {
        const auto match = std::find(subacks_.begin(), subacks_.end(), event.id);
        if (match == subacks_.end()) return false;
        *match = 0;
        if (std::all_of(subacks_.begin(), subacks_.end(), [](int id) { return id == 0; })) return ask_clock(now);
    } else if (event.kind == MQTT_EVENT_DATA && event.message.suffix == "clock/response" && !nonce_.empty()) {
        const auto utc = verified_clock_utc(event.message.payload, config_.device_id, session_, nonce_,
                                            config_.signing_key);
        if (utc && clock_.accept_verified(session_, nonce_, *utc, event.received_us)) {
            if (const auto time = clock_.estimate(event.received_us)) {
                tls_utc_ = time->utc_us;
                tls_uncertainty_ = time->uncertainty_us;
                tls_at_ = event.received_us;
            }
            state_ = State::ready;
            session_alive_ = true;
            nonce_.clear();
            backoff_ms_ = 1000;
            fault_ = Fault::none;
        }
    } else if (event.kind == MQTT_EVENT_DATA && event.message.suffix != "clock/response" && state_ == State::ready) {
        const auto bytes = event.message.payload.size();
        const bool policy = event.message.suffix == "policy/sync";
        if (!received_.push(std::move(event.message), bytes) && policy) policy_drop_ = true;
    }
    return true;
}

bool Client::ask_clock(std::int64_t now) {
    nonce_ = uuid();
    const auto json = clock_request(config_.device_id, session_, nonce_);
    const bool renewing = state_ == State::ready;
    if (!json || !(renewing ? clock_.refresh(session_, nonce_, now) : clock_.begin(session_, nonce_, now))) return false;
    if (!renewing) state_ = State::clock;
    deadline_ = now + 2'000'000;
    return enqueue("clock/request", *json, 2);
}

bool Client::enqueue(std::string_view suffix, std::string_view json, unsigned expiry) {
    if (!mqtt_ || failed_ || json.empty() || json.size() > config_.payload_limit) return false;
    const auto topic = prefix_ + std::string(suffix);
    esp_mqtt5_publish_property_config_t properties{};
    properties.message_expiry_interval = expiry;
    properties.payload_format_indicator = true;
    return esp_mqtt5_client_set_publish_property(mqtt_, &properties) == ESP_OK &&
           esp_mqtt_client_enqueue(mqtt_, topic.c_str(), json.data(), json.size(), 1, 0, false) > 0;
}

std::optional<ClockEstimate> Client::clock() const {
    if (!owned() || state_ != State::ready || failed_ || WiFi.status() != WL_CONNECTED) return std::nullopt;
    return clock_.estimate(esp_timer_get_time());
}

std::optional<SessionView> Client::session() const {
    if (const auto estimate = clock()) return SessionView{config_.device_id, session_, *estimate};
    return std::nullopt;
}

bool Client::fresh(std::string_view json) const {
    const auto current = clock();
    const auto stamp = envelope_utc(json, config_.device_id, session_);
    if (!current || !stamp) return false;
    const auto delta = *stamp - current->utc_us;
    return (delta < 0 ? -delta : delta) + current->uncertainty_us < 5'000'000;
}

bool Client::publish(std::string_view suffix, std::string_view envelope, unsigned expiry_seconds) {
    return owned() && expiry_seconds > 0 && expiry_seconds <= 5 &&
           std::find(outgoing.begin(), outgoing.end(), suffix) != outgoing.end() &&
           fresh(envelope) && enqueue(suffix, envelope, expiry_seconds);
}

bool Client::receive(Message& message) {
    if (!owned()) return false;
    Message next;
    while (received_.pop(next)) {
        const auto current = clock();
        if (current && fresh(next.payload) &&
            valid_downlink(next.payload, next.suffix, current->utc_us + current->uncertainty_us) && !failed_) {
            message = std::move(next);
            return true;
        }
        if (next.suffix == "policy/sync") policy_drop_ = true;
    }
    return false;
}

void Client::callback(void* context, esp_event_base_t, int32_t, void* data) {
    static_cast<Client*>(context)->on_event(*static_cast<esp_mqtt_event_handle_t>(data));
}

void Client::on_event(const esp_mqtt_event_t& event) {
    std::lock_guard guard(mutex_);
    if (event.client != callback_client_.load() || failed_) return;
    if (event.event_id == MQTT_EVENT_ERROR || event.event_id == MQTT_EVENT_DISCONNECTED ||
        (event.event_id == MQTT_EVENT_CONNECTED && event.session_present) ||
        (event.event_id == MQTT_EVENT_SUBSCRIBED &&
         (event.data_len != 1 || !event.data || static_cast<unsigned char>(event.data[0]) != 1))) {
        const auto* error = event.error_handle;
        fault_ = event.event_id == MQTT_EVENT_SUBSCRIBED ? Fault::suback :
            (event.event_id == MQTT_EVENT_ERROR && error &&
             (error->esp_tls_last_esp_err || error->esp_tls_stack_err || error->esp_tls_cert_verify_flags)) ?
            Fault::tls : Fault::mqtt;
        failed_ = true;
        return;
    }
    if (event.event_id != MQTT_EVENT_CONNECTED && event.event_id != MQTT_EVENT_SUBSCRIBED &&
        event.event_id != MQTT_EVENT_DATA) return;

    Event queued{event.event_id, event.msg_id, {}, esp_timer_get_time()};
    if (event.event_id == MQTT_EVENT_DATA) {
        if (event.current_data_offset == 0) {
            fragments_.reset();
            incoming_suffix_.clear();
            if (event.retain || event.qos != 1 || !event.topic || event.topic_len <= 0) return;
            const std::string_view topic(event.topic, event.topic_len);
            if (!topic.starts_with(prefix_)) return;
            const auto suffix = topic.substr(prefix_.size());
            if (std::find(incoming.begin(), incoming.end(), suffix) == incoming.end()) return;
            incoming_suffix_ = suffix;
        }
        if (incoming_suffix_.empty() || !event.data || event.data_len <= 0 ||
            event.current_data_offset < 0 || event.total_data_len <= 0 ||
            static_cast<std::size_t>(event.total_data_len) > config_.payload_limit) {
            if (incoming_suffix_ == "policy/sync") policy_drop_ = true;
            fragments_.reset();
            incoming_suffix_.clear();
            return;
        }
        const auto result = fragments_.append(event.current_data_offset, event.total_data_len,
                                               {event.data, static_cast<std::size_t>(event.data_len)}, event.msg_id);
        if (result == FragmentBuffer<wire_limit>::Result::partial) return;
        if (result == FragmentBuffer<wire_limit>::Result::rejected) {
            if (incoming_suffix_ == "policy/sync") policy_drop_ = true;
            incoming_suffix_.clear();
            return;
        }
        queued.message = {std::move(incoming_suffix_), std::string(fragments_.message())};
        incoming_suffix_.clear();
        fragments_.reset();
    }
    const auto bytes = queued.message.payload.size();
    if (!events_.push(std::move(queued), bytes)) {
        fault_ = Fault::queue;
        failed_ = true;
    }
}

}  // namespace tcp_lock
