#!/bin/bash
# Reproduce the emulation evidence of the B05-13 report (about 5 minutes, one QEMU VM at a time).
# usage: reproduce.sh <workdir>          workdir must not contain rootfs/ yet (it is created)
# Needs: qemu-system-mipsel, clang + ld.lld, unsquashfs + mksquashfs (conda env iotverify), cpio is not used.
# Only <workdir> is written; the firmware file is only read.
set -euo pipefail
W=$1
HERE=$(cd "$(dirname "$0")" && pwd)
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_05/flyingvoice/FTA5102E2_V3.32_202401091650_RC.bin
mkdir -p "$W"
cd "$W"
echo "$(date -Ins) sha256: $(sha256sum "$FW")"
[ -d rootfs ] || unsquashfs -no-progress -p 2 -no-xattrs -o 1441888 -d rootfs "$FW"
echo "$(date -Ins) building lab initramfs + attacker images"
bash "$HERE/build.sh" "$W"
# annotated disassembly of mtd_update_image (used for image/2.png and image/3.png)
mkdir -p out
python3 -I "$HERE/adis.py" rootfs/sbin/mtd_op 0x40bbb8 0x40f600 > out/mtd_update_image.asm
echo "$(date -Ins) run: vendor rootfs, updater on three images, Web login admin/admin, two uploads"
python3 -I "$HERE/run_poc.py" "$W" "$W/out/run4" | tr -d '\r' | cut -c1-200
echo "$(date -Ins) run: boot the attacker-modified image"
python3 -I "$HERE/run_poc.py" "$W" "$W/out/run5" --initrd "$W/rootfs_bk.cpio.gz" --probe-only | tr -d '\r' | cut -c1-200
echo "$(date -Ins) screenshots -> $W/out/image"
python3 -I "$HERE/make_shots.py" "$W" "$W/out/run4" "$W/out" "$W/out/run5"
pgrep -a qemu-system | grep B05-13 && echo "WARNING: B05-13 QEMU still running" || echo "no B05-13 QEMU left"
