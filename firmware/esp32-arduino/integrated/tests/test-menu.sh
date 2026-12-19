#!/bin/sh
set -eu
suite_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mbed_root=${MBEDTLS_ROOT:-${IDF_PATH:-}/components/mbedtls/mbedtls}
cjson_root=${CJSON_ROOT:-${IDF_PATH:-}/components/json/cJSON}
keypad_root=${KEYPAD_ROOT:-$suite_dir/../build/vendor/keypad/src}
transport_dir=$suite_dir/../../transport-probe/main
for source in "$mbed_root/library/sha256.c" "$cjson_root/cJSON.c" "$keypad_root/Keypad.cpp"; do
    if [ ! -f "$source" ]; then echo "Missing pinned test dependency: $source" >&2; exit 1; fi
done
test_dir=$(mktemp -d "${TMPDIR:-/tmp}/tcp-lock-menu.XXXXXX")
trap 'rm -rf "$test_dir"' EXIT HUP INT TERM
cat > "$test_dir/test_config.h" <<'CONFIG'
#define MBEDTLS_SHA256_C
#define MBEDTLS_PLATFORM_C
CONFIG
for unit in sha256 platform_util; do
    "${CC:-cc}" -std=c11 -O2 -DMBEDTLS_CONFIG_FILE='"test_config.h"' \
        -I"$test_dir" -I"$mbed_root/include" -I"$mbed_root/library" \
        -c "$mbed_root/library/$unit.c" -o "$test_dir/$unit.o"
done
"${CC:-cc}" -std=c11 -O2 -I"$cjson_root" -c "$cjson_root/cJSON.c" -o "$test_dir/cjson.o"
"${CXX:-c++}" -std=c++20 -O2 -Wall -Wextra -Werror -pedantic \
    -DMBEDTLS_CONFIG_FILE='"test_config.h"' -I"$test_dir" -I"$suite_dir/host" \
    -I"$mbed_root/include" -I"$cjson_root" -I"$transport_dir" \
    "$suite_dir/menu_test.cpp" "$transport_dir/iot_clock.cpp" \
    "$test_dir/sha256.o" "$test_dir/platform_util.o" "$test_dir/cjson.o" -o "$test_dir/menu_test"
for scenario in menus shortcuts invalid queue storage alerts access; do "$test_dir/menu_test" "$scenario"; done
"${CXX:-c++}" -std=c++20 -O2 -Wall -Wextra -Werror -pedantic \
    -I"$suite_dir/host" -I"$suite_dir/../main" -I"$keypad_root" \
    "$suite_dir/key_events_test.cpp" "$keypad_root/Keypad.cpp" "$keypad_root/Key.cpp" -o "$test_dir/key_events_test"
"$test_dir/key_events_test"
