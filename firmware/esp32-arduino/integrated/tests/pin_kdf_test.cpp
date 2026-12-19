#include "pin_kdf.h"
#include <cassert>
#include <iostream>
#include <string>
using tcp_lock::integrated::derive_pin;
std::string hex(const unsigned char (&bytes)[32]) {
    const char *digits = "0123456789abcdef";
    std::string s;
    for (auto byte : bytes) { s += digits[byte >> 4]; s += digits[byte & 15]; }
    return s;
}
int main() {
    assert(tcp_lock::integrated::pin_kdf_selftest());
    const auto check = [](const std::string &pin, const std::string &salt, unsigned rounds, const char *expected) {
        unsigned char output[32];
        unsigned yields = 0;
        assert(derive_pin(reinterpret_cast<const unsigned char *>(pin.data()), pin.size(),
                          reinterpret_cast<const unsigned char *>(salt.data()), salt.size(), rounds,
                          output, [&] { ++yields; return true; }));
        assert(hex(output) == expected);
        assert(yields == rounds / 1024);
    };
    // Independent hashlib.pbkdf2_hmac vectors, including the deployed PIN format/round count.
    check("password", "salt", 1, "120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b");
    check("password", "salt", 2, "ae4d0c95af6b46d32d0adff928f06dd02a303f8ef3c251dfd6e2d85a95474c43");
    check("123456", "0123456789abcdef0123456789abcdef", 100000,
          "badae0a41dfba97e3db8793c8bfbbce3f4a6bb2ddeab15d47aee072b7f4890fd");
    check("12345678", "", 4096, "41e603e9de4a753efbe9c021b680a6da13a59d33fcbf2858fc9baec3f809530c");
    check(std::string("pass\0word", 9), std::string("sa\0lt", 5), 4096,
          "89b69d0516f829893c696226650a86878c029ac13ee276509d5ae58b6466a724");
    unsigned char output[32];
    const unsigned char p[] = "123456", s[] = "salt";
    int calls = 0;
    assert(!derive_pin(p, 6, s, 4, 100000, output, [&] { ++calls; return false; }));
    assert(calls == 1);
    assert(hex(output) == std::string(64, '0'));
    assert(!derive_pin(p, 6, s, 4, 0, output, [] { return true; }));
    assert(hex(output) == std::string(64, '0'));
    assert(!derive_pin(p, 65, s, 4, 1, output, [] { return true; }));
    std::cout << "PASS 5 PBKDF2 vectors, deployed 100000 rounds, yielding, cancellation, invalid input\n";
}
