#!/bin/sh
# B06-15 lab shim installed as /sbin/mtd IN THE EMULATED RAM DISK ONLY.
# It records how the vendor upgrade chain calls the flash tool and then runs the unmodified vendor
# binary (kept at /lab/mtd.real) when it is still reachable. The VM has no MTD device.
BB=/bin/busybox
{
	echo "@@MTD_SHIM $(date '+%H:%M:%S') uid=$($BB id -u) argv: mtd $*"
	echo "@@MTD_SHIM parent: $($BB tr '\0' ' ' </proc/$PPID/cmdline 2>&1)"
	echo "@@MTD_SHIM image $2: $($BB ls -l $2 2>&1)"
	echo "@@MTD_SHIM image md5: $($BB md5sum $2 2>&1 | $BB cut -d' ' -f1)"
} >/tmp/mtd_shim.log 2>&1
$BB cat /tmp/mtd_shim.log >/dev/ttyS1 2>/dev/null
last=''
for real in /lab/mtd.real /mnt/lab/mtd.real /rom/lab/mtd.real; do
	if [ -x "$real" ]; then
		"$real" "$@" >/tmp/mtd.out 2>&1; rc=$?
		last="@@MTD_SHIM vendor mtd ($real) exit=$rc: $($BB head -c 300 /tmp/mtd.out 2>/dev/null | $BB tr '\n' ' ')"
		break
	fi
done
[ -n "$last" ] || last="@@MTD_SHIM vendor mtd binary is not reachable from the upgrade ramdisk; nothing was written (the VM has no MTD device)"
echo "$last" >>/tmp/mtd_shim.log
echo "$last" >/dev/ttyS1
exit 1
