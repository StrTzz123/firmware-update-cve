#!/bin/bash
set -eu
tail -c +65 "$W/image/smg500_initrd" >"$W/vendor.gz"
mkdir -p "$O/no-pcm"
cd "$O/no-pcm" || exit 1
qemu-system-aarch64 --version >version.txt
set -x
rc=0
timeout -k 4s 20s qemu-system-aarch64 -name B09-29-no-pcm -machine virt,highmem=off,gic-version=2 -cpu cortex-a72 -accel tcg -smp 2 -m 1024M -nodefaults -display none -no-reboot -monitor none -serial file:console.log -kernel "$W/image/smg500_kernel" -initrd "$W/vendor.gz" -append 'console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 initcall_blacklist=device_init_module,pcmex_init_module root=/dev/ram0 rw rootfstype=ext2 ramdisk_size=131072 panic=1' -netdev user,id=lan,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1 -device virtio-net-device,netdev=lan,mac=52:54:00:09:29:01 >qemu.log 2>&1 || rc=$?
echo "$rc" >qemu.exit

