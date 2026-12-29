#!/usr/bin/env bash
set -eu
cd "$BASE"
kdir="$HOME/datasets/kernels/arm_virt"
{
 qemu-system-arm --version
 qemu-system-arm -machine help
 sha256sum "$kdir"/vmlinuz-6.1.0-50-armmp
 grep -E 'AEABI|OABI|KUSER_HELPERS|FPE_NWFPE' "$kdir"/config-6.1.0-50-armmp
} > "$OUT/qemu-env.txt"
trial() {
  local lab="$1" seconds="$2" rc=0
  shift 2
  echo "$(date -Is) $lab" >> "$OUT/trials.txt"
  timeout --signal=TERM --kill-after=3 "$seconds" qemu-system-arm -name "B06-07-$lab" -no-user-config -nodefaults -display none -no-reboot -monitor none -serial "file:$OUT/$lab.console.log" -nic none -accel tcg -smp 1 -pidfile "$WORK/$lab.pid" "$@" > "$OUT/$lab.qemu.log" 2>&1 || rc=$?
  echo "$lab rc=$rc" >> "$OUT/trials.txt"
}
trial board 5 -M versatilepb -cpu arm926 -m 128M -kernel "$WORK/zip/system_EBW_2.12.22" -append 'console=ttyAMA0,115200'
trial stock 12 -M virt -cpu cortex-a15 -m 256M -kernel "$kdir/vmlinuz-6.1.0-50-armmp" -initrd "$WORK/ebw.cpio" -append 'console=ttyAMA0,115200 rdinit=/init loglevel=7 panic=2'
trial board2 5 -audiodev none,id=none -M versatilepb -cpu arm926 -m 128M -kernel "$WORK/zip/system_EBW_2.12.22" -append 'console=ttyAMA0,115200'
trial board3 5 -audio none -M versatilepb -cpu arm926 -m 128M -kernel "$WORK/zip/system_EBW_2.12.22" -append 'console=ttyAMA0,115200'
trial oabi 15 -M virt -cpu cortex-a15 -m 256M -kernel "$OUT/zImage-6.1.100-oabi" -initrd "$WORK/ebw.cpio" -append 'console=ttyAMA0,115200 rdinit=/init loglevel=7 panic=2'
