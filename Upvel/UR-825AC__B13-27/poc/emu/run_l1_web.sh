#!/usr/bin/env bash
# Level-1 emulation PoC, web path: vendor boa /boafrm/formUpload receives the forged image over HTTP.
# usage: bash run_l1_web.sh <workdir> <outdir>   (workdir must already hold rootfs/, poc_evil.bin, blank/ from run_l1.sh)
set -eu
umask 077
W=$1; O=$2
PY=$HOME/.conda/envs/iotverify/bin/python
K=$HOME/datasets/kernels/mipseb
E=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$O"
( cd /tmp && "$PY" -I "$E/mkinitrd.py" "$W/rootfs" "$E" "$W/malta.cpio.gz" "$E/pre-init.sh" "$E/poc_web.sh" "$K/modules/mii.ko" "$K/modules/pcnet32.ko" "$W/poc_evil.bin" "$W/vendor.bin" "$W/blank/mtd1.blank" "$W/blank/mtd5.blank" ) > "$O/initramfs.log" 2>&1
( cd /tmp && "$PY" -I "$E/malta_web.py" "$W" "$O" 420 "$W/poc_evil.bin" ) > "$O/malta.log" 2>&1
cat "$O/malta.log"
