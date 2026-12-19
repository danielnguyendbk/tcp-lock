#pragma once
#include <mbedtls/platform_util.h>
#include <mbedtls/sha256.h>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace tcp_lock::integrated {
// PBKDF2-HMAC-SHA256, one 32-byte block. Precompute the HMAC pads instead of
// reacquiring the ESP32 SHA peripheral four times per iteration. The supported
// clone API snapshots the hardware state into a software context on ESP32.
// Yield runs between iterations, with no peripheral or SHA engine held.
template <class Yield>
bool derive_pin(const unsigned char *pin, size_t pin_size, const unsigned char *salt,
                size_t salt_size, unsigned rounds, unsigned char (&output)[32], Yield yield) {
    std::memset(output, 0, sizeof(output));
    if (!pin || pin_size > 64 || !salt || !rounds)
        return false;
    struct Workspace {
        mbedtls_sha256_context seed, inner, outer, work;
        unsigned char pad[64]{}, u[32]{};
        Workspace() {
            mbedtls_sha256_init(&seed);
            mbedtls_sha256_init(&inner);
            mbedtls_sha256_init(&outer);
            mbedtls_sha256_init(&work);
        }
        ~Workspace() {
            mbedtls_sha256_free(&seed);
            mbedtls_sha256_free(&inner);
            mbedtls_sha256_free(&outer);
            mbedtls_sha256_free(&work);
            mbedtls_platform_zeroize(pad, sizeof(pad));
            mbedtls_platform_zeroize(u, sizeof(u));
        }
    } w;
    const auto prepare = [&](unsigned char byte, mbedtls_sha256_context &dest) {
        std::memset(w.pad, byte, sizeof(w.pad));
        for (size_t i = 0; i < pin_size; ++i)
            w.pad[i] ^= pin[i];
        if (mbedtls_sha256_starts(&w.seed, 0) ||
            mbedtls_sha256_update(&w.seed, w.pad, sizeof(w.pad)))
            return false;
        mbedtls_sha256_clone(&dest, &w.seed);
        // Release the hardware engine before yielding or starting the next pad.
        mbedtls_sha256_free(&w.seed);
        mbedtls_sha256_init(&w.seed);
        return true;
    };
    if (!prepare(0x36, w.inner) || !prepare(0x5c, w.outer))
        return false;
    const unsigned char block[4]{0, 0, 0, 1};
    for (unsigned iteration = 0; iteration < rounds; ++iteration) {
        mbedtls_sha256_clone(&w.work, &w.inner);
        bool ok = iteration ? mbedtls_sha256_update(&w.work, w.u, sizeof(w.u)) == 0
                            : mbedtls_sha256_update(&w.work, salt, salt_size) == 0 &&
                                  mbedtls_sha256_update(&w.work, block, sizeof(block)) == 0;
        ok = ok && mbedtls_sha256_finish(&w.work, w.u) == 0;
        // Both saved contexts are software snapshots on ESP32. Cloning can
        // overwrite work directly; repeated free/init would securely erase
        // hundreds of bytes per round without releasing any owned resource.
        if (ok) {
            mbedtls_sha256_clone(&w.work, &w.outer);
            ok = mbedtls_sha256_update(&w.work, w.u, sizeof(w.u)) == 0 &&
                 mbedtls_sha256_finish(&w.work, w.u) == 0;
        }
        if (!ok) {
            mbedtls_platform_zeroize(output, sizeof(output));
            return false;
        }
        for (size_t i = 0; i < sizeof(output); ++i)
            output[i] ^= w.u[i];
        if ((iteration + 1) % 1024 == 0 && !yield()) {
            mbedtls_platform_zeroize(output, sizeof(output));
            return false;
        }
    }
    return true;
}
inline bool pin_kdf_selftest() {
    const unsigned char pin[] = "password", salt[] = "salt";
    const unsigned char expected[32]{
        0xae, 0x4d, 0x0c, 0x95, 0xaf, 0x6b, 0x46, 0xd3,
        0x2d, 0x0a, 0xdf, 0xf9, 0x28, 0xf0, 0x6d, 0xd0,
        0x2a, 0x30, 0x3f, 0x8e, 0xf3, 0xc2, 0x51, 0xdf,
        0xd6, 0xe2, 0xd8, 0x5a, 0x95, 0x47, 0x4c, 0x43};
    unsigned char output[32];
    const bool ok = derive_pin(pin, 8, salt, 4, 2, output, [] { return true; }) &&
                    std::memcmp(output, expected, sizeof(output)) == 0;
    mbedtls_platform_zeroize(output, sizeof(output));
    return ok;
}
} // namespace tcp_lock::integrated
