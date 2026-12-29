#!/usr/bin/env bash
# B16-11 full-system PoC: boot the unmodified vendor rootfs (armel) on qemu-system-arm virt with the
# Debian armmp kernel and run the vendor upgrader (/var/Sofia --upgrade) on the crafted packages.
#
# usage: run_vm.sh <FW-NVR-801J__V4.02.R11.20150429.zip> <scratch_dir>
# needs: qemu-system-arm, 7z (conda env iotverify), kernel ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp
# The serial console of the run is written to <scratch_dir>/vm/console.log.
set -euo pipefail
export PATH="$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH"
PY="$HOME/.conda/envs/iotverify/bin/python"
KERNEL="$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
FW="$(readlink -f "$1")"
W="$(readlink -f "$2")"
HERE="$(cd "$(dirname "$0")" && pwd)"
[ -f "$KERNEL" ] || { echo "kernel not found: $KERNEL" >&2; exit 2; }
if pgrep -a qemu-system | grep -F -- "$W/" | grep -v grep >/dev/null; then echo "a VM of $W is already running" >&2; exit 3; fi
mkdir -p "$W/vm" "$W/lab"
echo "== sha256 of the firmware"; sha256sum "$FW"

echo "== unpack (outer zip -> inner zip -> uImage/CramFS partitions -> Sofia)"
"$PY" -I "$HERE/../unpack.py" "$FW" "$W"

echo "== build the crafted upgrade packages (no signature needed)"
"$PY" -I "$HERE/../mkpoc.py" "$W/lab/poc"

echo "== control: the vendor's own package goes through the same pipeline"
"$PY" -I -c "import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); n=[x for x in z.namelist() if x.lower().endswith('.bin')][0]; open(sys.argv[2],'wb').write(z.read(n))" \
  "$FW" "$W/lab/poc/stock_firmware.zip"

echo "== assemble vendor rootfs + lab init into an initramfs"
cp "$HERE/init" "$W/lab/init"; cp "$HERE/mtd.txt" "$W/lab/mtd.txt"; chmod 755 "$W/lab/init"
"$PY" -I "$HERE/build_vm.py" "$W/ex" "$W/lab" "$W/vm/initrd.cpio.gz"

echo "== boot (one CPU, TCG, no network); the guest powers off by itself"
qemu-system-arm -name B16-11-lab -M virt,highmem=off -cpu cortex-a15 -m 512M -smp 1 \
  -accel tcg -no-reboot -nodefaults -display none -monitor none \
  -serial "file:$W/vm/console.log" \
  -kernel "$KERNEL" -initrd "$W/vm/initrd.cpio.gz" \
  -append 'console=ttyAMA0,115200 rdinit=/init loglevel=4 panic=-1'
echo "== done, console log: $W/vm/console.log ($(wc -c < "$W/vm/console.log") bytes)"
tr -d '\r' < "$W/vm/console.log" | sed 's/\x1b\[[0-9;]*[A-Za-z]//g' | grep -n -E 'LAB_|^CMD|BurnPartion|BurnALL|upgrade (success|failed)|check failed|force upgrade|Erase|start:|POC_SHELL|Uid|	0	0	0	0|CUpgrade::onUpgrade' || true
