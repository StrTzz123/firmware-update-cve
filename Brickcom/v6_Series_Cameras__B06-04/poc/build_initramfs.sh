#!/usr/bin/env bash
# Build the B06-04 emulation initramfs: a COPY of the extracted vendor rootfs (the squashfs tree)
# + the virtio modules for the generic kernel + the lab scripts + the PoC images, packed as newc cpio.
# Vendor ELF files are not touched. The only edits in the copy are lab-only:
#   * etc/fstab: "proc defaults" -> "proc rw" (busybox mount rejects the option on 6.1 kernels)
#   * /lab/{lab-init,poc.sh,shim/*}: the lab bootstrap, the PoC script and argv-logging wrappers for
#     flashcp/nandwrite/flash_eraseall (PATH of poc.sh only)
# Usage: bash build_initramfs.sh <squashfs-root dir> <firmware.img> <poc images dir> <out dir>
#   <poc images dir> must hold poc_fw.img, poc_badcrc.img, vendor_tampered.img (see make_poc.py)
set -euo pipefail
ROOTFS=$1; FW=$2; IMGS=$3; OUT=$4
HERE=$(cd "$(dirname "$0")" && pwd)
STAGE="$OUT/stage"
rm -rf -- "${STAGE:?}"
mkdir -p "$STAGE/lab"
cp -a "$ROOTFS/." "$STAGE/"
sed -i -E '/[[:space:]]proc[[:space:]]/s/defaults/rw/' "$STAGE/etc/fstab"
K=$HOME/datasets/kernels/arm_virt
for m in virtio_mmio failover net_failover virtio_net virtio_console; do cp "$K/modules/$m.ko" "$STAGE/lab/"; done
install -m755 "$HERE/lab/lab-init" "$STAGE/lab-init"
install -m755 "$HERE/lab/poc.sh" "$STAGE/lab/poc.sh"
mkdir -p "$STAGE/lab/shim"                                   # lab-only argv loggers, first in PATH of poc.sh
for t in flashcp nandwrite flash_eraseall; do install -m755 "$HERE/lab/shim" "$STAGE/lab/shim/$t"; done
for i in poc_fw.img poc_badcrc.img vendor_tampered.img; do
  [ -f "$IMGS/$i" ] || { echo "missing $IMGS/$i (run make_poc.py first)" >&2; exit 1; }
  cp "$IMGS/$i" "$STAGE/lab/$i"
done
sha256sum "$FW" "$STAGE/lab/"*.img "$STAGE/camera_bin/bin/fwupgrade" "$STAGE/lib/libfwupgrade.so" \
  "$STAGE/camera_bin/bin/adminmngr" "$STAGE/camera_bin/bin/mini_httpd" > "$OUT/initramfs.inputs.sha256"
python3 -I "$HERE/pack_cpio.py" "$STAGE" "$OUT/root.cpio"
ls -la "$OUT/root.cpio"
