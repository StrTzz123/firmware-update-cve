#!/bin/sh
# /init of the B14-22 lab initramfs: unmodified vendor squashfs tree + the files in /lab.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
# Lab-only stand-in for the board-data partition (synthetic, locally administered MAC addresses), so that
# the vendor S15maccheck takes its normal branch instead of the factory "device check" mode.
if [ ! -e /dev/mtdblock5 ]; then
	cp /lab/board.bin /dev/mtdblock5
	echo "[lab] /dev/mtdblock5 is a disposable regular file in guest devtmpfs"
fi
# The vendor image expects the factory defaults under the read-only /rom (an overlay on the real board).
cp -a /etc /rom/
echo "[lab] Malta initramfs starting vendor /etc/preinit"
/lab/ash /lab/observe </dev/ttyS1 >/dev/ttyS1 2>&1 &
exec /etc/preinit
