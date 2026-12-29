#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "[lab] preparing Malta PCnet and a separate diagnostics UART"
mount -t proc proc /proc
case "$(uname -r)" in
  4.19*) insmod /lab/mii.ko; insmod /lab/pcnet32.ko ;;
esac
umount /proc
/bin/sh /lab/observe </dev/null >/dev/ttyS1 2>&1 &
echo "[lab] exec /sbin/init"
/bin/busybox ls -l /sbin/init
exec /sbin/init
