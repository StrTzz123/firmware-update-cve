#!/usr/bin/env bash
# Level-1 emulation PoC for B13-27: vendor rootfs in QEMU Malta (one VM at a time, ~3.5 min).
# After the vendor rcS the guest runs the vendor /bin/image_upgrade on the forged image, on the negative control
# and on the genuine vendor image, and prints the partition hashes (poc.sh).
# usage: bash run_l1.sh <vendor_firmware.bin> <workdir> <outdir>
#   <workdir> = directory given to ../build_evil_image.sh (holds rootfs/, poc_evil.bin, poc_bad.bin, blank/)
set -eu
umask 077
FW=$1; W=$2; O=$3
PY=$HOME/.conda/envs/iotverify/bin/python
K=$HOME/datasets/kernels/mipseb
E=$(cd "$(dirname "$0")" && pwd)
for f in rootfs/bin/image_upgrade poc_evil.bin poc_bad.bin blank/mtd1.blank blank/mtd5.blank; do
	[ -e "$W/$f" ] || { echo "missing $W/$f - run poc/build_evil_image.sh '$FW' '$W' first" >&2; exit 2; }
done
mkdir -p "$O"
[ "$FW" = "$W/vendor.bin" ] || cp "$FW" "$W/vendor.bin"
( cd /tmp && "$PY" -I "$E/mkinitrd.py" "$W/rootfs" "$E" "$W/malta.cpio.gz" "$E/pre-init.sh" "$E/poc.sh" \
	"$K/modules/mii.ko" "$K/modules/pcnet32.ko" "$W/poc_evil.bin" "$W/poc_bad.bin" "$W/vendor.bin" \
	"$W/blank/mtd1.blank" "$W/blank/mtd5.blank" ) > "$O/initramfs.log" 2>&1
( cd /tmp && "$PY" -I "$E/malta.py" "$W" "$O" 240 ) > "$O/malta.log" 2>&1
cat "$O/malta.log"
