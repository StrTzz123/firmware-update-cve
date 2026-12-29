#!/bin/sh
# B08-19 lab: runs as rdinit (/lab/start) inside the ARM guest, then hands PID 1 to the firmware
# BusyBox init.  Same procedure as the Codex "compat" boot: volatile /config filled from the
# firmware's factory defaults (/etc), firmware executables and startup scripts untouched.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
echo "[lab] early init: kernel $(uname -r)"
for mod in virtio_mmio failover net_failover virtio_net virtio-rng virtio_console virtio_blk; do
    insmod /lab/$mod.ko || echo "[lab] insmod failed: $mod"
done
sleep 1
ifconfig lo up
ifconfig eth0 192.168.76.10 netmask 255.255.255.0 up
echo "[lab] provide volatile configuration from firmware /etc (no flash)"
mount -t tmpfs tmpfs /config
cp -a /etc/. /config/
echo "[lab] lab test scheduled in 35 s, output on the serial console"
( sleep 35; sh /lab/test ) </dev/null >/dev/console 2>&1 &
echo "[lab] exec /sbin/init"
exec /sbin/init
