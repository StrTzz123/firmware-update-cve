#!/bin/bash
set -euo pipefail
cp "$w/rootfs/lib/libshared.so" "$w/libshared-vendor.so"
clang --target=mips-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -fPIC -ffreestanding -fno-builtin -O2 -c out/nvram-api.c -o "$w/kv.o"
ld.lld -m elf32btsmip -shared --hash-style=sysv -soname libshared.so -z max-page-size=4096 -z separate-loadable-segments "$w/kv.o" --no-as-needed -L"$w" -l:libshared-vendor.so -o "$w/libshared.so"
readelf -d "$w/libshared.so" | grep NEEDED
