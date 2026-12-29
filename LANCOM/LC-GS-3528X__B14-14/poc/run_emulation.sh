#!/bin/sh
# Run the vendor's own mscc_vimage_find_tlv() + mscc_vimage_validate() under qemu-mipsel
# on five test images.  Usage: sh run_emulation.sh <rootfs_dir> <patched_switch_app>
# (rootfs = sq2 squashfs + sq3 squashfs merged; test images were put into rootfs/tmp by make_cases.py)
ROOTFS=${1:-rootfs}; APP=${2:-$ROOTFS/usr/bin/switch_app_emu}
for c in case0_official case1_forged case2_forged_stale_digest case3_type2_rsa case4_official_tampered; do
  echo "\$ qemu-mipsel -L $ROOTFS $APP /tmp/$c.bin b"
  timeout 120 qemu-mipsel -L "$ROOTFS" "$APP" /tmp/$c.bin b 2>&1 | grep -v "^\[harness\] note:"
  echo "exit status: $?"
  echo
done
