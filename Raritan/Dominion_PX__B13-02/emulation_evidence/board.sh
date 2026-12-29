#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B13-02"
B=$PWD
export TMPDIR="$B/_work/tmp" HOME="$B/_work" PATH="$B/_work/flex/usr/bin:/usr/bin:/bin" XDG_CACHE_HOME="$B/_work/cache" XDG_CONFIG_HOME="$B/_work/config" PYTHONDONTWRITEBYTECODE=1
export ARCH=arm LLVM=1 KBUILD_BUILD_USER=lab KBUILD_BUILD_HOST=virt KBUILD_BUILD_TIMESTAMP='Mon Dec 28 14:00:00 UTC 2026'
cd "$B/_work/linux-6.6.166"
cp "$B/out/board.c" drivers/char/lab_board.c
grep -q 'obj-y += lab_board.o' drivers/char/Makefile || echo 'obj-y += lab_board.o' >>drivers/char/Makefile
make -j8 zImage
sha256sum arch/arm/boot/zImage
