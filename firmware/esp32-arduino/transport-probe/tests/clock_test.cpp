#include "iot_clock.h"
#include "iot_buffer.h"
#include "iot_wire.h"

#include <cstdlib>
#include <iostream>
#include <string_view>

using tcp_lock::Clock;
using tcp_lock::parse_wire_utc;
using tcp_lock::valid_wire_uuid;

constexpr std::string_view session = "01234567-89ab-4def-8123-456789abcdef";
constexpr std::string_view nonce = "11234567-89ab-4def-8123-456789abcdef";
constexpr std::int64_t utc = 1'797'000'000'123'456;
constexpr std::int64_t started = 1'000'000;

void require(bool condition, const char* label) {
    if (!condition) {
        std::cerr << "FAIL " << label << '\n';
        std::exit(1);
    }
    std::cout << "PASS " << label << '\n';
}

int main() {
    require(valid_wire_uuid(session) && valid_wire_uuid("01234567-89AB-4DEF-8123-456789ABCDEF") &&
            !valid_wire_uuid("01234567-89ab-4def-8123-456789abcdeg") && !valid_wire_uuid("invalid"),
            "UUID syntax");
    require(parse_wire_utc("2000-01-01T00:00:00Z") == 946'684'800'000'000 &&
            parse_wire_utc("2000-01-01T00:00:00.123456+00:00") == 946'684'800'123'456,
            "UTC formats and microseconds");
    require(parse_wire_utc("2000-02-29T00:00:00.4Z") == 951'782'400'400'000 &&
            !parse_wire_utc("2001-02-29T00:00:00Z"), "Gregorian leap day");
    require(!parse_wire_utc("2026-12-07T05:00:00.1234567Z") && !parse_wire_utc("2026-12-07T05:00:00+07:00") &&
            !parse_wire_utc("2026-12-07T24:00:00Z") && !parse_wire_utc("2026-12-07T05:00:00"),
            "invalid timestamp rejected");

    Clock clock;
    require(!clock.estimate(started) && !clock.accept_verified(session, nonce, utc, started), "fresh boot");
    require(!clock.begin("invalid", nonce, started) && !clock.begin(session, nonce, -1), "invalid challenge inputs");
    if (!clock.begin(session, nonce, started)) return 1;
    require(!clock.accept_verified(nonce, nonce, utc, started + 1), "wrong session");
    require(!clock.accept_verified(session, session, utc, started + 1), "wrong nonce");
    require(!clock.accept_verified(session, nonce, 0, started + 1), "unsupported UTC");
    require(!clock.accept_verified(session, nonce, utc, started - 1), "monotonic regression");
    require(!clock.accept_verified(session, nonce, utc, started + 2'000'000), "late response");

    const auto receive_at = started + 400'001;
    if (!clock.begin(session, nonce, started) || !clock.accept_verified(session, nonce, utc, receive_at)) return 1;
    const auto at_receive = clock.estimate(receive_at);
    const auto later = clock.estimate(receive_at + 10'000);
    require(at_receive && at_receive->utc_us == utc + 200'000 && at_receive->uncertainty_us >= 200'001 &&
            later && later->utc_us == at_receive->utc_us + 10'000 &&
            later->uncertainty_us >= at_receive->uncertainty_us, "UTC estimate and uncertainty");
    require(!clock.accept_verified(session, nonce, utc, receive_at + 1), "duplicate response");
    require(!clock.estimate(receive_at - 1) && !clock.estimate(receive_at + 120'000'000), "expired trust");
    clock.invalidate();
    require(!clock.estimate(receive_at) && !clock.accept_verified(session, nonce, utc, receive_at), "disconnect");
    require(clock.begin(nonce, session, receive_at) && !clock.accept_verified(session, nonce, utc, receive_at),
            "no replay after reconnect");

    using Buffer = tcp_lock::FragmentBuffer<8>;
    Buffer buffer;
    require(buffer.append(0, 7, "{\"x") == Buffer::Result::partial && buffer.message().empty() &&
            buffer.append(3, 7, "\":1}") == Buffer::Result::complete && buffer.message() == "{\"x\":1}",
            "fragment reassembly at exact total");
    require(buffer.append(0, 9, "{}") == Buffer::Result::rejected && buffer.message().empty(),
            "oversized packet");
    require(buffer.append(0, 4, "{") == Buffer::Result::partial &&
            buffer.append(2, 4, "x}") == Buffer::Result::rejected && buffer.message().empty(),
            "noncontiguous fragment");
    require(buffer.append(0, 4, "{") == Buffer::Result::partial &&
            buffer.append(1, 5, "abc}") == Buffer::Result::rejected &&
            buffer.append(1, 4, "ab}") == Buffer::Result::rejected, "fragment total mismatch clears state");
    tcp_lock::BoundedQueue<int, 2> queue;
    int item = 0;
    require(queue.push(1) && queue.push(2) && !queue.push(3) &&
            queue.pop(item) && item == 1 && queue.push(3) &&
            queue.pop(item) && item == 2 && queue.pop(item) && item == 3 && !queue.pop(item),
            "queue full drops new entry and preserves FIFO");
    if (!queue.push(7)) return 1;
    queue.clear();
    require(!queue.pop(item), "disconnect clears mailbox");

    constexpr auto key = "tcp-lock-public-test-vector";
    const auto canonical = tcp_lock::canonical_unsigned(
        u8R"({"schema_version":1,"nested":{"nhãn":"Cửa phòng thử","items":[null,false,3],"active":true},"device_id":"ESP32-001","timestamp":"2026-12-07T05:00:00.123456+00:00","connection_id":"01234567-89ab-4def-8123-456789abcdef","signature":"ignored"})");
    require(canonical && *canonical ==
        u8R"({"connection_id":"01234567-89ab-4def-8123-456789abcdef","device_id":"ESP32-001","nested":{"active":true,"items":[null,false,3],"nhãn":"Cửa phòng thử"},"schema_version":1,"timestamp":"2026-12-07T05:00:00.123456+00:00"})",
        "Python canonical JSON byte parity");
    require(tcp_lock::hmac_hex(*canonical, key) ==
        "2a68a8abd29fb1840d08704c1477c29e95eda5ca1a83432f42af35500cb18678", "Python HMAC vector");
    require(!tcp_lock::canonical_unsigned(R"({"x":1,"x":2})") &&
            !tcp_lock::canonical_unsigned(R"({"x":1.0})") &&
            !tcp_lock::canonical_unsigned("{\"x\":\"\xc0\x80\"}"), "duplicate key, non-integer and invalid UTF-8");
    require(!tcp_lock::clock_request("ESP32/other", session, nonce) &&
            tcp_lock::clock_request("ESP32-001", session, nonce) ==
            R"({"connection_id":"01234567-89ab-4def-8123-456789abcdef","device_id":"ESP32-001","nonce":"11234567-89ab-4def-8123-456789abcdef","schema_version":1})",
            "clock request envelope before UTC");

    constexpr std::string_view date = "2026-12-07T05:00:00.123456+00:00";
    std::string clock_body = *tcp_lock::clock_request("ESP32-001", session, nonce);
    clock_body.pop_back();
    clock_body += ",\"timestamp\":\"" + std::string(date) + "\"}";
    const auto sig = tcp_lock::hmac_hex(clock_body, key);
    if (!sig) return 1;
    clock_body.pop_back();
    clock_body += ",\"signature\":\"" + *sig + "\"}";
    require(tcp_lock::verified_clock_utc(clock_body, "ESP32-001", session, nonce, key) == parse_wire_utc(date),
            "valid signed clock response");
    require(!tcp_lock::verified_clock_utc(clock_body, "ESP32-002", session, nonce, key) &&
            !tcp_lock::verified_clock_utc(clock_body, "ESP32-001", nonce, nonce, key) &&
            !tcp_lock::verified_clock_utc(clock_body, "ESP32-001", session, session, key),
            "wire rejects wrong device, session and nonce");
    require(!tcp_lock::verified_clock_utc(clock_body, "ESP32-001", session, nonce, "public wrong key"),
            "wire rejects wrong HMAC");
    require(tcp_lock::envelope_utc(clock_body, "ESP32-001", session) == parse_wire_utc(date) &&
            !tcp_lock::envelope_utc(clock_body, "ESP32-001", nonce), "session-bound timestamped envelope");
    constexpr auto grant = R"({"result":"GRANTED","request_id":"01234567-89ab-4def-8123-456789abcdef","expires_at":"2026-12-07T05:00:00.123456+00:00"})";
    require(tcp_lock::valid_downlink(grant, "access/response", *parse_wire_utc(date) - 1) &&
            !tcp_lock::valid_downlink(grant, "access/response", *parse_wire_utc(date)) &&
            !tcp_lock::valid_downlink(R"({"kind":"REMOTE_UNLOCK"})", "command", 0),
            "missing command identifiers and expiry boundary rejected");
}
