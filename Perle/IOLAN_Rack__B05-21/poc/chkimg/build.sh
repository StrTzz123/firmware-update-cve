#!/bin/bash
# Build the freestanding ARM harness that calls the vendor's checkCodeImage().
# usage: build.sh <extracted_rootfs> <outdir>
# Needs clang + ld.lld (host tools); no ARM sysroot is required: only write()/_exit() come from
# the vendor libc.so.6, everything else is the vendor libglobals.so (unchecked imports).
set -euo pipefail
rootfs=${1:?rootfs}
out=${2:?outdir}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out"
clang --target=armv7a-linux-gnueabihf -mcpu=cortex-a15 -mthumb -O1 -ffreestanding -fno-builtin \
      -fno-stack-protector -nostdlib -c "$here/chkimg.c" -o "$out/chkimg.o"
ld.lld -m armelf_linux_eabi --dynamic-linker /lib/ld-linux-armhf.so.3 --hash-style=both --export-dynamic \
       -o "$out/chkimg" "$out/chkimg.o" "$rootfs/lib/libglobals.so" "$rootfs/lib/libc.so.6" -e _start
file "$out/chkimg" 2>/dev/null || true
readelf -h -W "$out/chkimg" | grep -E 'Class|Machine|Entry'
readelf -d -W "$out/chkimg" | grep -E 'NEEDED'
