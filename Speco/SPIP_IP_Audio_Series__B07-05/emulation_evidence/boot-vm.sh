#!/usr/bin/env bash
set -euo pipefail
mode=$1
run="$OUT/$mode"
stage="$WORK/guest-$mode"
mkdir -p "$run" 
mkdir "$stage"
mkdir -p "$stage"/{bin,dev,proc,sys,tmp,etc,lib,lab,usr/bin,usr/sbin,sbin,var}
cp -a "$WORK/rootfs" "$stage/app"
cp "$WORK/pkg/box/bin/busybox" "$stage/bin/busybox"
ln -s busybox "$stage/bin/sh"
cp "$HOME"/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$stage/lab/"
cp "$OUT/guest-init.sh" "$stage/init"
if [ "$mode" = first-try ]; then cp "$OUT/first-try/guest-init.sh" "$stage/init"; fi
if [ "$mode" = trace ] || [ -f "$OUT/$mode/board.sh" ]; then
  cp "$OUT/trace-init.sh" "$stage/init"
  cp "$WORK/pkg/dbg/usr/bin/strace" "$stage/lab/"
  if [ -f "$OUT/$mode/board.sh" ]; then cp "$OUT/$mode/board.sh" "$stage/lab/"; fi
fi
chmod +x "$stage/init"
if [ "$mode" != baseline ] && [ "$mode" != first-try ]; then
  cp -a "$WORK/runtime/." "$stage/lib/"
fi
(cd "$stage"; find . -print0 | LC_ALL=C sort -z | cpio --null --quiet -o --owner=0:0 -H newc | gzip -1n) > "$WORK/guest.cpio.gz"
sha256sum "$WORK/guest.cpio.gz" > "$run/initrd.sha256"
python "$OUT/run_vm.py" "$run"
