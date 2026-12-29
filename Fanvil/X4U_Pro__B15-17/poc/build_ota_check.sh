#!/bin/sh
# Cross-build the freestanding ARM harness that calls the firmware's own /lib/libota.so (run on the analysis host).
# usage: sh build_ota_check.sh <unpacked rootfs dir> <out binary>
set -e
clang --target=armv7-linux-gnueabihf -fuse-ld=lld -marm -nostdlib -fno-stack-protector -fno-builtin -O1 \
      -Wl,--hash-style=sysv -Wl,-z,norelro -Wl,--dynamic-linker=/lib/ld-linux-armhf.so.3 \
      -L"$1/lib" -lota -o "$2" "$(dirname "$0")/ota_check.c"
# run:  qemu-arm -L <rootfs dir> <out binary> <image.z>   (see run_l2.sh)
