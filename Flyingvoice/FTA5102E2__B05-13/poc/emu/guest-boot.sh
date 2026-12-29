#!/bin/sh
# Lab init for the initramfs (rdinit=/lab/boot). Everything after "exec firmware
# /sbin/init" is the vendor's own init / rcS; the vendor rootfs is not modified.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs mdev /dev
exec </dev/console >/dev/console 2>&1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
echo "[lab] installing Malta NIC"
mkdir -p /dev/pts
/lab/nic /lab/mii.ko
echo "[lab] mii loader rc=$?"
/lab/nic /lab/pcnet32.ko
echo "[lab] pcnet32 loader rc=$?"
ifconfig lo 127.0.0.1 up
ip link set eth0 name br0
ifconfig br0 192.168.1.1 netmask 255.255.255.0 up
echo "[lab] volatile NVRAM enabled (LD_PRELOAD=/lab/nvram.so, no flash, no MTD)"
export LD_PRELOAD=/lab/nvram.so
echo "[lab] exec firmware /sbin/init"
exec /sbin/init
