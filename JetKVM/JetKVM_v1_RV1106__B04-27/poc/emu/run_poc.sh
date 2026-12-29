#!/bin/sh
# End-to-end PoC for B04-27 (JetKVM v1): build a tampered OTA package, let the vendor rk_ota flash it
# in a full-system QEMU boot of the vendor system image, then boot the flashed slot.
#
# usage: run_poc.sh <update_ota.tar> <kerneldir> <modulesdir> <workdir> <pocscriptdir>
#   e.g. run_poc.sh ~/FirmwareUpdateAudit/downloads/batch_04/jetkvm/update_ota.tar \
#                   ~/datasets/kernels/arm_virt <dir with the 10 .ko files> <report_dir>/_work \
#                   <report_dir>/poc
# <workdir> is scratch and must be deleted afterwards; the firmware file is only ever read.
set -eu
FW=$1; KDIR=$2; MODS=$3; W=$4; POC=$5
PY=$HOME/.conda/envs/iotverify/bin/python
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH

echo "### 1. build (tampered package, initramfs, lab disks)"
sh "$POC/emu/build.sh" "$FW" "$KDIR" "$MODS" "$W" "$POC" > "$W/build.log" 2>&1
sed -n '1,8p' "$W/pocpkg/build.log"

echo "### 2. boot vendor system image, run vendor rk_ota on the tampered package"
mkdir -p "$W/emu"
"$PY" -I "$POC/emu/run_vm.py" --work "$W" --mode flash --out "$W/emu/flash" > "$W/emu/flash.out" 2>&1
tr -d '\r' < "$W/emu/flash/console.log" | sed 's/\x1b\[[0-9;]*m//g' | sed -n '/RECOVERY tar path/,/rk_ota rc=/p'

echo "### 3. host-side check of the stand-in partitions"
sh "$POC/emu/host_check.sh" "$W" | tee "$W/emu/host_check_flash.txt"

echo "### 4. reboot into the flashed slot (root disk = system_b)"
"$PY" -I "$POC/emu/run_vm.py" --work "$W" --mode boot --out "$W/emu/boot" > "$W/emu/boot.out" 2>&1
tr -d '\r' < "$W/emu/boot/console.log" | sed 's/\x1b\[[0-9;]*m//g' | grep -n 'PoC-B04-27' || echo "PoC marker NOT found in boot console"
cat "$W/emu/boot/poc_boot.txt"
