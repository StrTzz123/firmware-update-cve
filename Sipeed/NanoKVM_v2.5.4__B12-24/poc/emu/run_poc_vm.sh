#!/usr/bin/env bash
# Launch the B12-24 full-system QEMU guest (same argv as the Codex "auto" round,
# emulation_evidence/vm-auto.json, with the initramfs from build_emu.sh) and keep it up for
# host-side PoC requests.
# usage: run_poc_vm.sh <host_port> <max_seconds> [log_dir]      (log_dir default: report_dir/_work)
# The guest disk is opened with snapshot=on (temporary overlay in _work/tmp), so the extracted
# image and the firmware sample are never modified. Networking is restricted (restrict=on):
# only 127.0.0.1:<host_port> -> guest 10.0.2.15:80. Stop the VM with: kill -TERM $(cat _work/vm.pid)
# and kill $(cat _work/fifo_holder.pid).
set -u
base=$(cd "$(dirname "$0")/../.." && pwd)
w=$base/_work
port=$1; max=${2:-1200}; LOG=${3:-$w}
export TMPDIR=$w/tmp
kernel=$(ls "$w"/linux/boot/vmlinux-* | head -1)
mkdir -p "$LOG"
rm -f "$w/console.in"; mkfifo "$w/console.in"
# a writer keeps the FIFO open so the guest console never sees EOF
sleep "$max" >"$w/console.in" &
holder=$!
echo "$holder" >"$w/fifo_holder.pid"
cmd=(qemu-system-riscv64 -M virt -accel tcg -m 1024M -smp 1 -cpu thead-c906 -display none -serial stdio
     -monitor none -no-reboot -bios default -kernel "$kernel" -initrd "$w/ram.gz"
     -append 'console=ttyS0,115200 earlycon=sbi loglevel=7 rdinit=/init panic=3 net.ifnames=0 root=/dev/vda2 rw'
     -drive "file=$w/disk.img,if=none,format=raw,snapshot=on,id=d0" -device virtio-blk-device,drive=d0
     -device virtio-rng-device
     -netdev "user,id=n0,restrict=on,hostfwd=tcp:127.0.0.1:${port}-10.0.2.15:80" -device virtio-net-device,netdev=n0)
printf '%q ' "${cmd[@]}" >"$LOG/poc-qemu-cmd.txt"; echo >>"$LOG/poc-qemu-cmd.txt"
date -u +"%FT%TZ" >"$LOG/poc-boot-time.txt"
timeout -k 5s "$max" "${cmd[@]}" <"$w/console.in" >"$LOG/poc-console.log" 2>&1 &
echo $! >"$w/vm.pid"
echo "qemu pid $(cat "$w/vm.pid") (timeout ${max}s), console -> $LOG/poc-console.log, host port $port"
