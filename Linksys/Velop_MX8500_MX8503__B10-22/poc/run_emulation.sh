#!/usr/bin/env bash
# Full-system QEMU PoC for B10-22 (Linksys Velop MX8500, FW 1.0.11.208937).
#
#   RF=<extracted rootfs> FW=<vendor .img> bash run_emulation.sh [tag]
#
# 1. forge_image.py  : host-side forgery (payload byte + recomputed cksum)
# 2. pack_poc.py     : vendor rootfs + lab files -> one newc initramfs
# 3. vm_poc.py       : boot it in qemu-system-arm (virt, Cortex-A15, TCG), run the
#                      in-guest PoC (/lab/poc.sh = poc_guest.sh, which forges the image again
#                      with busybox), probe HTTP, stop QEMU
# Scratch and evidence go to $WORK (default: ../_work). One VM at a time, no disk,
# user-mode networking with restrict=on and a 127.0.0.1-only port forward.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
: "${RF:?set RF to the extracted rootfs}"
: "${FW:?set FW to the vendor firmware image}"
export WORK=${WORK:-$HERE/../_work} POC=$HERE KDIR=${KDIR:-$HOME/datasets/kernels/arm_virt}
PY=${PY:-$HOME/.conda/envs/iotverify/bin/python}
TAG=${1:-run1}
mkdir -p "$WORK"
sha256sum "$FW"
"$PY" "$HERE/forge_image.py" "$FW" "$WORK/forged_host.img"
"$PY" "$HERE/pack_poc.py" "$WORK/$TAG.cpio"
"$PY" "$HERE/vm_poc.py" "$TAG" "${RAM:-900}"
