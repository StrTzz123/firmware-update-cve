#!/bin/bash
# B11-22: expand the two vendor-modified SquashFS 3.1 images ("qshs" magic, LZMA-alone blocks) with the
# server's unsquashfs. qshs_lzma.c interposes zlib uncompress(): blocks that are not zlib (no 0x78 lead byte)
# are decoded as LZMA-alone. Only the 4-byte magic of a scratch copy is patched to "sqsh".
# usage: unpack_qshs.sh <workdir>/x/rootfs     (writes rootfs/sqfs and rootfs/modsqfs)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOTFS=$(cd "$1" && pwd)
WORK=$(cd "$ROOTFS/.." && pwd)
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
cc -O2 -fPIC -shared "$HERE/qshs_lzma.c" -llzma -lz -o "$WORK/qshs_lzma.so"
cd "$WORK"
for f in sqfs modsqfs; do
  test "$(head -c 4 "$ROOTFS/$f.img")" = qshs
  (printf 'sqsh'; tail -c +5 "$ROOTFS/$f.img") >"$f.alt"
  unsquashfs -s "$f.alt" | grep -E 'valid|Block size|Number of inodes'
  LD_PRELOAD="$WORK/qshs_lzma.so" unsquashfs -processors 2 -no-progress -f -d "$ROOTFS/$f" "$f.alt" | grep -E 'created|FATAL|failed'
  rm -f "$f.alt"
done
