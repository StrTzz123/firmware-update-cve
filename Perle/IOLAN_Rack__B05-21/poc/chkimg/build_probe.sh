#!/bin/bash
# Build poc/chkimg/probe_relinfo.c (see chkimg.c for the design).  usage: build_probe.sh <rootfs> <outdir>
set -euo pipefail
rootfs=${1:?rootfs}; out=${2:?outdir}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out"
clang --target=armv7a-linux-gnueabihf -mcpu=cortex-a15 -mthumb -O1 -ffreestanding -fno-builtin \
      -fno-stack-protector -nostdlib -c "$here/probe_relinfo.c" -o "$out/probe_relinfo.o"
ld.lld -m armelf_linux_eabi --dynamic-linker /lib/ld-linux-armhf.so.3 --hash-style=both --export-dynamic \
       -o "$out/probe_relinfo" "$out/probe_relinfo.o" "$rootfs/lib/libglobals.so" "$rootfs/lib/libc.so.6" -e _start
