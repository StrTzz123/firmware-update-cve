#!/usr/bin/env bash
# B03-30 Level-2 harness: run the UNMODIFIED vendor /app/bin/upgradetool (static MIPS32r2 LE)
# under qemu-mipsel inside a bubblewrap jail whose / is the vendor rootfs (+ /app).
#   ROOTFS=<rootfs dir> APP=<app dir> l2_run.sh <rom> <logfile> [cpu]
# (the /proc/mtd bind needs an existing /proc/mtd in the host procfs)
# The jail has no /dev/mtd*, so the flash stage can only fail to open the devices.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ROOTFS=${ROOTFS:?set ROOTFS=<squashfs #4 extraction>}; APP=${APP:?set APP=<squashfs #5 extraction, the /app tree>}
ROM=$(readlink -f "$1"); LOG=$2; CPU=${3:-24Kf}
rm -f "$LOG"
timeout 45 bwrap --die-with-parent \
  --ro-bind "$ROOTFS" / --ro-bind "$APP" /app \
  --dev /dev --ro-bind /proc /proc --ro-bind "$HERE/fake_mtd" /proc/mtd \
  --tmpfs /tmp --ro-bind /usr/bin/qemu-mipsel /tmp/qemu --ro-bind "$ROM" /tmp/poc.rom \
  --chdir / --unshare-net --unshare-ipc --setenv PATH /bin:/sbin:/usr/bin:/usr/sbin:/app/bin \
  -- /tmp/qemu -cpu "$CPU" /app/bin/upgradetool /tmp/poc.rom > "$LOG" 2>&1
rc=$?
echo "[harness] qemu-mipsel -cpu $CPU /app/bin/upgradetool /tmp/poc.rom -> exit $rc (rom sha256 $(sha256sum < "$ROM" | cut -c1-64))" >> "$LOG"
echo "rc=$rc"
