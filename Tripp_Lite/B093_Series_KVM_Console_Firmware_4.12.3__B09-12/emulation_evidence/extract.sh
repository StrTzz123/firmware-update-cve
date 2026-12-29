#!/usr/bin/env bash
set -eu
unzip sample.fw -d _work
F=_work/FW-2A45_B093_Series_FW_REV_D/b093-4.12.3.flash
unsquashfs -processors 3 -no-progress -o 8 -d _work/direct "$F" >"$O"/unsquashfs.log 2>&1 || printf 'exit=%d\n' "$?" >>"$O"/unsquashfs.log
dd if="$F" of=_work/rootfs.sqfs bs=1M iflag=skip_bytes,count_bytes skip=8 count=17194874 status=none
unsquashfs -processors 3 -no-progress -d _work/sliced _work/rootfs.sqfs >"$O"/unsquashfs-slice.log 2>&1 || printf 'exit=%d\n' "$?" >>"$O"/unsquashfs-slice.log
"$PY" - "$F" <<'PY'
import sys,struct
d=open(sys.argv[1],'rb').read()
size=struct.unpack_from('<Q',d,8+40)[0]
assert d[8:12]==b'hsqs' and size==0x1065f7a
# SquashFS offsets are relative to flash byte 0. Only relocate the superblock.
open('_work/abs.sqfs','wb').write(d[8:104]+bytes(8)+d[104:size])
PY
unsquashfs -processors 3 -no-progress -d _work/rootfs _work/abs.sqfs >"$O"/unsquashfs-abs.log 2>&1
