#!/usr/bin/env bash
# Build an initramfs for the QEMU VM from the three firmware SquashFS trees (unpacked with unsquashfs, see README).
# usage: [ROOTFS=<dir>] [OUT=<file>] bash emu/stage.sh <work dir with fs2296860 fs9976860 fs17423388> <kernel dir (arm_virt)> [maintenance|normal]
#   ROOTFS   root filesystem tree to use instead of the vendor's fs2296860 (e.g. the attacker's rebuilt tree)
#   OUT      output archive (default <work>/guest.cpio.gz)
#   mode     maintenance (default): simulate the front-panel key event so demo.sh starts the maintenance httpd
#            normal: vendor demo.sh untouched (I10V business mode; crashes in QEMU without the SoC drivers)
set -euo pipefail
W="$1"; KDIR="$2"; MODE="${3:-maintenance}"; HERE="$(cd "$(dirname "$0")" && pwd)"
R="$W/root"
OUT="${OUT:-$W/guest.cpio.gz}"
rm -rf "$R"
cp -a "${ROOTFS:-$W/fs2296860}" "$R"         # /        (lib/libota.so, webroot/cgi-bin, busybox)
cp -a "$W/fs9976860/." "$R/customer/"       # /customer (demo.sh, I10V)      normally mounted from the A/B bank
cp -a "$W/fs17423388/." "$R/config/"        # /config   (modules, tools)
mkdir -p "$R/lab"
cp "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko "$R/lab/"
install -m 0755 "$HERE/guest-init.sh" "$R/init"
if [[ "$MODE" = maintenance ]]; then
  # Lab-only change: demo.sh enters the maintenance branch only after a front-panel key event at boot
  # (getFirstEvent, key codes 108/103/105/106/2). A VM has no keys, so the return value is simulated.
  sed -i 's/retValue=`getFirstEvent`/retValue="lab@108"/' "$R/customer/demo.sh"
  echo "--- vendor demo.sh vs lab copy ---"
  diff -u "$W/fs9976860/demo.sh" "$R/customer/demo.sh" || test $? = 1
fi
(cd "$R" && find . -print0 | LC_ALL=C sort -z | cpio --null --quiet -o -H newc --owner=0:0 | gzip -1 >"$OUT")
ls -l "$OUT"
