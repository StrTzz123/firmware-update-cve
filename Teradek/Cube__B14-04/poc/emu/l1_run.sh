#!/bin/bash
# B14-04 PoC, Level 1 attempt (full-system QEMU) plus the two control boots that explain why it fails.
#   usage: l1_run.sh <work>          (needs <work>/l2/payload/nand-rootfs.tgz from jail_build.sh; writes only below <work>/l1)
#  1) the IotAgentQemu harness boot probe on the untouched vendor rootfs (full console kept)
#  2) a 1 KB static ARM stub as PID 1 that shows how the harness kernel treats OABI-style `svc #0x9000xx` syscalls
#  3) the vendor's dynamically linked busybox + its uClibc as PID 1, nothing else (QEMU exception trace kept)
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
W="$1"; D="$W/l1"; S="$(cd "$(dirname "$0")" && pwd)"
PY=$HOME/.conda/envs/iotverify/bin/python
K=/home/tangzhizhuo/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp
Q=(qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 256 -nographic -no-reboot -kernel "$K" -append "console=ttyAMA0 rdinit=/init" -monitor none)
rm -rf "$D"; mkdir -p "$D/rootfs" "$D/probe/root" "$D/min/root/bin" "$D/min/root/lib" "$D/min/root/dev" "$D/min/root/proc" "$D/min/root/sys"

echo "## 1) harness boot probe (tools/emu/emu_boot_probe.py call) on the untouched vendor rootfs"
tar -xzf "$W/l2/payload/nand-rootfs.tgz" -C "$D/rootfs" 2>/dev/null || true    # device nodes need root; none is needed
( cd "$HOME/IotAgentQemu" && timeout 200 "$PY" "$S/l1_dump.py" "$D/rootfs" "$D" > "$D/l1_probe.log" 2>&1 ) || true
grep -E 'Run /init as init process|Kernel panic' "$D/l1_probe.log" | cut -c1-140 || true

echo "## 2) syscall-convention probe as PID 1"
"$PY" -I "$S/l1_probe.py" "$D/probe.elf"
cp "$D/probe.elf" "$D/probe/root/init"; chmod 755 "$D/probe/root/init"
"$PY" -I "$S/mkcpio.py" "$D/probe/root" "$D/probe/probe.cpio.gz" node=dev/console:5:1
timeout 40 "${Q[@]}" -initrd "$D/probe/probe.cpio.gz" > "$D/l1_probe_kernel.log" 2>&1 || true
grep -E '^[A-F]\)' "$D/l1_probe_kernel.log" | cut -c1-110 || true

echo "## 3) the vendor's dynamically linked busybox as PID 1, nothing else"
cp -a "$D/rootfs/bin/busybox" "$D/min/root/bin/"; cp "$D/rootfs/bin/busybox" "$D/min/root/init"
for l in ld-uClibc.so.0 libc.so.0 libm.so.0 ld-uClibc-0.9.29.so libuClibc-0.9.29.so libm-0.9.29.so; do
  cp -a "$D/rootfs/lib/$l" "$D/min/root/lib/"
done
"$PY" -I "$S/mkcpio.py" "$D/min/root" "$D/min/init.cpio.gz" node=dev/console:5:1
timeout 40 "${Q[@]}" -initrd "$D/min/init.cpio.gz" -d int -D "$D/min/int.log" > "$D/min/console.log" 2>&1 || true
grep -E 'Run /init as init process|BusyBox|Kernel panic' "$D/min/console.log" | cut -c1-140 || true
echo "## (a VM sits in its kernel panic until the 40 s timeout: exit status 124 is expected for steps 2 and 3)"
