#!/usr/bin/env bash
# B12-20 (Olimex i.MX8M Plus, Buildroot) - unpack the release image into <report_dir>/_work
# for static verification and full-system emulation. The firmware file is only read.
# Usage: bash poc/emu/extract.sh /path/to/buildroot-20261118-ddr3600_odt60_dbi.img.gz
set -euo pipefail
FW=${1:?usage: extract.sh <firmware.img.gz>}
R=$(cd "$(dirname "$0")/../.." && pwd)      # report_dir
PY=$HOME/.conda/envs/iotverify/bin/python
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
mkdir "$R/_work" "$R/_work/boot" "$R/_work/rootfs"
cd "$R"
echo "== sha256 of the downloaded firmware =="
sha256sum "$FW"
# gzip -> 192 MiB MBR disk image; p1 = FAT16 'boot' @ sector 16384 (64 MiB), p2 = ext4 'rootfs' @ 147456 (120 MiB)
gzip -dc "$FW" > _work/sdcard.img
dd if=_work/sdcard.img of=_work/boot.fat bs=512 skip=16384 count=131072 status=none
dd if=_work/sdcard.img of=_work/root.img bs=512 skip=147456 count=245760 status=none
7z x -o_work/boot _work/boot.fat > /dev/null
# 1371 "changing ownership" warnings are expected (unprivileged rdump); file modes are kept.
debugfs -R "rdump / _work/rootfs" _work/root.img > _work/extract-debugfs.log 2>&1 || true
grep -c 'changing ownership' _work/extract-debugfs.log || true
# QEMU ships the NXP i.MX8M Plus EVK, not the Olimex board: derive a DTB for that model
# (same 18 property changes as emulation_evidence/dtb-changes.txt).
"$PY" -I poc/emu/adapt_dtb.py apply > _work/dtb-changes.txt
# QEMU's SD card needs the image padded to a power of two; boot uses snapshot=on, so nothing is written.
cp --sparse=always _work/sdcard.img _work/evk.img
truncate -s 256M _work/evk.img
sha256sum _work/boot/Image _work/boot/imx8mp-olimex.dtb _work/evk.dtb _work/evk.img
ls -la _work
