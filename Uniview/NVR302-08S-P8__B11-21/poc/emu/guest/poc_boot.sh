#!/bin/sh
# Used when the initramfs is built from the rootfs re-extracted from the forged
# image (Program.forged_rootfs.bin): show what the planted hook did at boot.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/program/bin
export LD_LIBRARY_PATH=/lib:/program/lib
n=0
while [ ! -e /tmp/eqtest ] && [ "$n" -lt 60 ]; do sleep 1; n=$((n+1)); done
sleep 3
echo "=== B11-21 FORGED-ROOTFS BOOT BEGIN ==="
echo "### [G] userland re-extracted from Program.forged_rootfs.bin, booted with the vendor /sbin/init"
echo "hook script inside the image: $(ls -l /usr/bin/b11_poc_hook.sh)"
echo "--- /sbin/rc, last 9 lines:"
tail -n 9 /sbin/rc
echo "--- marker written by the hook at boot:"
cat /tmp/B11-21-FORGED-ROOTFS-HOOK
echo "--- listener started by the hook:"
netstat -ln | grep 2323
echo "--- network (for the host-side connection):"
ifconfig eth0 2>&1 | grep -i "inet addr"
echo "=== B11-21 BACKDOOR READY ==="
sleep 30
echo "--- hook processes after the host-side connection:"
pidof telnetd; pidof b11_poc_hook.sh
echo "=== B11-21 FORGED-ROOTFS BOOT END ==="
sleep 1
poweroff -f
