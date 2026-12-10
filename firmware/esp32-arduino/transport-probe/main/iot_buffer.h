#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <limits>
#include <string_view>
#include <utility>

namespace tcp_lock {

// One owner assembles one MQTT PUBLISH at a time.
template <std::size_t Capacity>
class FragmentBuffer {
public:
    enum class Result { partial, complete, rejected };

    Result append(std::size_t offset, std::size_t total, std::string_view data, int packet_id = 0) {
        if (offset == 0) {
            reset();
            expected_ = total;
            packet_id_ = packet_id;
        }
        if (total == 0 || total > Capacity || total != expected_ || offset != used_ || packet_id != packet_id_ ||
            data.empty() || offset >= total || data.size() > total - offset) {
            reset();
            return Result::rejected;
        }
        std::copy(data.begin(), data.end(), buffer_.begin() + offset);
        used_ += data.size();
        return used_ == expected_ ? Result::complete : Result::partial;
    }

    std::string_view message() const {
        return used_ == expected_ ? std::string_view(buffer_.data(), used_) : std::string_view{};
    }

    void reset() { used_ = expected_ = 0; }

private:
    std::array<char, Capacity> buffer_{};
    std::size_t used_ = 0;
    std::size_t expected_ = 0;
    int packet_id_ = 0;
};

// Caller serializes access when passing messages between tasks.
template <typename Value, std::size_t Capacity, std::size_t ByteLimit = std::numeric_limits<std::size_t>::max()>
class BoundedQueue {
    static_assert(Capacity > 0);

public:
    bool push(Value value, std::size_t bytes = 0) {
        if (size_ == Capacity || bytes > ByteLimit - bytes_) return false;
        const auto slot = (start_ + size_) % Capacity;
        values_[slot] = std::move(value);
        weights_[slot] = bytes;
        bytes_ += bytes;
        ++size_;
        return true;
    }

    bool pop(Value& value) {
        if (size_ == 0) return false;
        value = std::move(values_[start_]);
        values_[start_] = Value{};
        bytes_ -= weights_[start_];
        start_ = (start_ + 1) % Capacity;
        --size_;
        return true;
    }

    void clear() {
        values_ = {};
        start_ = size_ = bytes_ = 0;
    }

private:
    std::array<Value, Capacity> values_{};
    std::array<std::size_t, Capacity> weights_{};
    std::size_t start_ = 0;
    std::size_t size_ = 0;
    std::size_t bytes_ = 0;
};

}  // namespace tcp_lock
