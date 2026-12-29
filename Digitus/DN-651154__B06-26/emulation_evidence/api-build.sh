#!/bin/bash
set -euo pipefail
clang --target=mips-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -fPIC -ffreestanding -fno-builtin -O2 -c out/nvram-api.c -o "$w/kv.o"
ld.lld -m elf32btsmip -shared --hash-style=sysv -soname nvram-ram.so "$w/kv.o" -o "$w/nvram-ram.so"
file "$w/nvram-ram.so"
