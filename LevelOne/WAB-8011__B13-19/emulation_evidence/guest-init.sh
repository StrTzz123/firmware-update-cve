#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo "[lab] Malta initramfs starting vendor /etc/preinit"
# The time-delayed observer has no interactive input.
if [ -c /dev/ttyS1 ]; then
    /lab/observe </dev/null >/dev/ttyS1 2>&1 &
else
    /lab/observe </dev/null >/dev/console 2>&1 &
fi
exec /etc/preinit
