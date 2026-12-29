#!/bin/ash
# B09-02 lab init (/lab/init, rdinit). Prepares the QEMU "virt" guest for the UNMODIFIED vendor SysV
# init and then execs it. The vendor kernel/DTB are for a TI AM335x board that QEMU does not model,
# so a Debian armmp kernel is used; this script only mounts the virtual file systems, loads the
# virtio modules, configures the one lab NIC and provides two lab stand-ins:
#   /flash, /flash2  - tmpfs instead of the UBI volumes
#   /dev/mem         - a guest-only zero-initialised file instead of the SoC register space
# No host device, host disk or real MTD device is passed to the guest.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
B=/bin/busybox
$B mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '[lab] bootstrap for ARM virt (B09-02)'
$B mount -t proc proc /proc
$B mount -t sysfs sysfs /sys
$B mkdir -p /dev/pts /dev/shm /run /tmp
$B mount -t devpts devpts /dev/pts
$B mount -t tmpfs -o size=64m tmpfs /flash
$B mount -t tmpfs -o size=64m tmpfs /flash2
echo '[lab] /flash and /flash2 are RAM disks (no UBI emulation)'
$B dd if=/dev/zero of=/dev/lab-regs bs=4096 count=1 seek=524286 2>/dev/null
for bank in 0x44e07000 0x4804c000 0x481ac000 0x481ae000; do
  $B dd if=/dev/zero bs=4096 count=1 2>/dev/null | $B tr '\000' '\377' | $B dd of=/dev/lab-regs bs=4096 conv=notrunc seek=$((bank/4096)) 2>/dev/null
done
$B dd if=/dev/zero bs=65536 count=768 2>/dev/null | $B tr '\000' '\377' | $B dd of=/dev/lab-regs bs=65536 conv=notrunc seek=256 2>/dev/null
$B chmod 600 /dev/lab-regs
$B mount -o bind /dev/lab-regs /dev/mem
echo "[lab] /dev/mem is the guest-only placeholder file (bind mount): $($B ls -l /dev/mem)"
for m in virtio_mmio failover net_failover virtio_net virtio-rng; do $B insmod /lab/$m.ko || echo "[lab] insmod $m failed"; done
$B sleep 1
$B ifconfig lo 127.0.0.1 up
$B ifconfig eth0 192.168.168.168 netmask 255.255.255.0 up   # the address /bin/server itself sets (net_reset_NIC)
/lab/poc </dev/null >/dev/console 2>&1 &
echo '[lab] exec /sbin/init'
exec /sbin/init
