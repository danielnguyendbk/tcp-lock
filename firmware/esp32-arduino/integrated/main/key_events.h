#pragma once
#include <Keypad.h>

namespace tcp_lock::integrated {
// getKey() only returns key[0]. A new '#' can be key[1] while the previous
// digit is still down. Consume each fresh PRESSED event, never HOLD/release.
template <class Emit> void poll_pressed_keys(Keypad &matrix, Emit emit) {
    if (!matrix.getKeys())
        return;
    for (const auto &key : matrix.key)
        if (key.stateChanged && key.kstate == PRESSED && key.kchar != NO_KEY)
            emit(key.kchar);
}
} // namespace tcp_lock::integrated
