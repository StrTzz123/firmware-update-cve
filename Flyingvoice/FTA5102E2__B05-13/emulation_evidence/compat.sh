#!/bin/bash
set -euo pipefail
lab=_work/rootfs/lab
mkdir -p "$lab"/diag "$lab"/state
clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -mno-abicalls -fno-pic -c out/nic.S -o _work/nic.o
ld.lld -m elf32ltsmip -static -e _start _work/nic.o -o "$lab"/nic
diag="$HOME/datasets/ac1206/squashfs-root"
cp "$diag"/bin/busybox "$lab"/diag/netstat
cp -L "$diag"/lib/{ld-uClibc.so.0,libc.so.0,libcrypt.so.0,libm.so.0} "$lab"/diag/
if [[ -f out/nvram.c ]]; then
  clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -Os -fPIC -fno-builtin -ffreestanding -c out/nvram.c -o _work/nvram.o
  ld.lld -m elf32ltsmip -shared --hash-style=sysv -o "$lab"/nvram.so _work/nvram.o
fi
