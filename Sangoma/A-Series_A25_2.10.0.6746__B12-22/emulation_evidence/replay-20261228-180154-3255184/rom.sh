#!/usr/bin/env bash
set -eu
name=$1
shift
clang -target mips-linux-gnu -march=mips32 -EB "$@" -c "$O/refill.S" -o "$W/$name.o"
llvm-objcopy --only-section=.text -O binary "$W/$name.o" "$W/$name.bin"
