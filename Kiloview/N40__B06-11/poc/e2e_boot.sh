#!/bin/bash
# Boot the emulated Kiloview N40 in QEMU full-system mode and print the guest console.
#
# Guest = the vendor's own kernel (boot.tar.gz: uImage, Linux 5.4.0-xilinx-v2020.1) + device tree
# (system.dtb) + the vendor initramfs (rootfs.cpio.gz.u-boot) to which ONE file, /emu-init, was
# added (see build_e2e_disk.py) + an emulated eMMC (MBR, p1 FAT16 boot / p2 ext4 rootfs /
# p3 data / p4 update) built from the vendor image.  /emu-init only forces the "recovery button"
# GPIO to its inactive level and then execs the unmodified vendor /init.
#
# usage: e2e_boot.sh <emu_dir> <disk.img> <host_port> <timeout_s> <console.log>
#   emu_dir: directory with zImage, system.dtb, initramfs_emu.cpio.gz (written by build_e2e_disk.py)
#   Port 80 of the guest is forwarded to 127.0.0.1:<host_port>; restrict=on keeps the guest off
#   the real network.  -no-reboot: QEMU exits as soon as the guest reboots (e.g. after the upload).
E=$1; D=$2; PORT=$3; TMO=$4; LOG=$5
exec timeout "$TMO" qemu-system-arm -M xilinx-zynq-a9 -m 1G -display none -no-reboot \
  -serial null -serial "file:$LOG" -monitor none \
  -kernel "$E/zImage" -dtb "$E/system.dtb" -initrd "$E/initramfs_emu.cpio.gz" \
  -append "console=ttyPS0,115200 earlyprintk uio_pdrv_genirq.of_id=generic-uio root=/dev/ram0 rw cma=400M rdinit=/emu-init" \
  -drive "file=$D",if=sd,format=raw \
  -nic user,model=cadence_gem,"hostfwd=tcp:127.0.0.1:$PORT-:80",restrict=on
