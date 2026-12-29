#!/bin/sh
# Cross-build the hosted ARM harness that runs the firmware's complete update entry point (run on the analysis host).
# usage: sh build_ota_full.sh <unpacked rootfs dir> <out binary>
set -e
clang --target=armv7-linux-gnueabihf -fuse-ld=lld -marm -nostdlib -fno-stack-protector -fno-builtin -O1 \
      -Wl,--hash-style=sysv -Wl,-z,norelro -Wl,--export-dynamic \
      -Wl,--dynamic-linker=/lib/ld-uClibc.so.0 \
      -L"$1/lib" -l:libc.so.0 -lota -o "$2" "$(dirname "$0")/ota_full.c"
# run: see run_l2_full.sh (bwrap binds the stand-in flash files onto /dev/mtdN, then qemu-arm -L <rootfs> <binary> <image>)
