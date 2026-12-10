#!/usr/bin/env bash
# Run inside the pinned ESP-IDF Docker image with esp32-arduino mounted read/write.
set -eo pipefail

fw=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
artifact=${1:-artifacts-$(date -u +%Y%m%dT%H%M%SZ)}
if [[ ! $artifact =~ ^[[:alnum:]][[:alnum:]_-]*$ || $# -gt 1 ]]; then
    echo 'Provide one unused artifact directory name with letters, digits, hyphens, or underscores.' >&2
    exit 2
fi
if [[ ! -d $fw/transport-probe/managed_components || ! -d $fw/integrated/build/vendor ]]; then
    echo 'Populate the pinned transport-probe components and verified Arduino library cache first.' >&2
    exit 2
fi

source "${IDF_PATH:-/opt/esp/idf}/export.sh"
set -u

out="$fw/integrated/build/$artifact"
mkdir -- "$out"
stage=$(mktemp -d -t tcp-lock-idf.XXXXXXXX)
mkdir -p "$stage/transport-probe" "$stage/integrated/build"
cp -R "$fw/transport-probe/main" "$stage/transport-probe/"
cp -R "$fw/integrated/main" "$fw/integrated/CMakeLists.txt" \
    "$fw/integrated/sdkconfig.defaults" "$fw/integrated/partitions.csv" "$stage/integrated/"
cp -R "$fw/transport-probe/managed_components" "$stage/integrated/"
cp -R "$fw/integrated/build/vendor" "$stage/integrated/build/"
cp "$fw/transport-probe/dependencies.lock" "$stage/integrated/dependencies.lock"

cd "$stage/integrated"
if ! idf.py -D IDF_TARGET=esp32 -D SDKCONFIG="$PWD/build/sdkconfig.integrated" build >"$out/build.log" 2>&1; then
    tail -n 50 "$out/build.log" >&2
    exit 1
fi
idf.py size >"$out/size.txt"
idf.py size-components >"$out/components.txt"
cmp "$fw/transport-probe/dependencies.lock" dependencies.lock
python "$IDF_PATH/components/partition_table/gen_esp32part.py" \
    build/partition_table/partition-table.bin >"$out/partitions.decoded.txt"
cp build/tcp_lock_integrated.elf build/tcp_lock_integrated.bin build/bootloader/bootloader.bin \
    build/partition_table/partition-table.bin build/flasher_args.json "$out/"
cd "$out"
sha256sum bootloader.bin partition-table.bin tcp_lock_integrated.bin tcp_lock_integrated.elf >SHA256SUMS
sha256sum -c SHA256SUMS
