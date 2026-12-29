#!/bin/bash
# Cross-build the ARM (soft-float, EABI5) harness fwcheck against the vendor libraries.
# Usage: build.sh <rootfs_dir> <out_dir>
set -euo pipefail
R=$1; OUT=$2
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"
clang --target=arm-linux-gnueabi -march=armv7-a -mfloat-abi=soft -nostdlib -fuse-ld=lld -O1 \
      -Wl,-dynamic-linker,/lib/ld-linux.so.3 -Wl,-e,_start -o "$OUT/fwcheck" "$HERE/fwcheck.c" \
      "$R/lib/libc.so.6" "$R/lib/libz.so.1" "$R/usr/lib/libmw_base.so.0.4.186" "$R/usr/lib/libmw_firmware.so.0.4.161"
file "$OUT/fwcheck" | cut -c1-200
readelf -d "$OUT/fwcheck" | command grep -E 'NEEDED|Requesting'
