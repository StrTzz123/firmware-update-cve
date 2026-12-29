#!/bin/sh
# Lab observer: runs in the background beside the vendor init and only *reads* state, except for one
# extra invocation of the unmodified vendor script /etc/rcS.d/S90start_cramfs with BOOTMODE=cramfs
# (sh -x) so that its activation steps are visible on the serial console.
sleep 8
echo '=== LAB_SNAPSHOT_BEGIN ==='
cat /proc/uptime
/bin/ps
ls -l /dev/hikded /dev/mtdblock1 /proc/hkvs/ability /home/start.sh
echo '=== vendor /etc/rcS.d/S90start_cramfs, BOOTMODE=cramfs, sh -x ==='
BOOTMODE=cramfs /bin/sh -x /etc/rcS.d/S90start_cramfs
echo "S90start_cramfs rc=$?"
echo '=== LAB_SNAPSHOT_END ==='
