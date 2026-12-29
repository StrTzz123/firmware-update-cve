#!/bin/sh
# rdinit=/init for the Malta guest. Supply only what the Malta board needs and
# is missing from the vendor initramfs (device nodes, kernel modules for the
# emulated NIC), then hand over to the firmware's own /sbin/init (inittab).
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '=== B16-23: Malta devices and network ==='
uname -a
echo '=== B16-23: exec /sbin/init (firmware inittab + rcS) ==='
exec /sbin/init
