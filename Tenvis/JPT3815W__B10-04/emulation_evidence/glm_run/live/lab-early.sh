#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
export HOME=/
cd /
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/mtd
echo "[lab] Malta interface setup"
/lab/netinit
ifconfig lo 127.0.0.1 up
ifconfig eth2 192.168.1.239 netmask 255.255.255.0 up
: > /dev/mtd/0
: > /dev/mtd/1
: > /dev/mtd/2
echo "[lab] stand-in flash /dev/mtd/0..2 (empty regular files, ioctls emulated by labdev.so); /proc/mtd is served from /lab/proc_mtd"
cat /lab/proc_mtd
/lab/observe </dev/null >/dev/ttyS1 2>&1 &
/lab/watch 226 --frm 3530762 --expect /dev/mtd/1,917504,9031d1054e6f6b8f768a4e01ee7a5488 --expect /dev/mtd/2,2613248,a6172081253e3b02b9b226858cf5a5c4 --serve /lab/www:192.168.1.239:8080 </dev/null >/dev/ttyS1 2>&1 &
touch /dev/watchdog /dev/nvram /dev/gpio
echo "[lab] GPIO/NVRAM/watchdog model, config from RT2860_default_esndt; export LD_PRELOAD=/lab/labdev.so"
export LD_PRELOAD=/lab/labdev.so
exec /sbin/init
