#!/bin/bash
set -eu
source "$HOME/lab_runs/B10-04/out/replay-20261229-042136-2632426/env.sh"
clang --target=mipsel-linux-gnu -march=mips32 -mabi=32 -fPIC -G0 -O2 -fno-stack-protector -ffreestanding -fno-builtin -c "$O/devices.c" -o "$W/devices.o"
ld.lld -shared -m elf32ltsmip --hash-style=sysv -soname labdev.so -o "$W/labdev.so" "$W/devices.o"
file "$W/labdev.so"
clang --target=mipsel-linux-gnu -march=mips32 -mabi=32 -fPIC -G0 -O2 -fno-stack-protector -ffreestanding -fno-builtin -DIDLE_RESET -c "$O/devices.c" -o "$W/idle.o"
ld.lld -shared -m elf32ltsmip --hash-style=sysv -soname labdev.so -o "$W/idle.so" "$W/idle.o"
clang --target=mipsel-linux-gnu -march=mips32 -mabi=32 -fPIC -G0 -O2 -fno-stack-protector -ffreestanding -fno-builtin -DIDLE_RESET -DIDLE_KEYS -c "$O/devices.c" -o "$W/keys.o"
ld.lld -shared -m elf32ltsmip --hash-style=sysv -soname labdev.so -o "$W/keys.so" "$W/keys.o"
