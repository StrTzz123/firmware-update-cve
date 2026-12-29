#!/usr/bin/env bash
set -eu
rc=0
timeout -k 5s 22s qemu-system-aarch64 -name B05-05-native -M xlnx-zcu102 -accel tcg -smp 4 -m 2048 -display none -monitor none -serial stdio -nic none -no-reboot -kernel _work/Image -dtb _work/original.dtb -drive file=_work/sd.img,format=raw,if=sd,index=0,snapshot=on -append 'earlycon=cdns,mmio,0xff000000,115200n8 console=ttyPS0,115200 clk_ignore_unused cma=1150m strict-devmem=0 BOOTDEV=/dev/mmcblk0p1 ROOTDEV=/dev/mmcblk0p2 loglevel=7 panic=-1' </dev/null >out/native-console.log 2>out/native-qemu.log || rc=$?
echo "$rc" >out/native.exit
