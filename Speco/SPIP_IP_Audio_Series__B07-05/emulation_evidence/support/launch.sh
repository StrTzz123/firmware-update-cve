#!/usr/bin/env bash
set -euo pipefail
mode=$1
case "$mode" in
   control|storage|ui-only) run="$OUT/$mode" ;;
   vendor) run="$OUT" ;;
   *) exit 2 ;;
esac
mkdir -p "$run"
stage="$WORK/guest-$mode"
mkdir "$stage"
mkdir -p "$stage"/{bin,dev,proc,sys,tmp,etc,lib,lab,usr/bin,usr/sbin,sbin,var}
cp -a "$WORK/rootfs" "$stage/app"
cp "$WORK/deb/bin/busybox" "$stage/bin/busybox"
ln -s busybox "$stage/bin/sh"
cp "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$stage/lab/"
cp "$SUPPORT/init" "$stage/init"
echo "$mode" > "$stage/lab/mode"
if [ "$mode" = vendor ] || [ "$mode" = storage ]; then
  cp -a "$WORK/arm-libs/." "$stage/lib/"
  cp "$WORK/deb/usr/bin/strace" "$stage/lab/"
fi
if [ "$mode" = storage ]; then
  cp "$KDIR/modules/virtio_blk.ko" "$stage/lab/"
  python - "$WORK" <<'PY'
from pathlib import Path
import sys
work=Path(sys.argv[1])
b=bytearray(b'\xff'*(16*1024*1024))
app=(work/'app.jffs2').read_bytes()
b[0x800000:0x800000+len(app)]=app
(work/'flash.img').write_bytes(b)
PY
  sha256sum "$WORK/flash.img" > "$run/storage-before.sha256"
fi
chmod +x "$stage/init"
(cd "$stage"; find . -print0 | LC_ALL=C sort -z | cpio --null --quiet -o --owner=0:0 -H newc | gzip -1n) > "$WORK/guest.cpio.gz"
sha256sum "$WORK/guest.cpio.gz" > "$run/initrd.sha256"
if pgrep -a qemu-system | grep -F -e 'B07-05-' -e "$BASE/_work/" ; then echo 'B07-05 QEMU already running' >&2; exit 1; fi
python "$SUPPORT/vm.py" "$run" "$mode"
if [ "$mode" = storage ]; then sha256sum "$WORK/flash.img" > "$run/storage-after.sha256"; fi
