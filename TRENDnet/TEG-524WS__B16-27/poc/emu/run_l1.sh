#!/bin/bash
# B16-27 / TRENDnet TEG-524WS - Level 1 full-system QEMU run of the vendor boot
# chain with the update-gate harness in place of the ISS.exe entry.
#
#   run_l1.sh <scratch dir> [seconds]
#
# <scratch> must already hold the outputs of run_l2.sh (harness/ISS.exe, img/*.hex,
# parts/TRENDNET-2-10-024-FW_squashfs.bin).  The vendor 2.10.024 rootfs is packed
# as an initramfs, booted on QEMU Malta with the lab 4.19 kernel (the vendor
# 2.6.19 RTL83xx kernel has no matching machine in QEMU).  The vendor
# /init -> /etc/inittab -> /etc/rc chain starts /usr/bin/ISS.exe, whose ELF entry
# now runs the gate for every /lab image and prints the verdicts on ttyS0.
# Exactly one VM is started; it is terminated by `timeout`.
set -u
S=$(realpath -m "$1")
SECS=${2:-120}
HERE=$(cd "$(dirname "$0")" && pwd)
PY=$HOME/.conda/envs/iotverify/bin/python
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
KDIR=$HOME/datasets/kernels/mipseb
L="$S/l1"
mkdir -p "$L"

$PY -I "$HERE/mkinitramfs.py" "$S/parts/TRENDNET-2-10-024-FW_squashfs.bin" \
    "$S/harness/ISS.exe" "$S/img" "$L" "$L/initrd.cpio.gz" || exit 3

CMD=(qemu-system-mips -name B16-27-l1 -M malta -cpu 24Kf -m 256 -smp 1 -accel tcg
     -nodefaults -display none -monitor none -no-reboot
     -kernel "$KDIR/vmlinux-4.19.0-21-4kc-malta" -initrd "$L/initrd.cpio.gz"
     -append 'console=ttyS0,115200 rdinit=/init loglevel=4 panic=-1'
     -serial "file:$L/console.log" -nic none)
printf '%q ' "${CMD[@]}" > "$L/qemu.command"
echo >> "$L/qemu.command"
date -u +%FT%TZ > "$L/start_utc.txt"
timeout -s TERM "$SECS" "${CMD[@]}" > "$L/qemu.stderr" 2>&1
echo "qemu exit=$?" | tee -a "$L/qemu.stderr"
pgrep -a qemu-system | grep -c 'B16-27-l1' | sed 's/^/leftover VMs with our name: /'
tr -d '\r' < "$L/console.log" > "$L/console.clean.log"
grep -a -n '\[verdict\]\|full-system summary\|-> ACCEPTED\|-> REJECTED\|\[drv\] done' "$L/console.clean.log" | head -40
