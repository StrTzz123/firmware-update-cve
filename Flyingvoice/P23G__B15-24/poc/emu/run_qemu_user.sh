#!/bin/bash
# B15-24 PoC - Level-2 emulation of the vendor updater (sbin/mtd_op, unmodified) under qemu-mipsel.
#
#   run_qemu_user.sh <rootfs_dir> <images_dir> <out_log>
#
# <rootfs_dir>  : SquashFS extraction of the vendor .bin (unsquashfs -o 2043057 <vendor.bin>)
# <images_dir>  : directory holding orig.bin forged.bin forged_nocrc.bin badmagic.bin (see ../forge_image.py)
# The rootfs is mounted read-only as "/" of a bubblewrap jail; nothing of the firmware runs on the host
# outside qemu-mipsel. One lab stand-in is preloaded into the guest processes (devmgr_shim.c):
# it answers the device-manager status queries and re-routes syslog() to stderr - see the report's
# "Emulation Verification" section for why it is needed and what it does not do.
set -euo pipefail
ROOTFS=$1; IMAGES=$2; LOG=$3
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d /tmp/b15-24.XXXXXX)
trap 'rm -rf -- "$WORK"' EXIT
mkdir -p "$WORK/var/run" "$WORK/rootfs"
: > "$WORK/var/updateprocess"          # upgrade_firmware.sh:17 creates this file on the device
: > "$WORK/store"
clang --target=mipsel-linux-musl -march=mips32r2 -mabi=32 -msoft-float -ffreestanding -fPIC -shared -nostdlib \
      -fuse-ld=lld -O2 -Wl,--hash-style=sysv -o "$WORK/devmgr_shim.so" "$HERE/devmgr_shim.c"
# the updater opens the image read-write, so give it a writable copy
cp "$IMAGES"/orig.bin "$IMAGES"/forged.bin "$IMAGES"/forged_nocrc.bin "$IMAGES"/badmagic.bin "$WORK/"
{
  echo "# B15-24 Level-2 emulation log (qemu-user), $(date '+%Y-%m-%d %H:%M %Z')"
  echo "# rootfs: $ROOTFS ; qemu: $(qemu-mipsel --version | head -1)"
  for img in orig forged forged_nocrc badmagic; do
    echo; echo "##### image: $img.bin  (md5 $(md5sum "$WORK/$img.bin" | cut -c1-32))"
    bwrap --unshare-pid --unshare-user --unshare-ipc --uid 0 --gid 0 \
      --ro-bind "$ROOTFS" / --tmpfs /tmp --dev /dev --proc /proc \
      --ro-bind "$WORK/devmgr_shim.so" /tmp/devmgr_shim.so --bind "$WORK" /tmp/img \
      --ro-bind /usr/bin/qemu-mipsel /tmp/qemu \
      --bind "$WORK/store" /tmp/.lab_devmgr_store --bind "$WORK/var" /var \
      --setenv LD_PRELOAD /tmp/devmgr_shim.so --chdir / -- \
      /tmp/qemu -cpu 74Kf -L / /sbin/mtd_op -w -t firmware -f /tmp/img/$img.bin 2>&1 || true
  done
} > "$LOG"
cat "$LOG"
