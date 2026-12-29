#!/bin/bash
set -euo pipefail
cd "$B"
R="$B/_work/ram"
clang --target=arm-linux-gnueabi -march=armv7-a -mfloat-abi=soft -O2 -ffreestanding -fno-stack-protector -nostdlib -fuse-ld=lld -Wl,-e,_start -Wl,--dynamic-linker=/lib/ld-linux.so.3 -o "$R/bin/labpty" out/pty.c "$R/lib/arm-linux-gnueabi/libc.so.6"
file "$R/bin/labpty"
sed '/^echo .*START COMPAT/i /bin/labpty \&\nsleep 1\nls -l /dev/ttyS* /dev/rs485' out/guest-compat.sh > "$R/init"
chmod 755 "$R/init"
( cd "$R" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1n > "$B/_work/initramfs.cpio.gz" )
sha256sum _work/initramfs.cpio.gz

