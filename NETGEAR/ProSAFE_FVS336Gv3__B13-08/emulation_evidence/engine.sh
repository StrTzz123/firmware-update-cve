#!/bin/bash
set -euo pipefail
/usr/bin/clang --target=mips64-linux-gnuabin32 -mabi=n32 -march=mips64r2 -msoft-float -fPIC -ffreestanding -O2 -c out/engine.c -o _work/engine.o
/usr/bin/ld.lld -m elf32btsmipn32 -shared --hash-style=sysv -o _work/engine.so _work/engine.o
bash out/no-accelerator.sh pfrm2.0/lib/libocteon.so=_work/engine.so "$@"
