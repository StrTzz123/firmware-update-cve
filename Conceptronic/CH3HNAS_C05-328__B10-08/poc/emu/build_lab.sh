#!/bin/bash
# usage: build_lab.sh <C05-328 firmware .zip> <lab dir>
# Unpacks the firmware (RAR > tar > uImage/bootfs ext2/filesystem SquashFS-LZMA) and builds the initramfs
# (vendor userspace + the lab shims documented in the report). Needs 7z, debugfs, cpio, go and the conda env.
set -euo pipefail
fw=$(readlink -f "$1"); lab=$(readlink -m "$2"); here=$(dirname "$(readlink -f "$0")")
test -f "$fw" || { echo "firmware not found: $fw"; exit 1; }
test ! -e "$lab/_work" || { echo "$lab/_work already exists"; exit 1; }
export B10_LAB="$lab"
mkdir -p "$lab/out"
cp "$here"/{env.sh,prepare.sh,layout.sh,pack_poc.sh,run_poc.py,early_poc.go,ext2cat.go,lab_flashcp.sh,lab_mount.sh} "$lab/out/"
cp "$fw" "$lab/sample.fw"
cp "${B10_EMU_PROBE:-$HOME/FirmwareUpdateAudit/tools/emu/emu_boot_probe.py}" "$lab/emu_boot_probe.py"
bash "$lab/out/prepare.sh"
bash "$lab/out/pack_poc.sh" > "$lab/out/pack_poc.stdout"
tail -3 "$lab/out/pack_poc.stdout"
