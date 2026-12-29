#!/usr/bin/env bash
set -eu
ulimit -c 0
qemu-system-arm -version | grep -q 'version 10.2.1 ' || { echo "This board helper was built for QEMU 10.2.1"; exit 1; }
test "$(uname -m)" = x86_64
gcc -Wall -Wextra -Wno-unused-parameter -fPIC -O2 -shared -o _work/release.so out/release.c
clang -target armv7-none-eabi -march=armv7-a -c out/rom.S -o _work/rom.o
llvm-objcopy -O binary -j .text _work/rom.o _work/rom.bin
