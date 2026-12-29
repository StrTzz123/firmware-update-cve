#!/bin/sh
# Boot #2: the initramfs is the rootfs re-extracted from the tampered program.bin that
# the updater accepted in boot #1. Show what the planted hook did during this boot.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/program/bin
n=0
while [ ! -e /tmp/B16-10-PERSISTENT-ROOT ] && [ "$n" -lt 60 ]; do sleep 1; n=$((n+1)); done
sleep 3
echo "=== B16-10 FORGED-ROOTFS BOOT BEGIN ==="
echo "### [E] userland re-extracted from the tampered program.bin, booted with the vendor /sbin/init"
echo "hook script inside the image: $(ls -l /etc/init.d/S99b1610poc.sh)"
echo "--- vendor /etc/init.d/rcS runs every executable /etc/init.d/S[0-9][0-9]*:"
grep -n 'initscript' /etc/init.d/rcS
echo "--- marker written at boot by the hook:"
cat /tmp/B16-10-PERSISTENT-ROOT
echo "=== B16-10 FORGED-ROOTFS BOOT END ==="
sleep 1
poweroff -f
