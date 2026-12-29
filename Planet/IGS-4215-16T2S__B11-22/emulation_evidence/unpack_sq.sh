#!/bin/bash
set -eu
cc -O2 -fPIC -shared "$O/qshs_lzma.c" -llzma -lz -o "$W/qshs_lzma.so"
cd "$W"
for f in sqfs modsqfs; do
  test "$(head -c 4 "rootfs/$f.img")" = qshs
  (printf 'sqsh'; tail -c +5 "rootfs/$f.img") >"$f.alt"
  unsquashfs -s "$f.alt"
  LD_PRELOAD="$W/qshs_lzma.so" unsquashfs -processors 2 -no-progress -f -d "rootfs/$f" "$f.alt"
done
