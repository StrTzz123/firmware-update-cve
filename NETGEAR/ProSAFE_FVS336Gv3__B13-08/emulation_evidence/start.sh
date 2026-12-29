#!/bin/sh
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
cat /proc/cpuinfo
for m in mii pcnet32 llc stp garp mrp 8021q bridge; do
  echo "[lab] insmod $m"
  insmod /lab/$m.ko
done
ifconfig -a
umount /proc
/lab/observe </dev/null >/dev/console 2>&1 &
echo '[lab] exec /sbin/init'
exec /sbin/init
