#!/bin/bash
set -eu
r=${REPORT:-$PWD/out}
{
date -u
qemu-system-mips64 -version
qemu-system-mips64 -machine help
qemu-system-mips64 -cpu help
file "$HOME"/datasets/kernels/mipseb/vmlinux* _work/boot/vmlinux-*
} >"$r/qemu-info.txt"
rc=0
ulimit -c 0
timeout -k 4s 12s qemu-system-mips64 -M malta -cpu Octeon68XX -m 256 -smp 1 -accel tcg -nodefaults -no-reboot -monitor none -display none -serial stdio -nic none -kernel "$PWD/_work/vmlinux" -append 'console=ttyS0,115200 loglevel=7' -pidfile "$PWD/_work/vendor.pid" </dev/null >"$r/vendor-console.log" 2>"$r/vendor-stderr.log" || rc=$?
echo "$rc" > "$r/vendor.exit"
date -u >>"$r/qemu-info.txt"
