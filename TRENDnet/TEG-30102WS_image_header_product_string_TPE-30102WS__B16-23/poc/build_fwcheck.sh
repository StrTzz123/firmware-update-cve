#!/usr/bin/env bash
# Build the LD_PRELOAD harness (poc/fwcheck_preload.c) for the firmware's own
# switch_app: MIPS32r2 little-endian, o32, soft-float (the vendor objects are
# built -msoft-float; a hard-float object is refused by the vendor ld.so), no libc.
#
# usage: build_fwcheck.sh <out.so> <image path as seen by the guest process>
set -euo pipefail
OUT=$1
IMG=$2
clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -fPIC -nostdlib -shared \
  -fuse-ld=lld -fno-stack-protector -fno-builtin -O1 -Wl,-build-id=none \
  -DIMG_PATH="\"$IMG\"" -o "$OUT" "$(dirname "$0")/fwcheck_preload.c"
file "$OUT" | sed 's/^/built: /'
