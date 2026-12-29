#!/usr/bin/env bash
set -eu
label=$1
seconds=$2
shift 2
rc=0
timeout -k 6s "${seconds}s" qemu-system-aarch64 -name "B05-05-$label" -M xlnx-zcu102 -accel tcg -smp 4 -m 2048 -display none -audio none -monitor none -serial stdio -no-reboot -kernel _work/Image -dtb _work/qemu.dtb -drive file=_work/sd.img,format=raw,if=sd,index=0,snapshot=on -append 'earlycon=cdns,mmio,0xff000000,115200n8 console=ttyPS0,115200 clk_ignore_unused cma=1150m strict-devmem=0 BOOTDEV=/dev/mmcblk0p1 ROOTDEV=/dev/mmcblk0p2 loglevel=7 panic=-1' -nic user,model=cadence_gem,mac=52:54:00:05:05:05,restrict=on,ipv6=off "$@" </dev/null >"out/$label-console.log" 2>"out/$label-qemu.log" || rc=$?
echo "$rc" >"out/$label.exit"
