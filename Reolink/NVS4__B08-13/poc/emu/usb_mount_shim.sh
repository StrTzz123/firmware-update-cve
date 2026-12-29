#!/bin/sh
# Lab shim installed as /usr/local/bin/mount in the emulated device (B08-13 PoC).
# The guest kernel of the QEMU lab has no usable vfat driver, so the "USB stick"
# is an ordinary directory /lab/usb.  When the vendor's do_before_app runs its
# fixed command  "umount /mnt/usb;mount -t vfat /dev/usb/usbhd1 /mnt/usb"  through
# /bin/sh -c, PATH lookup finds this script first and it bind-mounts the
# directory instead.  Every other mount invocation is passed to /bin/mount.
for a in "$@"; do
	if [ "$a" = "/mnt/usb" ]; then
		/bin/mount -o bind /lab/usb /mnt/usb
		exit $?
	fi
done
exec /bin/mount "$@"
