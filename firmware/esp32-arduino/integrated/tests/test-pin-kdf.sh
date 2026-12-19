#!/bin/sh
set -eu
# Uses the same mbedTLS 3.x software SHA implementation supplied by ESP-IDF.
mbed_root=${MBEDTLS_ROOT:-${IDF_PATH:-}/components/mbedtls/mbedtls}
if [ ! -f "$mbed_root/library/sha256.c" ]; then
    echo 'Set IDF_PATH or MBEDTLS_ROOT to the pinned ESP-IDF mbedTLS checkout.' >&2
    exit 1
fi
suite_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
test_dir=$(mktemp -d "${TMPDIR:-/tmp}/tcp-lock-pin-kdf.XXXXXX")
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
"${CXX:-c++}" -std=c++20 -O2 -Wall -Wextra -Werror -pedantic \
    -DMBEDTLS_CONFIG_FILE='"test_config.h"' -I"$test_dir" \
    -I"$mbed_root/include" -I"$suite_dir/../main" \
    "$suite_dir/pin_kdf_test.cpp" "$test_dir/sha256.o" "$test_dir/platform_util.o" \
    -o "$test_dir/pin_kdf_test"
"$test_dir/pin_kdf_test"
