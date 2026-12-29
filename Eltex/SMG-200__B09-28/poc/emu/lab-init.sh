#!/bin/sh
# B09-28 lab init. It is added as /lab-init to a COPY of the vendor rootfs image and runs as PID 1
# of the emulated guest only (kernel cmdline init=/lab-init). It does three things:
#  * maps the virtio disk to the eMMC device names the vendor rc.emmc expects;
#  * starts a root operator shell on the second serial line (virtio console hvc0) that the host
#    driver uses to type the PoC commands -- this is the lab's "admin console" (no login needed);
#  * hands control to the unmodified vendor init (/sbin/init -> rcS -> rc.emmc -> rc.params).
# No vendor file is touched by it.
export PATH=/sbin:/usr/sbin:/bin:/usr/bin
if [ -c /dev/hvc0 ]; then
    stty -echo < /dev/hvc0 > /dev/hvc0 2>&1
    echo "[lab-init] boot, uptime=$(cut -d. -f1 /proc/uptime)s" > /dev/hvc0
fi
if [ -b /dev/vda4 ]; then
    ln -s /dev/vda /dev/mmcblk0
    for n in 1 2 3 4; do ln -s /dev/vda$n /dev/mmcblk0p$n; done
fi
if [ -c /dev/hvc0 ]; then
    ( while true; do sh </dev/hvc0 >/dev/hvc0 2>&1; sleep 1; done ) &
fi
exec /sbin/init
