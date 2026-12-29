#!/bin/sh
# Cross-build the freestanding ARM harnesses that call the firmware's own /lib/libota.so (run on the analysis host).
# usage: sh build_ota_check.sh <unpacked rootfs dir> <out binary>
#   <out binary>        ota_check.c only: vendor libota.so exactly as shipped
#   <out binary>_flash  + ota_flash_standin.c: stand-in for the two NAND partition-geometry queries (see that file)
set -e
FLAGS="--target=armv7-linux-gnueabihf -fuse-ld=lld -marm -nostdlib -fno-stack-protector -fno-builtin -O1 \
      -Wl,--hash-style=sysv -Wl,-z,norelro -Wl,--dynamic-linker=/lib/ld-uClibc.so.0 -L$1/lib -lota -l:libuClibc-1.0.31.so"
# shellcheck disable=SC2086
clang $FLAGS -o "$2" "$(dirname "$0")/ota_check.c"
# shellcheck disable=SC2086
clang $FLAGS -Wl,--export-dynamic -o "${2}_flash" "$(dirname "$0")/ota_check.c" "$(dirname "$0")/ota_flash_standin.c"
# run:  qemu-arm -L <rootfs dir> <out binary> <image.z>...   (see run_l2.sh)
