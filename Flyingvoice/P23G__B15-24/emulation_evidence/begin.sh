#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "[LAB] before vendor sysinit"
/lab/monitor </dev/null >/dev/ttyS1 2>&1 &
