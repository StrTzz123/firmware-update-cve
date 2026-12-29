#!/bin/sh
# B07-13 guest-side emulation driver: runs as root inside the emulated, unmodified BrightSign
# BOS 8.2.75 rootfs (QEMU full system, Debian 6.1.0-50-armmp kernel).
#
# usage: sh /var/tmp/guest_emu.sh setup
#        sh /var/tmp/guest_emu.sh case <label> <secure-keys 0|1> <stripped|genuine>
#
# The VM has no BrightSign hardware, so exactly three hardware facts are emulated:
#   /dev/mtd0      <- nandsim (official Debian kernel module), 2 KiB page / 128 KiB block
#   /proc/mtd      <- mtd0 re-labelled "flash0.devid" (the NAND partition the updater reads)
#   /proc/boardid  <- a regular file; only the Secure-keys line differs between the two runs
# Everything else under /proc stays the real procfs (symlink mirror). The update packages are
# read from the second virtio disk (read-only): [0] vendor release with the two sig_*
# members removed, [1] the untouched vendor release (4096-byte aligned, offsets below).
FP=/var/tmp/fp; RP=/var/tmp/rp; D=/var/tmp/case; NAME=impala-8.2.75-update.bsfw
IMG_BYTES=273781760
# the package disk is whichever virtio disk has the image size (the kernel may enumerate it as vda or vdb)
PKG=; for s in /sys/block/vd*; do n=$(cat $s/size); [ "$((n*512))" = "$IMG_BYTES" ] && PKG=/dev/${s##*/}; done
[ -n "$PKG" ] || { echo "PACKAGE DISK NOT FOUND"; ls -l /dev/vd*; exit 1; }
OFF_STRIPPED=0;          LEN_STRIPPED=136888590; OFF_GENUINE=33421; LEN_GENUINE=136889222
if [ "$1" = "setup" ]; then
  echo "--- insmod nandsim.ko id_bytes=0x98,0xda,0x90,0x15,0x76 (2 KiB page, 128 KiB erase block)"
  insmod /var/tmp/kmod/nandsim.ko id_bytes=0x98,0xda,0x90,0x15,0x76 2>&1
  mkdir -p $RP $FP
  mount --bind /proc $RP 2>/dev/null || /ro_verifier/busd --mount-bind /proc:$RP
  for f in $RP/*; do n=${f##*/}; [ -e $FP/$n ] || ln -s "$f" $FP/$n; done
  rm -f $FP/mtd $FP/boardid
  set -- $(grep '^mtd0:' $RP/mtd)
  printf 'dev:    size   erasesize  name\nmtd0: %s %s "flash0.devid"\n' "$2" "$3" > $FP/mtd
  echo 'Family: impala
ID: QEMUEMUL001
BOLT-version: 7.0.16
Bootloader-version: 8.2.75
Secure-boot: 0
Secure-keys: 0' > $FP/boardid
  mount --bind $FP /proc 2>/dev/null || /ro_verifier/busd --mount-bind $FP:/proc
  echo "--- real MTD (nandsim):"; cat $RP/mtd
  echo "--- /dev/mtd0:"; ls -l /dev/mtd0
  echo "--- SETUP-DONE"; exit 0
fi
LABEL="$2"; SK="$3"; WHICH="$4"
echo "=== CASE $LABEL: Secure-keys=$SK package=$WHICH"
sed -i "s/^Secure-keys: .*/Secure-keys: $SK/" $FP/boardid
rm -rf $D; mkdir -p $D
if [ "$WHICH" = "stripped" ]; then
  dd if=$PKG bs=4096 count=33421 2>/dev/null | head -c $LEN_STRIPPED > $D/$NAME
else
  dd if=$PKG bs=4096 skip=$OFF_GENUINE count=33421 2>/dev/null | head -c $LEN_GENUINE > $D/$NAME
fi
rm -f /var/run/apply-firmware-update.sh
echo "--- emulated /proc/boardid:"; cat /proc/boardid
echo "--- /proc/mtd:"; cat /proc/mtd
echo "--- package disk: $PKG ($(cat /sys/block/${PKG##*/}/size) sectors)"; echo "--- update file in scan dir:"; ls -l $D; wc -c $D/$NAME; head -c 1048576 $D/$NAME | sha256sum
echo "--- \$ check-for-update --ignore-version --scan $D"
check-for-update --ignore-version --scan $D; echo "scan_rc=$?"
sleep 5
echo "--- /var/run/apply-firmware-update.sh (installer copied from the archive):"
ls -l /var/run/apply-firmware-update.sh 2>/dev/null || echo "(absent)"
echo "--- files left in scan dir:"; ls -la $D
echo "=== END $LABEL"
