#!/usr/bin/env bash
# Build the forged package and the two initramfs images used by run_vm.py.
# Run on the server with the iotverify conda env first in PATH (mksquashfs, unsquashfs):
#   bash build_poc.sh <report_dir>/_work     (the dir holding image/ and outer/, see README)
set -eu
W=$(realpath "$1")
R=$(cd "$(dirname "$0")/../.." && pwd)
PY=$HOME/.conda/envs/iotverify/bin/python
G=$R/poc/emu/guest
mkdir -p "$W/pkg"
"$PY" -I "$R/poc/forge_b16_10.py" --image "$W/image" --outer "$W/outer" \
    --hook "$R/poc/rootfs_hook/S99b1610poc.sh" --out "$W/pkg"
# what the device mounts after flashing: re-extract the tampered SquashFS image
rm -rf "$W/tamper_x"
unsquashfs -no-progress -p 4 -d "$W/tamper_x" "$W/pkg/Program.tampered.bin" > "$W/unsq_tamper.log" 2>&1
tail -4 "$W/unsq_tamper.log"
ls -l "$W/tamper_x/etc/init.d/S99b1610poc.sh"
"$PY" -I "$R/poc/emu/gen_adds.py" "$R" "$W"
"$PY" -I "$R/poc/emu/make_initramfs.py" "$W/image" "$W/adds_poc.json" "$W/virt_poc.cpio.gz"
"$PY" -I "$R/poc/emu/make_initramfs.py" "$W/tamper_x" "$W/adds_boot.json" "$W/virt_boot.cpio.gz"
