#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace tcp_lock::as608 {
struct Packet {
    std::array<uint8_t, 64> bytes{};
    size_t size = 0;
};

inline uint16_t word(const uint8_t* bytes) { return (bytes[0] << 8) | bytes[1]; }

inline uint16_t checksum(const uint8_t* bytes, size_t end) {
    uint16_t sum = 0;
    for (size_t i = 6; i < end; ++i) sum += bytes[i];
    return sum;
}

inline Packet command(const uint8_t* payload, size_t size) {
    Packet packet;
    if (size > packet.bytes.size() - 11) return packet;
    packet.bytes = {0xef, 0x01, 0xff, 0xff, 0xff, 0xff, 0x01, 0, static_cast<uint8_t>(size + 2)};
    for (size_t i = 0; i < size; ++i) packet.bytes[9 + i] = payload[i];
    const auto sum = checksum(packet.bytes.data(), 9 + size);
    packet.bytes[9 + size] = sum >> 8;
    packet.bytes[10 + size] = sum;
    packet.size = size + 11;
    return packet;
}

class Reply {
public:
    enum Result { More, Complete, Invalid };
    Result push(uint8_t byte) {
        if (packet_.size >= packet_.bytes.size()) return Invalid;
        packet_.bytes[packet_.size++] = byte;
        const auto* b = packet_.bytes.data();
        if (packet_.size == 9) {
            length_ = word(b + 7);
            if (b[0] != 0xef || b[1] != 1 || b[2] != 0xff || b[3] != 0xff ||
                b[4] != 0xff || b[5] != 0xff || b[6] != 7 || length_ < 3 ||
                length_ > packet_.bytes.size() - 9) return Invalid;
        }
        if (!length_ || packet_.size < 9 + length_) return More;
        const size_t end = packet_.size - 2;
        return checksum(b, end) == word(b + end) ? Complete : Invalid;
    }

    const uint8_t* payload() const { return packet_.bytes.data() + 9; }
    size_t size() const { return length_ >= 2 ? length_ - 2 : 0; }

private:
    Packet packet_;
    size_t length_ = 0;
};
}
