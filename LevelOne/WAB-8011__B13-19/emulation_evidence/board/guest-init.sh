#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
# Guest-only mock: synthetic board addresses, no persistence. Leave real device nodes alone.
if [ ! -e /dev/mtdblock5 ]; then
    cp /lab/board.bin /dev/mtdblock5
    echo "[lab] /dev/mtdblock5 is a disposable regular file in guest devtmpfs"
fi
# Reproduce the config tree normally visible under the read-only /rom.
cp -a /etc /rom/
echo "[lab] Malta initramfs starting vendor /etc/preinit"
# The time-delayed observer has no interactive input.
if [ -c /dev/ttyS1 ]; then
    /lab/observe </dev/null >/dev/ttyS1 2>&1 &
else
    /lab/observe </dev/null >/dev/console 2>&1 &
fi
exec /etc/preinit
