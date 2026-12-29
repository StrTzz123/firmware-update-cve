#!/bin/bash
# B16-27 / TRENDnet TEG-524WS - end-to-end reproduction of the dynamic verification.
#
#   reproduce.sh <TEG-524WS_FW_3-01-012.zip> <scratch dir> [l1 seconds, default 75]
#
# 1. run_l2.sh : unpack, build the entry-patch harness, forge the test images and run
#                them through the vendor gate under qemu-mips in a bwrap jail
# 2. run_l1.sh : boot the vendor rootfs (initramfs) on QEMU Malta with the harness in
#                place of the ISS.exe entry; the vendor rc script starts it
# Needs: clang + ld.lld, qemu-mips, qemu-system-mips, bwrap, unsquashfs (conda env
# iotverify), ~/datasets/kernels/mipseb.  One VM at a time; nothing is flashed.
set -u
ZIP=$(realpath -m "$1")
S=$(realpath -m "$2")
SECS=${3:-75}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$S"
[ -f "$ZIP" ] || { echo "usage: reproduce.sh <vendor zip> <scratch dir>"; exit 2; }
echo "=== Level 2 (qemu-mips, bwrap jail)"
bash "$HERE/emu/run_l2.sh" "$ZIP" "$S" || exit 3
echo "=== Level 1 (qemu-system-mips, Malta)"
bash "$HERE/emu/run_l1.sh" "$S" "$SECS"
echo "logs: $S/out/*.log, $S/l1/console.log"
