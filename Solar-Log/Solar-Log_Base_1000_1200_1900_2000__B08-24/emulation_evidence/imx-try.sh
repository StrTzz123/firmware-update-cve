#!/usr/bin/env bash
set -eu
source "$HOME/lab_runs/B08-24/out/env.sh"
d="$BASE/out/imx-original"
mkdir -p "$d"
python out/mkinit.py imx
if pgrep -a qemu-system | grep -F "$BASE/"; then exit 2; fi
rc=0
timeout -k 4 58 qemu-system-arm -name B08-24-imx -machine mcimx6ul-evk -m 512M -accel tcg -nodefaults -no-reboot -display none -monitor none \
  -kernel "$BASE/_work/root/boot/zImage" -dtb "$BASE/_work/root/boot/imx6ul-sds-sl60.dtb" -initrd "$BASE/_work/boot.cpio" \
  -append 'console=ttymxc0,115200 earlycon=ec_imx6q,0x02020000,115200 rdinit=/lab/start loglevel=7 panic=1' \
  -serial file:"$d/console.log" -serial null -serial null -serial file:"$d/uart3.log" \
  -nic user,restrict=on,ipv6=off,net=192.168.76.0/24,dhcpstart=192.168.76.10,mac=52:54:00:08:24:01 \
  -nic user,restrict=on,ipv6=off,net=192.168.77.0/24,dhcpstart=192.168.77.10,mac=52:54:00:08:24:02 \
  -pidfile "$BASE/_work/qemu.pid" >"$d/qemu.log" 2>&1 || rc=$?
echo "$rc" >"$d/exit.txt"
pgrep -a qemu-system | grep -F "$BASE/" || :
