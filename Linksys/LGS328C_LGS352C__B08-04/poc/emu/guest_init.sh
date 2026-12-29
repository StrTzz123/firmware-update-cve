#!/bin/sh
# /lab/init of the lab initramfs (same construction as the Codex record: the vendor
# CPIO is used unchanged and a small lab CPIO is appended). Brings up the emulated
# NIC with the substitute kernel's modules, starts the PoC in the background and then
# hands control to the firmware's own /init -> /etc/inittab -> /etc/rc.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
echo '[LAB] loaded lab initramfs'
/bin/insmod /lab/mii.ko
/bin/insmod /lab/pcnet32.ko
/bin/ifconfig eth0 192.168.0.15 netmask 255.255.255.0 up
/bin/sh /lab/gate.sh </dev/null >/dev/console 2>&1 &
echo '[LAB] exec original /init'
exec /init
