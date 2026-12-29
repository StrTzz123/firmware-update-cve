#!/usr/bin/env bash
set -euo pipefail
d=$1
mode=$2
touch "$d/b14-lab"
"$PY" - "$W/rootfs/etc/init.sh" "$d/etc/init.sh" "$mode" <<'PY'
from pathlib import Path
import sys
src,dst,mode=sys.argv[1:]
s=Path(src).read_bytes()
a=s.index(b'fs_mount "jffs2"')
b=s.index(b'if test -e /webs.tar',a)
s=s[:a]+b'echo "[B14-29] volatile /mnt/flash instead of NOR"\nmount -t tmpfs tmpfs /mnt/flash || exit 1\n\n'+s[b:]
a=s.index(b'if [ -L /sys/class/block/mmcblk0p1 ]')
b=s.index(b'#/nos &',a)
s=s[:a]+b'echo "[B14-29] volatile /mnt/mmc instead of eMMC"\nmount -t tmpfs tmpfs /mnt/mmc || exit 1\n'+s[b:]
Path(dst).write_bytes(s)
PY
chmod 0755 "$d/etc/init.sh"
diff -u --label firmware/etc/init.sh --label "$mode/etc/init.sh" "$W/rootfs/etc/init.sh" "$d/etc/init.sh" >"$O/$mode.diff" || test $? -eq 1
