#!/usr/bin/env bash
# B09-02 (WTI Switched PDU VMR v4.08) - full reproduction of the Level 1 emulation evidence:
#   unpack the uImage -> forge images / an incremental package -> boot the UNMODIFIED vendor rootfs
#   in full-system QEMU -> run the vendor /bin/brmd5 and /bin/wtinwcon incrementalupgrade
#   (verify) and boot the rootfs taken from the forged image (forged-boot).
# Everything is written under <report_dir>/_work (delete it afterwards). The VM has no network
# access beyond two HTTP requests from this host to its forwarded port 80.
#   usage: bash run_poc.sh <report_dir> [firmware.img] [verify|forged-boot|both]
#   (scratch root: $WORK, default <report_dir>/_work/poc)
set -euo pipefail
RD=$(cd "$1" && pwd)
FW=${2:-/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_09/wti/uimage_3352_128512_vmr_v4.08.img}
WHAT=${3:-both}
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
P="$RD/poc"; W=${WORK:-$RD/_work/poc}; KMOD="$HOME/datasets/kernels/arm_virt/modules"
mkdir -p "$W/payload-verify/img" "$W/payload-verify/unit" "$W/payload-verify/payload" "$W/payload-forged-boot"

if [ ! -e "$W/u/rootfs/bin/server" ]; then
  echo "## unpack (python stdlib + debugfs rdump)"
  python3 -I "$P/unpack.py" "$FW" "$W/u"
  7z l -slt "$W/u/ramdisk.ext2" > "$W/u/metadata"
fi
if [ ! -e "$W/payload-verify/img/forged.img" ]; then
  echo "## forge: full images"
  cp -f "$FW" "$W/payload-verify/img/official.img"
  cp -f "$W/u/rootfs/etc/crontab" "$W/crontab"
  echo '* * * * * root /bin/sh /bin/wti_lab_marker.sh' >> "$W/crontab"
  for n in forged forged_stale; do
    python3 -I "$P/forge_image.py" "$FW" "$W/payload-verify/img/$n.img" \
      --put "$W/crontab:etc/crontab" --put "$P/payload/wti_lab_marker.sh:bin/wti_lab_marker.sh" \
      --scratch "$W/forge-$n" $( [ "$n" = forged_stale ] && echo --keep-md5 )
  done
fi
if [ ! -e "$W/payload-verify/img/inc.pkg" ]; then
  echo "## forge: incremental package"
  python3 -I "$P/forge_incremental.py" "$FW" "$W/payload-verify/img/inc.pkg" \
    "$P/payload/install.xml" "$P/payload/wti_lab_marker.sh"
fi
cp -f "$P/payload/install.xml" "$W/payload-verify/payload/install.xml"
cp -f "$P"/unit/stock "$P"/unit/vmr_8bit "$W/payload-verify/unit/"
echo verify > "$W/payload-verify/mode"
if [ "$WHAT" = verify ] || [ "$WHAT" = both ]; then
  echo "## build initramfs (verify)"
  python3 -I "$P/emu/build_initramfs.py" "$W/u" "$P/emu" "$W/payload-verify" "$KMOD"
  echo "## boot (verify)"
  python3 -I "$P/emu/run_qemu.py" "$W/u" "$W/run-verify" 420
fi
if [ "$WHAT" = forged-boot ] || [ "$WHAT" = both ]; then
  if [ ! -e "$W/fu/rootfs/bin/server" ]; then
    echo "## unpack the forged image the way the device would (its ramdisk becomes the rootfs)"
    python3 -I "$P/unpack.py" "$W/payload-verify/img/forged.img" "$W/fu"
    7z l -slt "$W/fu/ramdisk.ext2" > "$W/fu/metadata"
  fi
  sha256sum "$W/payload-verify/img/forged.img" | cut -c1-64 > "$W/payload-forged-boot/img.sha256"
  echo forged-boot > "$W/payload-forged-boot/mode"
  echo "## build initramfs (forged-boot)"
  python3 -I "$P/emu/build_initramfs.py" "$W/fu" "$P/emu" "$W/payload-forged-boot" "$KMOD"
  echo "## boot (forged-boot)"
  python3 -I "$P/emu/run_qemu.py" "$W/fu" "$W/run-forged-boot" 300
fi
echo "--- console logs: $W/run-verify/console.log, $W/run-forged-boot/console.log"
pgrep -a qemu-system | grep -F -- "B09-02-lab" && echo "LEFTOVER VM" || echo "no lab QEMU process left"
