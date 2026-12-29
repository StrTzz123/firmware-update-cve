#!/bin/bash
set -eu
D="$O/raw"
mkdir -p "$D"
# Direct loader, no Malta -kernel PROM table. Set CPU PC from the BIX entry.
truncate -s 4194304 "$W/zero.rom"
q=(/usr/bin/qemu-system-mips -M malta -cpu 24Kf -m 256M -smp 1 -accel tcg,thread=single -nodefaults -display none -monitor stdio -serial "file:$D/console.log" -serial "file:$D/ttyS1.log" -serial "file:$D/ttyS2.log" -nic none -no-reboot -bios "$W/zero.rom" -device "loader,file=$W/vmlinux_org.bin,addr=0,force-raw=on" -device "loader,addr=0x8026b000,cpu-num=0" -pidfile "$W/raw.pid")
printf '%q ' "${q[@]}" >"$D/qemu.cmd"; echo >>"$D/qemu.cmd"
date -u >"$D/run.log"
rc=0
{ sleep 2; printf 'info status\ninfo cpus\ninfo registers\n'; sleep 12; printf 'info status\ninfo registers\nquit\n'; } | timeout -k 3 20 "${q[@]}" >"$D/monitor.log" 2>"$D/qemu.stderr" || rc=$?
echo "timeout_exit=$rc" >>"$D/run.log"
wc -c "$D"/{console,ttyS1,ttyS2}.log >>"$D/run.log"
date -u >>"$D/run.log"
