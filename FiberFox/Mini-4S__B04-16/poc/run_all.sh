#!/usr/bin/env bash
# Reproduce the FiberFox Mini-4S (B04-16) finding end to end on the server (Python stdlib + clang + QEMU):
#   unpack the vendor ZIP -> forge tampered update containers -> build the ARM lab hook ->
#   build a guest initramfs around the firmware's own rootfs -> boot it in qemu-system-arm (TCG) ->
#   run /lab/poc.sh over the serial console -> save the real output under poc/emu/.
#
# usage: run_all.sh "<path>/Update v.1.59.zip" [scratch-dir]
# The scratch directory (default: <report_dir>/_work) is large (~330 MB: extraction + 113 MB initramfs)
# and must be deleted afterwards:   rm -rf _work
set -euo pipefail
FW=${1:?usage: run_all.sh "<Update v.1.59.zip>" [scratch-dir]}
W=${2:-"$(cd "$(dirname "$0")/.." && pwd)/_work"}
POC=$(cd "$(dirname "$0")" && pwd)
EMU=$POC/emu
PY=python3
KDIR=${KDIR:-$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp}
[ -f "$KDIR" ] || { echo "kernel not found: $KDIR" >&2; exit 3; }

echo "== sha256 of the vendor package"
sha256sum "$FW"
rm -rf "$W"; mkdir -p "$W/x/forge" "$W/run"

echo "== 1. unpack (zipfile + section split + initramfs newc parser)"
$PY -I "$POC/unpack_fw.py" "$FW" "$W/x" | tee "$EMU/unpack_output.txt"

echo "== 2. forge tampered update containers"
{
  $PY -I "$POC/forge_update.py" info "$W/x/pkg/F9_sw_D19.bin"
  $PY -I "$POC/forge_update.py" forge "$W/x/pkg/F9_sw_D19.bin" "$W/x/forge/F9_sw_D19.bin"
  $PY -I "$POC/forge_update.py" forge-appmain-only "$W/x/pkg/F9_sw_D19.bin" "$W/x/forge/F9_sw_D19.appmain.bin"
} | tee "$EMU/forge_output.txt"

echo "== 3. build the ARM lab hook (runs the vendor update code before main())"
clang --target=arm-linux-gnueabi -march=armv5te -mfloat-abi=soft -fPIC -nostdlib -shared -fuse-ld=lld \
      -Wl,--hash-style=sysv -fno-stack-protector -fno-builtin -o "$W/lab_hook.so" "$EMU/lab_hook.c"

echo "== 4. build the guest initramfs"
$PY -I "$EMU/build_cpio.py" "$W/x" "$W/lab_hook.so" "$EMU/poc.sh" "$W/run/guest.cpio"

echo "== 5. boot one QEMU VM and run the PoC (about 90 s)"
$PY -I "$EMU/run_vm.py" "$KDIR" "$W/run/guest.cpio" "$W/run"

tr -d '\r' < "$W/run/poc_output.txt" > "$EMU/emu_output.txt"
cp "$W/run/console.log" "$EMU/console_boot.log"
cp "$W/run/qemu.argv" "$EMU/qemu.argv"
cp "$W/run/events.log" "$EMU/events.log"
cp "$W/lab_hook.so" "$EMU/lab_hook.so"
echo "== saved: $EMU/emu_output.txt ($(wc -l < "$EMU/emu_output.txt") lines), console_boot.log, qemu.argv, events.log"
