#!/bin/sh
# B10-08 lab shim for /bin/mount, used only inside the emulated guest.
# The substitute kernel (Debian 6.1.0-50-armmp) has CONFIG_BLK_DEV_LOOP=m and no loop.ko is available,
# so `mount -o loop <ext2 image> <dir>` (setup.cgi:520) cannot work in the VM. For exactly that call the
# shim exports <dir>/etc/model from the ext2 image with /lab/ext2cat, so that the vendor comparison in
# setup.cgi:522-526 reads the real value from the uploaded bootfs.bin. Every other call goes to busybox.
if [ "$1" = "-o" ] && [ "$2" = "loop" ] && [ $# -eq 4 ]; then
	/bin/mkdir -p "$4/etc" 2>/dev/null
	/lab/ext2cat "$3" etc/model > "$4/etc/model" 2>/tmp/.lab_ext2cat.err
	rc=$?
	echo "[lab mount shim] ext2 export of etc/model from $3 rc=$rc: $(/bin/cat "$4/etc/model" 2>&1) $(/bin/cat /tmp/.lab_ext2cat.err 2>/dev/null)"
	exit $rc
fi
exec /bin/busybox mount "$@"
