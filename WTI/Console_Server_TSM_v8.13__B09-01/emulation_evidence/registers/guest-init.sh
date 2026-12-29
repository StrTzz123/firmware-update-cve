#!/bin/ash
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
B=/bin/busybox
$B mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo "[lab] preparing ARM virt for firmware SysV init"
$B mount -t proc proc /proc
$B mount -t sysfs sysfs /sys
$B mkdir -p /dev/pts /dev/shm /run /tmp
$B mount -t devpts devpts /dev/pts
$B mkdir -p /run/shm
echo '[lab] Volatile tmpfs for /flash and /flash2 (no UBI emulation)'
$B mount -t tmpfs -o size=64m tmpfs /flash
$B mount -t tmpfs -o size=64m tmpfs /flash2
$B grep flash /proc/mounts
# QEMU virt has no AM335x GPMC. Back guest register accesses with blank RAM.
# No host device or host-backed disk. This does not model register behavior.
echo '[lab] Guest-only zero-initialized sparse MMIO placeholder'
$B dd if=/dev/zero of=/dev/lab-regs bs=4096 count=1 seek=524286
$B chmod 600 /dev/lab-regs
$B mount -o bind /dev/lab-regs /dev/mem
$B ls -l /dev/mem
$B grep '/dev/mem ' /proc/mounts
for m in virtio_mmio failover net_failover virtio_net virtio-rng virtio_console; do
  $B insmod /lab/$m.ko || echo "[lab] module failure $m"
done
for wait in 1 2 3; do
 $B sleep 1
 [ -c /dev/hvc0 ] && break
done
$B ifconfig lo 127.0.0.1 up
$B ifconfig eth0 192.168.76.10 netmask 255.255.255.0 up
$B ifconfig -a
if [ -c /dev/hvc0 ]; then
  /lab/observe </dev/null >/dev/hvc0 2>&1 &
else
  echo "[lab] no hvc0, using console"
  /lab/observe </dev/null >/dev/console 2>&1 &
fi
echo "[lab] exec /sbin/init"
exec /sbin/init
