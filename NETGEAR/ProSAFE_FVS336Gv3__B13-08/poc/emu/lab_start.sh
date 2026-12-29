#!/bin/sh
# rdinit of the lab guest (replaces nothing in the vendor tree; it only prepares the environment
# and then hands over to the vendor /sbin/init).  Same as the Codex run (emulation_evidence/start.sh)
# plus two lab additions:
#   (a) a RAM "flash": five tmpfs files -> loop devices -> block2mtd, so that the UNMODIFIED vendor
#       /pfrm2.0/bin/mtd_debug can really erase/write /dev/mtd0..mtd4 (Malta has no flash);
#   (b) a root shell on the second serial port, used as the lab command channel.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
echo '[lab] started vendor shell, mounting devtmpfs'
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/shm /dev/pts
ln -s /proc/self/fd /dev/fd
ln -s /proc/self/fd/0 /dev/stdin
ln -s /proc/self/fd/1 /dev/stdout
ln -s /proc/self/fd/2 /dev/stderr
mount -t proc proc /proc
for m in mii pcnet32 llc stp garp mrp 8021q bridge; do
  echo "[lab] insmod $m"
  insmod /lab/$m.ko
done
ifconfig -a
umount /proc
# ---- lab flash: mtd0 boot (1 MiB), mtd1 kernel (8 MiB), mtd2 app (32 MiB), mtd3 config (4 MiB), mtd4 meta (1 MiB)
mkdir -p /lab-flash
dd if=/dev/zero of=/lab-flash/mtd0.bin bs=1 count=1 seek=1048575 2>/dev/null
dd if=/dev/zero of=/lab-flash/mtd1.bin bs=1 count=1 seek=8388607 2>/dev/null
dd if=/dev/zero of=/lab-flash/mtd2.bin bs=1 count=1 seek=33554431 2>/dev/null
dd if=/dev/zero of=/lab-flash/mtd3.bin bs=1 count=1 seek=4194303 2>/dev/null
dd if=/dev/zero of=/lab-flash/mtd4.bin bs=1 count=1 seek=1048575 2>/dev/null
insmod /lab/loop.ko
n=0
while [ $n -le 4 ]; do losetup /dev/loop$n /lab-flash/mtd$n.bin; n=$(($n+1)); done
insmod /lab/mtd.ko
insmod /lab/block2mtd.ko block2mtd=/dev/loop0,65536 block2mtd=/dev/loop1,65536 block2mtd=/dev/loop2,65536 block2mtd=/dev/loop3,65536 block2mtd=/dev/loop4,65536
echo "[lab] block2mtd insmod rc=$?"
echo '[lab] /proc/mtd:'
cat /proc/mtd
ls -l /dev/mtd* 2>&1 | tr '\n' ' '
echo
# ---- lab command channel (root shell on ttyS1)
export PS1='lab# '
(cd / && exec sh -i </dev/ttyS1 >/dev/ttyS1 2>&1) &
echo '[lab] exec /sbin/init'
exec /sbin/init
