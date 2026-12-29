#!/bin/ash
# B09-01 lab init (/lab/init, rdinit). Same as the Codex "uart" boot: prepare the ARM virt
# guest for the vendor SysV init, start the lab PoC stage on the virtio console, then exec
# the unmodified vendor /sbin/init.  The vendor scripts, programs and auth config stay as is.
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
echo '[lab] GPIO pages initialized to 0xff (idle-high approximation only)'
for bank in 0x44e07000 0x4804c000 0x481ac000 0x481ae000; do
  echo "[lab] guest GPIO bank $bank"
  $B dd if=/dev/zero bs=4096 count=1 2>/dev/null | /bin/tr '\000' '\377' | /bin/dd of=/dev/lab-regs bs=4096 conv=notrunc seek=$((bank/4096))
done
# Three contiguous 16 MiB windows from gpmc/ranges; CS0 NAND stays absent.
echo '[lab] Initialize GPMC CS1-3 windows to 0xff'
$B dd if=/dev/zero bs=65536 count=768 2>/dev/null | /bin/tr '\000' '\377' | /bin/dd of=/dev/lab-regs bs=65536 conv=notrunc seek=256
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
# Leave address assignment to firmware /bin/server.
$B ifconfig eth0 up
$B cat /proc/tty/driver/serial
$B ifconfig -a
if [ -c /dev/hvc0 ]; then
  /lab/poc </dev/null >/dev/hvc0 2>&1 &
else
  echo "[lab] no hvc0, using console"
  /lab/poc </dev/null >/dev/console 2>&1 &
fi
echo "[lab] exec /sbin/init"
exec /sbin/init
