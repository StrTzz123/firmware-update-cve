#!/usr/bin/env bash
# Host side of the B08-13 full-system PoC (one VM at a time).
#   build_boot.sh  <rootfs_with_mnt_app> <work_dir>          -> $work_dir/emu/boot.cpio
#   run_vm_poc.sh  <work_dir> <tag> <LAB_PAK> [timeout_s]    -> $work_dir/emu/run-<tag>/
# Boot: Debian armmp kernel (server copy) + vendor rootfs (/) + vendor app partition
# (/mnt/app) as initramfs; vendor init runs unmodified.  Kernel cmdline LAB_PAK=<name>
# selects which .paks is placed on the "USB stick".
set -u
W=$1; TAG=$2; PAK=$3; T=${4:-110}
KERNEL=$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp
O=$W/emu/run-$TAG; mkdir -p "$O"
if pgrep -a qemu-system | grep -F "$W/emu/" >/dev/null; then echo "a PoC VM of this work dir is already running" >&2; exit 2; fi
IMG=$W/emu/usb-$TAG.img
[ -f "$IMG" ] || truncate -s 96M "$IMG"
Q="qemu-system-arm -name B08-13-poc-$TAG -M virt,highmem=off -cpu max -smp 2 -m 1024M -accel tcg,thread=multi \
 -nodefaults -display none -no-reboot -monitor none \
 -kernel $KERNEL -initrd $W/emu/boot.cpio \
 -append 'console=ttyAMA0,115200 rdinit=/lab/start loglevel=4 panic=-1 net.ifnames=0 LAB_PAK=$PAK' \
 -serial file:$O/console.log -pidfile $W/emu/run.pid \
 -drive file=$IMG,format=raw,if=none,id=usb0 -device virtio-blk-device,drive=usb0 \
 -netdev user,id=lab,restrict=on,ipv6=off,net=192.168.76.0/24,host=192.168.76.2,dhcpstart=192.168.76.10 -device virtio-net-device,netdev=lab,mac=52:54:00:08:13:01"
echo "$Q" > "$O/qemu-command.txt"
date -Is > "$O/start.txt"
s=$(date +%s)
eval timeout -k 5 "$T" "$Q" > "$O/qemu.log" 2>&1
rc=$?
echo "qemu exit=$rc after $(( $(date +%s) - s )) s (124 = stopped by timeout)" | tee -a "$O/start.txt"
tr -d '\r' < "$O/console.log" > "$O/console.clean.log"
grep -anE '\[LAB\]|do_before_app|will_upgrade|==========cmd|Auto upgrading|update\.cpp|flash_device|file_parse|paks|img |crc|succ|failed|not match|id .*dst_addr|reboot|Restarting|U-Boot|nandsim|board type|dst version|cur version|model' "$O/console.clean.log" | cut -c1-240 | sed 's/\x1b\[[0-9;]*m//g' > "$O/key-lines.txt"
wc -l "$O/console.clean.log" "$O/key-lines.txt"
pgrep -a qemu-system | grep -F "$W/emu/" && echo "WARNING: VM still running" >&2
exit 0
